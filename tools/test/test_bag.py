"""scrap_shelter の寝袋(server/bag.lua)を、FiveM / ox_lib / Bridge の偽物(モック)と、本物の MariaDB で試験する。
表は、試験用の名前の頭(sst_)で作り、終わったら消す。FiveM のサーバー(ゲーム)は使わない。

使い方(lupa と pymysql が入った Python で):
    python -X utf8 tools/test/test_bag.py <リソースのフォルダ> <DB 接続情報のファイル(qbox_db_credentials.txt)>
"""
import json
import locale
import sys
from decimal import Decimal
from pathlib import Path

import pymysql
from lupa import LuaRuntime

locale.setlocale(locale.LC_CTYPE, 'C')

ROOT = Path(sys.argv[1]).resolve()
CRED = sys.argv[2]
PREFIX = 'sst_'
FAILS, COUNT = [], [0]


def ok(cond, msg):
    COUNT[0] += 1
    if not cond:
        FAILS.append(msg)
        print('NG:', msg)


cred = {}
for line in open(CRED, encoding='utf-8'):
    if '=' in line and not line.startswith('#'):
        k, v = line.strip().split('=', 1)
        cred[k.strip()] = v.strip()

conn = pymysql.connect(host='127.0.0.1', user=cred['db_user'], password=cred['db_password'], database=cred['db_name'],
                       charset='utf8mb4', autocommit=True, cursorclass=pymysql.cursors.DictCursor)
LOCALE_EN = json.loads((ROOT / 'locales' / 'en.json').read_text(encoding='utf-8'))


def conv(v):
    if isinstance(v, Decimal):
        return int(v) if v == v.to_integral_value() else float(v)
    return v


def drop_tables():
    cur = conn.cursor()
    for t in ('gather', 'bags', 'objects', 'pieces', 'bases', 'meta'):
        cur.execute(f'DROP TABLE IF EXISTS `{PREFIX}{t}`')


def count(table, where='1=1', args=()):
    cur = conn.cursor()
    cur.execute(f'SELECT COUNT(*) AS n FROM `{PREFIX}{table}` WHERE {where}', args)
    return cur.fetchone()['n']


def make_runtime():
    lua = LuaRuntime(unpack_returned_tuples=True, encoding='utf-8')
    g = lua.globals()

    def run(sql, params):
        cur = conn.cursor()
        args = None
        if params is not None:
            args = tuple(params[i] for i in range(1, len(params) + 1))
        cur.execute(sql.replace('?', '%s'), args)
        return cur

    def py_query(sql, params=None):
        cur = run(sql, params)
        if cur.description:
            return lua.table_from([lua.table_from({k: conv(v) for k, v in r.items()}) for r in cur.fetchall()])
        return lua.table_from({'affectedRows': cur.rowcount})

    def py_scalar(sql, params=None):
        row = run(sql, params).fetchone()
        return conv(next(iter(row.values()))) if row else None

    g.py_query, g.py_scalar = py_query, py_scalar
    g.py_insert = lambda sql, params=None: run(sql, params).lastrowid
    g.py_update = lambda sql, params=None: run(sql, params).rowcount
    g.LOCALE_EN = lua.table_from(LOCALE_EN)
    g.py_read = lambda rel: (ROOT / rel).read_text(encoding='utf-8')
    return lua


PRELUDE = r'''
T = {}
PRINTED, CALLBACKS, HANDLERS, EVENTS, CMDS, NOTES = {}, {}, {}, {}, {}, {}
MS = 100000
POS, CHARS, ITEMS, PEDS = {}, {}, {}, {}
NOREMOVE, CANCARRY = {}, {}
USE = nil

function print(...)
    local t = {}
    for i = 1, select('#', ...) do t[#t + 1] = tostring((select(i, ...))) end
    PRINTED[#PRINTED + 1] = table.concat(t, '\t')
end
function locale(k, ...) local s = LOCALE_EN[k] if not s then return k end if select('#', ...) > 0 then return s:format(...) end return s end
function GetGameTimer() return MS end
TIMEOUTS = {}
function SetTimeout(ms, fn) TIMEOUTS[#TIMEOUTS + 1] = { ms = ms, fn = fn } end
function T.fireTimeouts() local list = TIMEOUTS TIMEOUTS = {} for _, e in ipairs(list) do e.fn() end return #list end
function GetCurrentResourceName() return 'scrap_shelter' end

THREADS = {}
function CreateThread(fn)
    local co = coroutine.create(fn)
    THREADS[#THREADS + 1] = co
    local ok, err = coroutine.resume(co)
    if not ok then error(err) end
end
function Wait(ms) if coroutine.isyieldable() then coroutine.yield(ms) end end
function AddEventHandler(n, cb) HANDLERS[n] = cb end
function TriggerClientEvent(n, target, ...) EVENTS[#EVENTS + 1] = { n = n, target = target, args = { ... } } end

lib = {
    callback = { register = function(name, fn) CALLBACKS[name] = fn end },
    addCommand = function(name, props, cb) CMDS[name] = { props = props, cb = cb } end,
}

MySQL = {
    query = setmetatable({ await = function(sql, params) return py_query(sql, params) end }, { __call = function(_, sql, params) return py_query(sql, params) end }),
    scalar = { await = function(sql, params) return py_scalar(sql, params) end },
    insert = { await = function(sql, params) return py_insert(sql, params) end },
    update = { await = function(sql, params) return py_update(sql, params) end },
}

-- 人と持ち物(Bridge 自体の試験は test_server.py)
Bridge = {
    playerKey = function(src) return CHARS[src] end,
    itemCount = function(src, item) return (ITEMS[src] or {})[item] or 0 end,
    canCarry = function(src, item, count) return not CANCARRY[src] end,
    removeItem = function(src, item, count)
        if NOREMOVE[src] or ((ITEMS[src] or {})[item] or 0) < count then return false end
        ITEMS[src][item] = ITEMS[src][item] - count
        return true
    end,
    giveItem = function(src, item, count)
        ITEMS[src] = ITEMS[src] or {}
        ITEMS[src][item] = (ITEMS[src][item] or 0) + count
        return true
    end,
    notify = function(src, text, kind) NOTES[#NOTES + 1] = { src = src, text = text, kind = kind } end,
    onItemUse = function(handler) USE = handler end,
}

function GetPlayerPed(src) if PEDS[src] ~= nil then return PEDS[src] end return src end
function GetEntityCoords(ped) return POS[ped] end

function T.load(rel)
    local fn, err = load(py_read(rel), '@' .. rel)
    assert(fn, err)
    return fn()
end
function T.printed(pattern)
    for _, l in ipairs(PRINTED) do if l:find(pattern, 1, true) then return true end end
    return false
end
function T.place(src, ...) return CALLBACKS['scrap_shelter:build:place'](src, ...) end
function T.remove(src, id) return CALLBACKS['scrap_shelter:build:remove'](src, id) end
function T.door(src, id) return CALLBACKS['scrap_shelter:build:door'](src, id) end
function T.list(src) return CALLBACKS['scrap_shelter:build:list'](src) end
function T.lastEvent(name)
    for i = #EVENTS, 1, -1 do if EVENTS[i].n == name then return EVENTS[i] end end
end
function T.events(name)
    local n = 0
    for _, e in ipairs(EVENTS) do if e.n == name then n = n + 1 end end
    return n
end
'''

PRELUDE += r'''
HEALTH = {}
function GetEntityHealth(ped) if HEALTH[ped] ~= nil then return HEALTH[ped] end return 200 end
'''

SETUP = """
Config = nil
T.load('config.lua')
Config.TablePrefix = 'sst_'
-- 試験用: 1 番は、マス (0, 0) の中心 (1, 1) のそば。足元の地面は z = 0(体の高さ 1.0)。2 番は、離れた所
POS[1] = { x = 1.0, y = 1.0, z = 1.0 }
POS[2] = { x = 41.0, y = 41.0, z = 1.0 }
POS[3] = { x = 1.0, y = 1.0, z = 1.0 }
CHARS[1] = 'CHAR1'
CHARS[2] = 'CHAR2'
-- 既定(格子の壁は、新しく置けない)のまま。柱の規則は、最後の節で試す(それまでは切る)
Config.Build.WallsNeedPillars = false
ITEMS[1] = { sleeping_bag = 3, shelter_floor = 40, shelter_wall = 40, shelter_ceiling = 20, shelter_door = 5, shelter_floor_card = 10, shelter_wall_card = 10, shelter_pillar = 20, shelter_ladder = 5 }
ITEMS[2] = { sleeping_bag = 3, shelter_floor = 10, shelter_wall = 10, shelter_ceiling = 10, shelter_door = 10, shelter_floor_card = 10, shelter_wall_card = 10, shelter_pillar = 10, shelter_ladder = 10 }
"""


def fresh(keep_db=False, config_after_load='', init_fails=False):
    if not keep_db:
        cur = conn.cursor()
        for t in ('bags', 'objects', 'pieces', 'bases'):
            cur.execute('SELECT COUNT(*) AS n FROM information_schema.TABLES WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s', (PREFIX + t,))
            if cur.fetchone()['n']:
                cur.execute(f'DELETE FROM `{PREFIX}{t}`')

    lua = make_runtime()
    lua.execute(PRELUDE)
    lua.execute(SETUP)

    for rel in ('shared/key.lua', 'shared/grid.lua'):
        lua.execute(f"T.load('{rel}')")

    if config_after_load:
        lua.execute(config_after_load)

    lua.execute("T.load('server/db.lua')")

    if init_fails:
        lua.execute("Store.init = function() error('boom') end")

    lua.execute("T.load('server/build.lua')")
    lua.execute("T.load('server/objects.lua')")
    lua.execute("T.load('server/bag.lua')")
    lua.execute("T.load('server/boot.lua')")
    return lua


def place(lua, src, kind, gx, gy, dir_=0, z0=0.0, wait=True, lvl=0):
    if wait:
        lua.execute('MS = MS + 300')
    return lua.eval('T.place')(src, kind, gx, gy, dir_, z0, lvl)


def remove(lua, src, pid):
    lua.execute('MS = MS + 300')
    return lua.eval('T.remove')(src, pid)


def door(lua, src, pid):
    lua.execute('MS = MS + 300')
    return lua.eval('T.door')(src, pid)


def reason(res):
    return None if res['ok'] is True else res['reason']


def items(lua, src, name):
    return lua.eval(f"ITEMS[{src}].{name}")




def bplace(lua, src, x, y, z, rz=0, v=None, wait=True):
    if wait:
        lua.execute('MS = MS + 300')
    return lua.eval("function(...) return CALLBACKS['scrap_shelter:bag:place'](...) end")(src, x, y, z, rz, v)


def bpick(lua, src, bid):
    lua.execute('MS = MS + 300')
    return lua.eval("function(...) return CALLBACKS['scrap_shelter:bag:pickup'](...) end")(src, bid)


def brespawn(lua, src):
    return lua.eval("function(...) return CALLBACKS['scrap_shelter:bag:respawn'](...) end")(src)


def bsleep(lua, src, bid):
    lua.execute('MS = MS + 300')
    return lua.eval("function(...) return CALLBACKS['scrap_shelter:bag:sleep'](...) end")(src, bid)


def bags_of(lua, src):
    b = lua.eval(f"T.list({src})")['bags']
    return [b[i] for i in range(1, len(b) + 1)]


def events(lua, name):
    return [e for e in (lua.eval('EVENTS')[i] for i in range(1, int(lua.eval('#EVENTS')) + 1)) if e['n'] == name]


drop_tables()

# ---- 1. 起動・置く ------------------------------------------------------------------------------------------------------
lua = fresh()
ok(lua.eval("T.printed('Database ready: schema version 6')"), '起動で、表の版が 6 になる')
cur = conn.cursor()
cur.execute('SHOW COLUMNS FROM `sst_bags`')
ok([r['Field'] for r in cur.fetchall()] == ['id', 'owner', 'x', 'y', 'z', 'rz', 'v', 'created'], '寝袋の表の列')
ok(bags_of(lua, 1) == [], '最初は、寝袋が無い')
nv = int(lua.eval('#Config.Bag.variants'))
ok(nv >= 2, f'寝袋の見た目が複数ある: {nv}')

r = bplace(lua, 1, 1000, 1000, 100, 450, 2)
ok(r['ok'] is True and r['left'] == 2, f'家が無くても、置ける(アイテムが 1 つ減る): {dict(r.items())}')
cur.execute('SELECT owner, x, y, z, rz, v FROM sst_bags')
row = cur.fetchone()
ok(row == {'owner': 'CHAR1', 'x': 1000, 'y': 1000, 'z': 100, 'rz': 450, 'v': 2}, f'ミリメートル・0.1 度の整数で保存: {row}')
evs = events(lua, 'scrap_shelter:client:bag:add')
ok(len(evs) == 2 and evs[0]['target'] == -1 and evs[0]['args'][1]['mine'] is False and evs[1]['target'] == 1 and evs[1]['args'][1]['mine'] is True, '全員に(mine = false)と、持ち主に(mine = true)知らせる')
d = dict(evs[0]['args'][1].items())
ok(set(d) == {'id', 'kind', 'x', 'y', 'z', 'rz', 'v', 'mine'} and d['kind'] == 'bag' and d['x'] == 1.0 and d['rz'] == 45.0, f'クライアントに送る形(持ち主の識別子は出さない): {d}')
b1, b2 = bags_of(lua, 1), bags_of(lua, 2)
ok(len(b1) == 1 and b1[0]['mine'] is True and len(b2) == 1 and b2[0]['mine'] is False, '一覧: 自分の寝袋だけ mine = true')

for label, args in (
    ('x が小数', (1000.5, 1000, 100, 0, 1)), ('y が文字', (1000, 'a', 100, 0, 1)), ('z が大きすぎる', (1000, 1000, 10 ** 8, 0, 1)),
    ('向きが範囲の外', (1000, 1000, 100, 3600, 1)), ('向きが負', (1000, 1000, 100, -1, 1)),
    ('見た目が 0', (1000, 1000, 100, 0, 0)), ('見た目が範囲の外', (1000, 1000, 100, 0, nv + 1)), ('見た目が小数', (1000, 1000, 100, 0, 1.5)),
):
    rr = bplace(lua, 1, *args)
    ok(reason(rr) == 'invalid', f'[{label}] 断る: {reason(rr)}')
ok(count('bags') == 1, '断った分は、保存されない')

# ---- 2. 置き換え ---------------------------------------------------------------------------------------------------------
n_rm = len(events(lua, 'scrap_shelter:client:bag:remove'))
r = bplace(lua, 1, 1500, 1000, 100, 900)
ok(r['ok'] is True and r['left'] == 1, '2 つ目を置ける')
ok(count('bags') == 1, '1 人に 1 つ: 古い寝袋は、消える(行は 1 つ)')
ok(len(events(lua, 'scrap_shelter:client:bag:remove')) == n_rm + 1, '消えた寝袋を、全員に知らせる')
bl = bags_of(lua, 1)
ok(len(bl) == 1 and bl[0]['x'] == 1.5, '一覧には、新しい寝袋だけ')
ok(reason(bplace(lua, 1, 1500, 1000, 100, 0, wait=False)) == 'busy', '続けて押したら、断る(連打の制限)')

# ---- 3. 置けない所 ---------------------------------------------------------------------------------------------------------------
lua.execute('POS[1] = { x = 60.0, y = 60.0, z = 1.0 }')
ok(reason(bplace(lua, 1, 1000, 1000, 100)) == 'far', '遠くからは、置けない')
lua.execute('PEDS[1] = 0')
ok(reason(bplace(lua, 1, 1000, 1000, 100)) == 'far', '体が無いときは、置けない')
lua.execute('PEDS[1] = nil; POS[1] = { x = 1.0, y = 1.0, z = 1.0 }')
lua.execute('ITEMS[1].sleeping_bag = 0')
ok(reason(bplace(lua, 1, 1000, 1000, 100)) == 'noitem', 'アイテムが無ければ、置けない')
lua.execute('ITEMS[1].sleeping_bag = 3; NOREMOVE[1] = true')
n = count('bags')
ok(reason(bplace(lua, 1, 1000, 1000, 100)) == 'noitem' and count('bags') == n, 'アイテムを引けなかったら、置かない(保存したものも消す)')
ok(len(bags_of(lua, 1)) == 1 and bags_of(lua, 1)[0]['x'] == 1.5, '失敗しても、いまの寝袋は残る')
lua.execute('NOREMOVE[1] = nil; CHARS[1] = nil')
ok(reason(bplace(lua, 1, 1000, 1000, 100)) == 'nochar', 'キャラクターが無ければ、断る')
lua.execute("CHARS[1] = 'CHAR1'")

lua = fresh(config_after_load='Config.Build.Forbidden = { { x = 1.0, y = 1.0, radius = 0.5 } }')
ok(reason(bplace(lua, 1, 1200, 1000, 100)) == 'forbidden', '建てられない円の中には、置けない')
ok(bplace(lua, 1, 2000, 1000, 100)['ok'] is True, '円の外は置ける')

lua = fresh()
lua.execute('POS[2] = { x = 41.0, y = 41.0, z = 1.0 }')
ok(place(lua, 2, 'floor', 20, 20)['ok'] is True, '(2 番が、離れた所に家を建てる: x 40〜42)')
lua.execute('POS[1] = { x = 39.0, y = 41.0, z = 1.0 }')
ok(reason(bplace(lua, 1, 39000, 41000, 0)) == 'foreign', 'ほかの人の家の範囲(床の外側 1.5 m)の中には、置けない')
ok(bplace(lua, 1, 37000, 41000, 0)['ok'] is True, '範囲の外(床から 3 m)は、置ける')
lua.execute('POS[2] = { x = 41.0, y = 41.0, z = 1.0 }')
ok(bplace(lua, 2, 41000, 41000, 100)['ok'] is True, '自分の家の中には、置ける')
lua.execute('POS[1] = { x = 1.0, y = 1.0, z = 1.0 }')

# ---- 4. 拾う ---------------------------------------------------------------------------------------------------------------------
lua = fresh()
r = bplace(lua, 1, 1000, 1000, 100)
bid = bags_of(lua, 1)[0]['id']
ok(reason(bpick(lua, 2, bid)) == 'notmine', 'ほかの人の寝袋は、拾えない')
ok(reason(bpick(lua, 1, 999)) == 'invalid' and reason(bpick(lua, 1, 'x')) == 'invalid' and reason(bpick(lua, 1, 1.5)) == 'invalid', '無い・変な番号は、断る')
lua.execute('POS[1] = { x = 60.0, y = 60.0, z = 1.0 }')
ok(reason(bpick(lua, 1, bid)) == 'far', '遠くからは、拾えない')
lua.execute('POS[1] = { x = 1.0, y = 1.0, z = 1.0 }; CANCARRY[1] = true')
ok(reason(bpick(lua, 1, bid)) == 'full' and count('bags') == 1, '持ち物がいっぱいなら、拾えない(寝袋は残る)')
lua.execute('CANCARRY[1] = nil')
before = lua.eval('ITEMS[1].sleeping_bag')
ok(bpick(lua, 1, bid)['ok'] is True and lua.eval('ITEMS[1].sleeping_bag') == before + 1 and count('bags') == 0, '拾うと、アイテムに戻る(寝袋は、壁・部品と違って、壊れない)')
ok(len(events(lua, 'scrap_shelter:client:bag:remove')) == 1 and bags_of(lua, 1) == [], '拾ったことを、全員に知らせる')

# ---- 5. 復活 -----------------------------------------------------------------------------------------------------------------------
lua = fresh()
bplace(lua, 1, 5000, 6000, 130, 1200)
ok(reason(brespawn(lua, 1)) == 'notdead', '生きているときは、場所を教えない(寝袋への瞬間移動を防ぐ)')
lua.execute('HEALTH[1] = 0')
r = brespawn(lua, 1)
ok(r['ok'] is True and r['bag'] is True and r['x'] == 5.0 and r['y'] == 6.0 and abs(r['z'] - 1.13) < 1e-9 and r['h'] == 120.0, f'死んでいれば、寝袋の場所(1 m 上)と向きを返す: {dict(r.items())}')
ok(reason(brespawn(lua, 1)) == 'cooldown', '続けて頼んだら、断る(間隔 20 秒)')
lua.execute('MS = MS + 21000')
ok(brespawn(lua, 1)['ok'] is True, '間隔が過ぎれば、また頼める')
lua.execute('HEALTH[1] = 100')
lua.execute('MS = MS + 21000')
ok(brespawn(lua, 1)['ok'] is True, '体力 100(死んだ人の上限)も、死んでいる扱い')
lua.execute('HEALTH[1] = 101; MS = MS + 21000')
ok(reason(brespawn(lua, 1)) == 'notdead', '体力 101 は、生きている')
lua.execute('HEALTH[2] = 0')
r = brespawn(lua, 2)
f = lua.eval('Config.Bag.Respawn.Fallback')
ok(r['ok'] is True and r['bag'] is False and (r['x'], r['y'], r['z'], r['h']) == (f['x'], f['y'], f['z'], f['h']), f'寝袋が無い人は、既定の場所(Fallback): {dict(r.items())}')
lua.execute('CHARS[2] = nil')
ok(reason(brespawn(lua, 2)) == 'nochar', 'キャラクターが無ければ、断る')
lua.execute("CHARS[2] = 'CHAR2'; HEALTH[2] = 0; PEDS[2] = 0")
ok(reason(brespawn(lua, 2)) == 'notdead', '体が無ければ、断る')
lua.execute('PEDS[2] = nil; MS = MS + 21000')
lua2 = fresh(config_after_load='Config.Bag.Respawn.RequireDead = false')
bplace(lua2, 1, 5000, 6000, 130, 0)
ok(brespawn(lua2, 1)['ok'] is True, 'RequireDead = false なら、生きていても返す(設定)')
lua3 = fresh(config_after_load='Config.Bag.Respawn.Fallback = nil')
lua3.execute('HEALTH[2] = 0')
ok(reason(brespawn(lua3, 2)) == 'unavailable', 'Fallback が無く、寝袋も無ければ、場所が無い')

# ---- 5b. 寝る -------------------------------------------------------------------------------------------------------------------------
lua = fresh()
bplace(lua, 1, 1000, 1000, 100, 450, 2)
bid = bags_of(lua, 1)[0]['id']
r = bsleep(lua, 1, bid)
ok(r['ok'] is True and r['x'] == 1.0 and r['y'] == 1.0 and abs(r['z'] - 0.1) < 1e-9 and r['h'] == 45.0, f'自分の寝袋のそばなら、寝る場所と向きを返す: {dict(r.items())}')
ok(reason(bsleep(lua, 1, 999)) == 'invalid' and reason(bsleep(lua, 1, 'x')) == 'invalid' and reason(bsleep(lua, 1, 1.5)) == 'invalid', '無い・変な番号は、断る')
ok(reason(bsleep(lua, 2, bid)) == 'notmine', 'ほかの人の寝袋では、寝られない')
lua.execute('POS[1] = { x = 60.0, y = 60.0, z = 1.0 }')
ok(reason(bsleep(lua, 1, bid)) == 'far', '遠くからは、寝られない')
lua.execute('POS[1] = { x = 5.5, y = 1.0, z = 1.0 }')
ok(reason(bsleep(lua, 1, bid)) == 'far', '4 m より遠いと、寝られない(Range)')
lua.execute('POS[1] = { x = 1.0, y = 1.0, z = 1.0 }; CHARS[1] = nil')
ok(reason(bsleep(lua, 1, bid)) == 'nochar', 'キャラクターが無ければ、断る')
lua.execute("CHARS[1] = 'CHAR1'; PEDS[1] = 0")
ok(reason(bsleep(lua, 1, bid)) == 'far', '体が無ければ、断る')
lua.execute('PEDS[1] = nil')
lua2 = fresh(config_after_load='Config.Bag.Sleep.Enabled = false')
bplace(lua2, 1, 1000, 1000, 100, 450, 2)
ok(reason(bsleep(lua2, 1, bags_of(lua2, 1)[0]['id'])) == 'unavailable', '設定で Sleep.Enabled = false なら、寝られない')

# ---- 6. 再起動・アイテム ---------------------------------------------------------------------------------------------------------
lua = fresh()
bplace(lua, 1, 1000, 1000, 100, 450, 2)
lua = fresh(keep_db=True)
bl = bags_of(lua, 1)
ok(len(bl) == 1 and (bl[0]['x'], bl[0]['rz'], bl[0]['v'], bl[0]['mine']) == (1.0, 45.0, 2, True), f'再起動しても、寝袋が戻る(持ち主の目には mine): {[dict(b.items()) for b in bl]}')
cur.execute('UPDATE sst_bags SET v = 99')
lua = fresh(keep_db=True)
ok(1 <= bags_of(lua, 1)[0]['v'] <= nv, '壊れた見た目の番号は、範囲の中に直して読む')

lua = fresh()
lua.execute("USE(1, 'sleeping_bag', 3)")
ev = lua.eval("T.lastEvent('scrap_shelter:client:free:start')")
ok(ev is not None and ev['target'] == 1 and ev['args'][1] == 'bag', '寝袋のアイテムを使うと、自由配置(bag)に入る')
lua.execute('CHARS[1] = nil')
n = lua.eval("T.events('scrap_shelter:client:free:start')")
lua.execute("USE(1, 'sleeping_bag', 3)")
ok(lua.eval("T.events('scrap_shelter:client:free:start')") == n, 'キャラクターが無ければ、何も起きない')

drop_tables()
print(f'{COUNT[0] - len(FAILS)} OK / {len(FAILS)} NG')
sys.exit(1 if FAILS else 0)
