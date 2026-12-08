"""scrap_shelter の「自由に置く物(壁材)」(server/objects.lua)を、FiveM / ox_lib / Bridge の偽物(モック)と、本物の MariaDB で試験する。
表は、試験用の名前の頭(sst_)で作り、終わったら消す。FiveM のサーバー(ゲーム)は使わない。

使い方(lupa と pymysql が入った Python で):
    python -X utf8 tools/test/test_objects.py <リソースのフォルダ> <DB 接続情報のファイル(qbox_db_credentials.txt)>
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
    -- 収納(ox_inventory の stash の偽物): 登録・開く・中身の数・消す
    stashSupported = function() return STASH.supported end,
    registerStash = function(id, label, slots, weight) STASH.registered[id] = { label = label, slots = slots, weight = weight } end,
    openStash = function(src, id) STASH.opened[#STASH.opened + 1] = { src = src, id = id } return STASH.openOk end,
    stashEmpty = function(id) return (STASH.items[id] or 0) == 0 end,
    clearStash = function(id) STASH.items[id] = nil STASH.cleared[#STASH.cleared + 1] = id end,
}
STASH = { supported = true, openOk = true, registered = {}, opened = {}, cleared = {}, items = {} }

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
ITEMS[1] = { shelter_floor = 40, shelter_wall = 40, shelter_ceiling = 20, shelter_door = 5, shelter_floor_card = 10, shelter_wall_card = 10, shelter_pillar = 20, shelter_stash = 8 }
ITEMS[2] = { shelter_floor = 10, shelter_wall = 10, shelter_ceiling = 10, shelter_door = 10, shelter_floor_card = 10, shelter_wall_card = 10, shelter_pillar = 10, shelter_stash = 10 }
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




def oplace(lua, src, kind, x, y, z, rz=0, wait=True, v=None, z0=None):
    if wait:
        lua.execute('MS = MS + 300')
    return lua.eval("function(...) return CALLBACKS['scrap_shelter:objects:place'](...) end")(src, kind, x, y, z, rz, v, z0)


def oremove(lua, src, oid):
    lua.execute('MS = MS + 300')
    return lua.eval("function(...) return CALLBACKS['scrap_shelter:objects:remove'](...) end")(src, oid)


def ostash(lua, src, oid):
    lua.execute('MS = MS + 300')
    return lua.eval("function(...) return CALLBACKS['scrap_shelter:objects:openStash'](...) end")(src, oid)


def ocount(where='1=1', args=()):
    return count('objects', where, args)


def dto_keys(d):
    return set(dict(d.items()))


drop_tables()

# ---- 1. 起動・家が無いとき ---------------------------------------------------------------------------------------------
lua = fresh()
ok(lua.eval("T.printed('Database ready: schema version 6')"), '起動で、表の版が 6 になる')
cur = conn.cursor()
cur.execute('SHOW COLUMNS FROM `sst_objects`')
cols = [r['Field'] for r in cur.fetchall()]
ok(cols == ['id', 'base_id', 'kind', 'x', 'y', 'z', 'rz', 'v', 'created'], f'自由に置く物の表の列(v = 見た目の番号): {cols}')
ok(reason(oplace(lua, 1, 'board', 1000, 1000, 0)) == 'firstfloor', '家(骨組み)が無いと、置けない')
ok(lua.eval("T.list(1)")['objects'] is not None and len(lua.eval("T.list(1)")['objects']) == 0, '一覧に、objects が入っている(最初は空)')

# ---- 2. 置く・検証 -------------------------------------------------------------------------------------------------------
res = place(lua, 1, 'floor', 0, 0)
ok(res['ok'] is True, '最初の床(骨組み)')
res = oplace(lua, 1, 'board', 1000, 1000, 0, 450)
ok(res['ok'] is True and res['left'] == 39 and res['object']['kind'] == 'board', f'板の壁を置ける: アイテムが 1 つ減る: {res["ok"]} {res["left"]}')
ok(dto_keys(res['object']) == {'id', 'base', 'kind', 'x', 'y', 'z', 'rz', 'v', 'z0'} and res['object']['x'] == 1.0 and res['object']['rz'] == 45.0, f'クライアントに送る形(メートル・度): {dict(res["object"].items())}')
cur.execute('SELECT kind, x, y, z, rz FROM sst_objects')
row = cur.fetchone()
ok(row == {'kind': 'board', 'x': 1000, 'y': 1000, 'z': 0, 'rz': 450}, f'ミリメートル・0.1 度の整数で保存: {row}')
ev = lua.eval("T.lastEvent('scrap_shelter:client:objects:add')")
ok(ev is not None and ev['target'] == -1 and ev['args'][1]['id'] == res['object']['id'], '全員に知らせる(-1)')
lst = lua.eval("T.list(1)")
ok(len(lst['objects']) == 1 and lst['objects'][1]['id'] == res['object']['id'], '一覧に出る(ほかの人にも見える)')
ok(len(lua.eval("T.list(2)")['objects']) == 1, '別のプレイヤーの一覧にも出る')

for label, args in (
    ('知らない種類', ('nothing', 1000, 1000, 0, 0)),
    ('種類が文字列でない', (5, 1000, 1000, 0, 0)),
    ('x が小数', ('board', 1000.5, 1000, 0, 0)),
    ('y が文字', ('board', 1000, 'a', 0, 0)),
    ('z が大きすぎる', ('board', 1000, 1000, 10 ** 8, 0)),
    ('向きが範囲の外(3600)', ('board', 1000, 1000, 0, 3600)),
    ('向きが負', ('board', 1000, 1000, 0, -1)),
    ('向きが小数', ('board', 1000, 1000, 0, 10.5)),
    ('向きが無い', ('board', 1000, 1000, 0, None)),
):
    r = oplace(lua, 1, *args)
    ok(reason(r) == 'invalid', f'[{label}] 断る: {reason(r)}')

ok(ocount() == 1, '断った分は、保存されない')
ok(oplace(lua, 1, 'board', 800, 800, 0)['ok'] is True, '(置く)')
ok(reason(oplace(lua, 1, 'board', 1000, 1000, 0, 0, wait=False)) == 'busy', '続けて押したら、断る(連打の制限)')

# 範囲(骨組みの足場の外側 1.5 m。床は x 0〜2 m)
ok(oplace(lua, 1, 'board', 3400, 1000, 0)['ok'] is True, '床の外側 1.4 m(x = 3.4 m)は、置ける')
ok(reason(oplace(lua, 1, 'board', 3600, 1000, 0)) == 'outside', '床の外側 1.6 m(x = 3.6 m)は、範囲の外')
ok(oplace(lua, 1, 'board', -1400, 1000, 0)['ok'] is True and oplace(lua, 1, 'board', 1000, -1400, 0)['ok'] is True, '反対側(x・y が負)も同じ')
ok(reason(oplace(lua, 1, 'board', 1000, 3600, 0)) == 'outside', 'y の向きも、範囲の外は断る')
ok(reason(oplace(lua, 1, 'board', 1000, 1000, 5000)) == 'outside', '高すぎる(5 m)は、範囲の外')
ok(reason(oplace(lua, 1, 'board', 1000, 1000, -1500)) == 'outside', '低すぎる(-1.5 m)は、範囲の外')
ok(oplace(lua, 1, 'board', 1000, 1000, 2000)['ok'] is True, '足場の面から 2 m の高さまでは、置ける(重ねて積める)')

# 体からの距離
lua.execute('POS[1] = { x = 60.0, y = 60.0, z = 1.0 }')
ok(reason(oplace(lua, 1, 'board', 1000, 1000, 0)) == 'far', '遠くからは、置けない')
lua.execute('PEDS[1] = 0')
ok(reason(oplace(lua, 1, 'board', 1000, 1000, 0)) == 'far', '体が無いときは、置けない')
lua.execute('PEDS[1] = nil; POS[1] = { x = 1.0, y = 1.0, z = 1.0 }')

# アイテム
n = ocount()
lua.execute('ITEMS[1].shelter_wall = 0')
ok(reason(oplace(lua, 1, 'board', 1000, 1000, 0)) == 'noitem' and ocount() == n, 'アイテムが無ければ、置けない(保存もされない)')
lua.execute('ITEMS[1].shelter_wall = 40')
lua.execute('NOREMOVE[1] = true')
ok(reason(oplace(lua, 1, 'board', 1000, 1000, 0)) == 'noitem' and ocount() == n, 'アイテムを引けなかったら、置かない(保存したものも消す)')
lua.execute('NOREMOVE[1] = nil')
lua.execute('CHARS[1] = nil')
ok(reason(oplace(lua, 1, 'board', 1000, 1000, 0)) == 'nochar', 'キャラクターが無ければ、断る')
lua.execute("CHARS[1] = 'CHAR1'")

# 段ボール(別のアイテム)
r = oplace(lua, 1, 'card', 500, 500, 870, 900)
ok(r['ok'] is True and lua.eval('ITEMS[1].shelter_wall_card') == 9 and r['left'] == 9, '段ボールの壁は、別のアイテム(shelter_wall_card)を使う')

# ---- 3. 上限・外す ---------------------------------------------------------------------------------------------------------
lua = fresh(config_after_load='Config.Build.Limits.wall = 3')
place(lua, 1, 'floor', 0, 0)
ids = []
for i in range(3):
    r = oplace(lua, 1, 'board', 500 + i * 300, 1000, 0)
    ids.append(r['object']['id'] if r['ok'] is True else None)
ok(all(ids), f'上限(3)まで置ける: {ids}')
ok(reason(oplace(lua, 1, 'board', 1000, 1000, 0)) == 'limit', '上限を超えたら、断る')
r = oremove(lua, 1, ids[0])
ok(r['ok'] is True and lua.eval('ITEMS[1].shelter_wall') == 37 and ocount() == 2, f'外すと、行が消える。アイテムは戻らない(壊れる): {dict(r.items())}')
ev = lua.eval("T.lastEvent('scrap_shelter:client:objects:remove')")
ok(ev is not None and ev['target'] == -1 and ev['args'][1] == ids[0], '外したことを、全員に知らせる')
ok(oplace(lua, 1, 'board', 1000, 1000, 0)['ok'] is True, '1 つ外したら、また置ける(数えなおされる)')
ok(reason(oremove(lua, 1, ids[0])) == 'invalid', 'もう無い物は、断る')
ok(reason(oremove(lua, 1, 'x')) == 'invalid' and reason(oremove(lua, 1, 1.5)) == 'invalid', '番号が整数でなければ、断る')
ok(reason(oremove(lua, 2, ids[1])) == 'notmine', 'ほかの人の物は、外せない')
lua.execute('POS[1] = { x = 60.0, y = 60.0, z = 1.0 }')
ok(reason(oremove(lua, 1, ids[1])) == 'far', '遠くからは、外せない')
lua.execute('POS[1] = { x = 1.0, y = 1.0, z = 1.0 }; CANCARRY[1] = true')
ok(oremove(lua, 1, ids[1])['ok'] is True and ocount() == 2, '持ち物がいっぱいでも外せる(アイテムは戻らないので)')
lua.execute('CANCARRY[1] = nil')
lua.execute("POS[1] = { x = 60.0, y = 60.0, z = 1.0 }")
n_before = ocount()
ok(reason(oremove(lua, 1, ids[2])) == 'far' and ocount() == n_before, '断った分は、消えない')
lua.execute('POS[1] = { x = 1.0, y = 1.0, z = 1.0 }')

# ---- 4. 骨組みとの関係 ------------------------------------------------------------------------------------------------------
lua = fresh()
place(lua, 1, 'floor', 0, 0)
r = oplace(lua, 1, 'board', 1000, 1000, 0)
fid = lua.eval("T.list(1)")['pieces'][1]['id']
ok(reason(remove(lua, 1, fid)) == 'supports', '自由に置いた物が頼っている床は、外せない')
ok(ocount() == 1 and count('pieces') == 1, '断ったら、何も消えない')
ok(oremove(lua, 1, r['object']['id'])['ok'] is True and remove(lua, 1, fid)['ok'] is True, '物を先に外せば、床を外せる')
ok(count('bases') == 0, '最後の部品を外すと、家も消える')

place(lua, 1, 'floor', 0, 0)
place(lua, 1, 'floor', 1, 0)
f0 = [p for p in lua.eval("T.list(1)")['pieces'].values() if p['gx'] == 0][0]['id']
oplace(lua, 1, 'board', 3000, 1000, 0)           # 2 つ目の床(x 2〜4)の近く。床 0 を外しても、範囲の中
ok(remove(lua, 1, f0)['ok'] is True, '別の床がまだ支えているなら、床は外せる')
place(lua, 1, 'floor', 0, 0)
oplace(lua, 1, 'board', -1200, 1000, 0)          # 床 0(x 0〜2)の近く(外側 1.2 m)にだけ入る
f0 = [p for p in lua.eval("T.list(1)")['pieces'].values() if p['gx'] == 0][0]['id']
ok(reason(remove(lua, 1, f0)) == 'supports', '外すと、範囲の外になる物があるなら、断る')

# ---- 5. ほかの人の家・建てられない円 ---------------------------------------------------------------------------------------------
lua = fresh()
place(lua, 1, 'floor', 0, 0)
place(lua, 1, 'floor', 1, 0)                      # 1 番: x 0〜4 → 範囲は、x 5.5 まで
lua.execute('POS[2] = { x = 7.0, y = 1.0, z = 1.0 }')
res = place(lua, 2, 'floor', 3, 0)                # 2 番: x 6〜8 → 範囲は、x 4.5 から
ok(res['ok'] is True, '2 番の家(1 番の隣)')
ok(oplace(lua, 1, 'board', 4400, 1000, 0)['ok'] is True, '自分の範囲だけの所には、置ける(x = 4.4 m)')
ok(reason(oplace(lua, 1, 'board', 5000, 1000, 0)) == 'foreign', 'ほかの人の家の範囲に入る所には、置けない(x = 5.0 m)')
ok(oplace(lua, 2, 'board', 6500, 1000, 0)['ok'] is True, '2 番は、自分の範囲に置ける')
ok(reason(oplace(lua, 2, 'board', 5000, 1000, 0)) == 'foreign', '2 番にとっても、範囲が重なる所は、断る(お互いさま)')

lua = fresh(config_after_load='Config.Build.Forbidden = { { x = 1.0, y = 1.0, radius = 0.5 } }')
res = place(lua, 1, 'floor', 1, 0)
ok(res['ok'] is True, '禁止の円(床の外)に、床は置ける')
ok(reason(oplace(lua, 1, 'board', 1200, 1000, 0)) == 'forbidden', '建てられない円の中には、置けない')
ok(oplace(lua, 1, 'board', 2500, 1000, 0)['ok'] is True, '円の外は置ける')

# ---- 6. 再起動・片付け ---------------------------------------------------------------------------------------------------
lua = fresh()
place(lua, 1, 'floor', 0, 0)
oplace(lua, 1, 'board', 1000, 1000, 0, 450)
oplace(lua, 1, 'card', 500, 500, 870, 900)
lua = fresh(keep_db=True, config_after_load='Config.Build.Limits.wall = 2')
lst = lua.eval("T.list(1)")
got = sorted((o['kind'], o['x'], o['y'], o['z'], o['rz']) for o in lst['objects'].values())
ok(got == [('board', 1.0, 1.0, 0.0, 45.0), ('card', 0.5, 0.5, 0.87, 90.0)], f'再起動しても、同じ物が戻る: {got}')
ok(reason(oplace(lua, 1, 'board', 800, 800, 0)) == 'limit', '再起動したあとも、数が数えられている(上限 2)')
bad = conn.cursor()
bad.execute("INSERT INTO sst_objects (base_id, kind, x, y, z, rz) VALUES (999, 'board', 0, 0, 0, 0), (%s, 'nokind', 0, 0, 0, 0)", (lua.eval("T.list(1)")['mine'],))
lua = fresh(keep_db=True)
ok(len(lua.eval("T.list(1)")['objects']) == 2, '家が無い・知らない種類の行は、読み込まない')

lua.execute("CMDS['scrap_clearbase'].cb(0, { target = 1 }, '')")
ok(count('bases') == 0 and count('pieces') == 0 and ocount('base_id <> 999') == 0, '/scrap_clearbase は、自由に置いた物も消す')
rm = [e for e in (lua.eval('EVENTS')[i] for i in range(1, int(lua.eval('#EVENTS')) + 1)) if e['n'] == 'scrap_shelter:client:objects:remove']
ok(len(rm) == 2, f'消した物を、全員に知らせる: {len(rm)}')
ok(len(lua.eval("T.list(1)")['objects']) == 0, '一覧からも消える')

# ---- 7. 壁のアイテムと、格子の壁 -------------------------------------------------------------------------------------------------
lua = fresh()
lua.execute("USE(1, 'shelter_wall', 3)")
ev = lua.eval("T.lastEvent('scrap_shelter:client:free:start')")
ok(ev is not None and ev['target'] == 1 and ev['args'][1] == 'board', '板の壁のアイテムを使うと、自由配置に入る(board)')
lua.execute("USE(1, 'shelter_wall_card', 3)")
ev = lua.eval("T.lastEvent('scrap_shelter:client:free:start')")
ok(ev['args'][1] == 'card', '段ボールの壁のアイテムは、card')
n0 = lua.eval("T.events('scrap_shelter:client:build:start')")
lua.execute("USE(1, 'shelter_floor', 3)")
ok(lua.eval("T.events('scrap_shelter:client:build:start')") == n0 + 1, '床のアイテムは、いままでどおり建築モード')
lua.execute('CHARS[1] = nil')
n1 = lua.eval("T.events('scrap_shelter:client:free:start')")
lua.execute("USE(1, 'shelter_wall', 3)")
ok(lua.eval("T.events('scrap_shelter:client:free:start')") == n1, 'キャラクターが無ければ、何も起きない')
lua.execute("CHARS[1] = 'CHAR1'")
place(lua, 1, 'floor', 0, 0)
ok(reason(place(lua, 1, 'wall', 0, 0, 0)) == 'gridwall' and reason(place(lua, 1, 'wall_card', 0, 0, 0)) == 'gridwall', '格子の壁は、新しく置けない(GridWalls = false)')
ok(place(lua, 1, 'door', 0, 0, 0)['ok'] is True and place(lua, 1, 'pillar', 0, 0)['ok'] is True, 'ドアと柱は、格子のまま置ける')

lua = fresh(config_after_load='Config.Build.GridWalls = true')
place(lua, 1, 'floor', 0, 0)
ok(place(lua, 1, 'wall', 0, 0, 0)['ok'] is True, 'GridWalls = true なら、格子の壁も置ける(前の方式)')
n0 = lua.eval("T.events('scrap_shelter:client:build:start')")
lua.execute("USE(1, 'shelter_wall', 3)")
ok(lua.eval("T.events('scrap_shelter:client:build:start')") == n0 + 1, 'GridWalls = true なら、壁のアイテムは、建築モード(格子)に入る')
legacy = lua.eval("T.list(1)")['pieces']
lua = fresh(keep_db=True)
ok(len(lua.eval("T.list(1)")['pieces']) == len(legacy), '置いた格子の壁は、GridWalls = false にしても残る')
wid = [p for p in lua.eval("T.list(1)")['pieces'].values() if p['kind'] == 'wall'][0]['id']
ok(remove(lua, 1, wid)['ok'] is True, '残った格子の壁は、外せる')

# ---- 8. 見た目(variant)と材質 ---------------------------------------------------------------------------------------------------
lua = fresh()
place(lua, 1, 'floor', 0, 0)
nb = int(lua.eval('#Config.Build.Materials.board.variants'))
nc = int(lua.eval('#Config.Build.Materials.card.variants'))
ok(nb >= 4 and nc >= 4 and int(lua.eval('#Config.Build.Materials.tin.variants')) >= 3, f'壁材ごとに、見た目が複数ある: 木 {nb}・段ボール {nc}')
r = oplace(lua, 1, 'board', 1000, 1000, 0, 0, v=3)
ok(r['ok'] is True and r['object']['v'] == 3, '見た目の番号(3)を指定して置ける')
cur.execute('SELECT v FROM sst_objects WHERE id = %s', (r['object']['id'],))
ok(cur.fetchone()['v'] == 3, '見た目の番号が、保存される')
r = oplace(lua, 1, 'board', 1200, 1000, 0)
ok(r['ok'] is True and r['object']['v'] == 1, '見た目を指定しなければ、1 番')
for label, vv in (('0', 0), ('範囲の外', nb + 1), ('負', -1), ('小数', 1.5), ('文字', 'a')):
    ok(reason(oplace(lua, 1, 'board', 1000, 1000, 0, 0, v=vv)) == 'invalid', f'見た目の番号が {label} なら、断る')
ok(oplace(lua, 1, 'board', 1400, 1000, 0, 0, v=nb)['ok'] is True, '見た目の番号は、最後の番号まで置ける')
lua.execute("ITEMS[1].shelter_wall_tin = 5")
r = oplace(lua, 1, 'tin', 1000, 1000, 0)
ok(r['ok'] is True and lua.eval('ITEMS[1].shelter_wall_tin') == 4, 'トタンの壁は、トタンの壁のアイテム(shelter_wall_tin)を使う')
lua = fresh(keep_db=True)
v3 = [o for o in lua.eval("T.list(1)")['objects'].values() if o['kind'] == 'board' and o['v'] == 3]
ok(len(v3) == 1, '再起動しても、見た目の番号が戻る')
cur.execute("UPDATE sst_objects SET v = 99 WHERE id = %s", (v3[0]['id'],))
lua = fresh(keep_db=True)
fixed = [o for o in lua.eval("T.list(1)")['objects'].values() if o['id'] == v3[0]['id']][0]
ok(1 <= fixed['v'] <= nb, f'壊れた見た目の番号(99)は、範囲の中に直して読む: {fixed["v"]}')

# ---- 9. 柱の規則 ---------------------------------------------------------------------------------------------------------------
lua = fresh(config_after_load='Config.Build.WallsNeedPillars = true')
lua.execute('ITEMS[1].shelter_wall_tin = 5')
place(lua, 1, 'floor', 0, 0)                           # 1 マスの拠点
ok(oplace(lua, 1, 'card', 1000, 1000, 870)['ok'] is True, '1 マスの拠点: 段ボールの壁は、柱が無くても置ける')
ok(reason(oplace(lua, 1, 'board', 1000, 1000, 0)) == 'wallpillar', '1 マスの拠点でも、木の壁は、柱が要る')
ok(reason(oplace(lua, 1, 'tin', 1000, 1000, 0)) == 'wallpillar', '金属の壁も、柱が要る')
ok(place(lua, 1, 'pillar', 0, 0)['ok'] is True, '(柱を立てる)')
ok(oplace(lua, 1, 'board', 1000, 1000, 0)['ok'] is True, '柱が近くにあれば、木の壁も置ける')
ok(oplace(lua, 1, 'tin', 2100, 100, 0)['ok'] is True, '柱から 2.2 m 以内なら、置ける(2.1 m, 0.1 m → 柱 (0, 0) から 2.1 m)')
ok(reason(oplace(lua, 1, 'board', 2300, 1500, 0)) == 'wallpillar', '柱から 2.2 m より遠い所は、断る(2.3 m, 1.5 m → 2.7 m)')
ok(reason(oplace(lua, 1, 'board', 1000, 1000, 5000)) == 'outside', '高さが範囲の外なら、柱の前に、範囲の外で断る')
place(lua, 1, 'floor', 1, 0)                           # 2 マスの拠点
ok(reason(oplace(lua, 1, 'card', 3000, 1000, 870)) == 'wallpillar', '2 マスの拠点では、段ボールも、柱が要る(柱 (0, 0) から 3.2 m)')
ok(oplace(lua, 1, 'card', 1000, 1100, 870)['ok'] is True, '柱の近くなら、2 マスの拠点の段ボールも置ける')
place(lua, 1, 'pillar', 2, 0)
ok(oplace(lua, 1, 'card', 3000, 1000, 870)['ok'] is True, '遠い側にも柱を立てれば、そこにも置ける')
lua = fresh(config_after_load='Config.Build.WallsNeedPillars = true')
place(lua, 1, 'floor', 0, 0)
ok(oplace(lua, 1, 'card', 1000, 1000, 870)['ok'] is True, '柱の規則は、新しい家で、またはじめから')

# ---- 10. 段ボールの床・天井(自由配置)-------------------------------------------------------------------------------------------------
lua = fresh(config_after_load='Config.Build.WallsNeedPillars = true')
lua.execute('ITEMS[1].shelter_floor_card = 10; ITEMS[1].shelter_ceiling_card = 10; ITEMS[2].shelter_floor_card = 10')
ok(reason(oplace(lua, 1, 'cardroof', 1000, 1000, 2100)) == 'firstfloor', '家が無いときは、天井(屋根)は置けない')
ok(reason(oplace(lua, 1, 'cardfloor', 1000, 1000, 30, z0=0.0)) is None, '家が無くても、段ボールの床は置ける(家が始まる)')
cur2 = conn.cursor()
cur2.execute('SELECT id, owner, z0 FROM sst_bases')
brow = cur2.fetchall()
ok(len(brow) == 1 and brow[0]['owner'] == 'CHAR1' and brow[0]['z0'] == 0.0 and count('pieces') == 0 and count('objects') == 1, f'家の行ができる(地面の高さ z0 = 0)・格子の部品は 0・自由に置いた物は 1: {brow}')
ok(lua.eval('ITEMS[1].shelter_floor_card') == 9, 'アイテムが 1 つ減る')
lst = lua.eval("T.list(1)")
ok(lst['mine'] == brow[0]['id'] and len(lst['objects']) == 1 and lst['objects'][1]['z0'] == 0.0 and lst['objects'][1]['kind'] == 'cardfloor', '一覧: 自分の家の番号・物に、家の地面の高さ(z0)が付く')
ok(oplace(lua, 1, 'cardfloor', 2200, 1000, 30)['ok'] is True, '段ボールの床を、続けて置ける(自由な位置・重なってよい)')
# 足場: 床の中心から 2.2 m 以内(格子の部品が無くても)。床 2 枚 = 1 マスなので、屋根に、柱は要らない
ok(oplace(lua, 1, 'cardroof', 1000, 1000, 2100)['ok'] is True, '段ボールの床 2 枚(1 マスぶん)の家の上には、天井(屋根)を、柱無しで置ける')
ok(oplace(lua, 1, 'cardfloor', 3000, 1000, 30)['ok'] is True, '(3 枚目)')
ok(reason(oplace(lua, 1, 'board', 1500, 1500, 0)) == 'wallpillar', '木の壁は、柱が要る(格子の部品が無いので、柱も無い)')
ok(reason(oplace(lua, 1, 'cardfloor', 9000, 9000, 30)) == 'outside', '足場から遠い所には、床も置けない')
ok(reason(oplace(lua, 1, 'card', 9000, 9000, 780)) == 'outside', '足場から遠い所には、壁も置けない')
# 大きさ: 床 3 枚 = 2 マス → 段ボールの壁も、柱が要る
ok(reason(oplace(lua, 1, 'card', 1500, 1500, 780)) == 'wallpillar', '床が 3 枚(2 マスぶん)になると、段ボールの壁も、柱が要る')
ok(reason(oplace(lua, 1, 'cardroof', 1500, 1500, 2100)) == 'wallpillar', '天井(屋根)も、同じ')
# 柱は、格子の部品。家に、格子の最初の床を置ける(段ボールの床だけの家に、パレットの床を足す)
r = place(lua, 1, 'floor', 0, 0)
ok(r['ok'] is True and r['piece']['z0'] == 0.0, '段ボールの床だけの家にも、格子の床(パレット)を、最初の床として置ける(家の地面の高さは、そのまま)')
ok(count('bases') == 1, '家は、1 つのまま')
ok(place(lua, 1, 'pillar', 0, 0)['ok'] is True, '(柱を立てる)')
ok(oplace(lua, 1, 'card', 1500, 1500, 780)['ok'] is True, '柱が近くにあれば、置ける')

# 他人の家の範囲
lua = fresh()
lua.execute('ITEMS[1].shelter_floor_card = 10; ITEMS[2].shelter_floor_card = 10; POS[2] = { x = 2.0, y = 1.0, z = 1.0 }')
ok(oplace(lua, 1, 'cardfloor', 1000, 1000, 30, z0=0.0)['ok'] is True, '(1 番が、段ボールの床で家を始める)')
ok(reason(oplace(lua, 2, 'cardfloor', 2500, 1000, 30, z0=0.0)) == 'foreign', '2 番は、1 番の家の範囲(床から 2.2 m 以内)には、床を置けない')
lua.execute('POS[2] = { x = 7.0, y = 1.0, z = 1.0 }')
ok(oplace(lua, 2, 'cardfloor', 7000, 1000, 30, z0=0.0)['ok'] is True and count('bases') == 2, '離れた所なら、2 番も、自分の家を始められる')
r = oplace(lua, 1, 'cardfloor', 1500, 1000, 30, z0=5.0)
ok(r['ok'] is True and count('bases') == 2, '家がある人が、z0 を送っても、無視する(家の地面の高さは、変わらない)')

# 最初の床: 検証
lua = fresh()
lua.execute('ITEMS[1].shelter_floor_card = 10')
for label, z0 in (('z0 が無い', None), ('z0 が文字', 'a'), ('z0 が大きすぎる', 10 ** 9)):
    ok(reason(oplace(lua, 1, 'cardfloor', 1000, 1000, 30, z0=z0)) == 'invalid', f'[{label}] 家を始めるときは、z0 が要る・断る')
ok(reason(oplace(lua, 1, 'cardfloor', 1000, 1000, 30, z0=20.0)) == 'zfar', '申告した地面の高さが、足元から離れすぎていたら、断る')
ok(count('bases') == 0 and count('objects') == 0, '断った分は、保存されない')
lua.execute('NOREMOVE[1] = true')
ok(reason(oplace(lua, 1, 'cardfloor', 1000, 1000, 30, z0=0.0)) == 'noitem' and count('bases') == 0 and count('objects') == 0, 'アイテムを引けなかったら、家も物も、保存しない(元にもどす)')
lua.execute('NOREMOVE[1] = nil')
lua.execute('POS[1] = { x = 1.0, y = 1.0, z = 1.0 }; Config.Build.Forbidden = { { x = 1.0, y = 1.0, radius = 0.5 } }')
ok(reason(oplace(lua, 1, 'cardfloor', 1000, 1000, 30, z0=0.0)) == 'forbidden', '建てられない円の中では、家を始められない')

# 外す・片付け
lua = fresh()
lua.execute('ITEMS[1].shelter_floor_card = 10')
f1 = oplace(lua, 1, 'cardfloor', 1000, 1000, 30, z0=0.0)['object']['id']
f2 = oplace(lua, 1, 'cardfloor', 2500, 1000, 30)['object']['id']
c1 = oplace(lua, 1, 'card', 1800, 1300, 780)['object']['id']
far_ = oplace(lua, 1, 'card', 4300, 1000, 780)
ok(far_['ok'] is True, '(床 f2 の近くだけにある壁)')
ok(reason(oremove(lua, 1, f2)) == 'supports', 'ほかの物が頼っている床(足場)は、外せない')
ok(oremove(lua, 1, far_['object']['id'])['ok'] is True and oremove(lua, 1, f2)['ok'] is True, '頼っている物を先に外せば、床も外せる')
ok(oremove(lua, 1, c1)['ok'] is True, '壁を外す')
ok(count('bases') == 1, '(まだ床 f1 がある)')
ok(oremove(lua, 1, f1)['ok'] is True and count('bases') == 0 and count('objects') == 0, '最後の物を外すと、家が消える(空の家を残さない)')
lua = fresh()
lua.execute('ITEMS[1].shelter_floor_card = 10')
oplace(lua, 1, 'cardfloor', 1000, 1000, 30, z0=0.0)
place(lua, 1, 'floor', 0, 0)
pid = int(lua.eval("T.list(1)")['pieces'][1]['id'])
ok(remove(lua, 1, pid)['ok'] is True and count('bases') == 1 and count('objects') == 1, '格子の部品を全部外しても、段ボールの床が残っていれば、家は消えない(段ボールの床を、消さない)')
lua = fresh(keep_db=True)
ok(len(lua.eval("T.list(1)")['objects']) == 1 and lua.eval("T.list(1)")['mine'] is not None, '再起動しても、段ボールの床だけの家が残る')

# ---- 11. 見えないマス(段ボールの床のマスを、床として使う)------------------------------------------------------------------------------
lua = fresh(config_after_load='Config.Build.WallsNeedPillars = true')
lua.execute('ITEMS[1].shelter_floor_card = 10')
ok(reason(place(lua, 1, 'pillar', 0, 0)) == 'firstfloor', '(家が無いと、柱は置けない)')
f1 = oplace(lua, 1, 'cardfloor', 1000, 1000, 30, z0=0.0)
ok(f1['ok'] is True, '(段ボールの床で家を始める。中心 (1, 1) = マス (0, 0))')
fid = int(f1['object']['id'])
ok(place(lua, 1, 'pillar', 0, 0)['ok'] is True, '段ボールの床のマス(見えないマス)の角(0, 0)に、柱を立てられる')
ok(place(lua, 1, 'pillar', 1, 1)['ok'] is True and place(lua, 1, 'pillar', 1, 0)['ok'] is True, 'ほかの角にも立てられる')
ok(reason(place(lua, 1, 'pillar', 4, 4)) == 'nofloor', '見えないマスから離れた角には、立てられない')
ok(place(lua, 1, 'ceiling', 0, 0)['ok'] is True, '柱 2 本以上で、見えないマスの上に、天井(パレット = 2 階の床)を置ける')
ok(place(lua, 1, 'floor', 1, 0)['ok'] is True, '見えないマスのとなりに、格子の床(パレット)を、つなげて置ける')
ok(place(lua, 1, 'floor', 0, 0)['ok'] is True, '見えないマス自身にも、格子の床(パレット)を置ける(本物の床になる)')
ok(reason(place(lua, 1, 'floor', 0, 0)) == 'occupied', '本物の床は、同じマスに 1 つだけ')
ok(count('bases') == 1 and count('pieces') == 6, f'家は 1 つ・格子の部品は 6 つ: {count("pieces")}')
# 外す: 見えないマスに頼る部品があるあいだは、その段ボールの床を外せない
lua = fresh()
lua.execute('ITEMS[1].shelter_floor_card = 10')
fid = int(oplace(lua, 1, 'cardfloor', 1000, 1000, 30, z0=0.0)['object']['id'])
pr = place(lua, 1, 'pillar', 0, 0)
ok(reason(oremove(lua, 1, fid)) == 'supports', '柱が、その床のマス(見えないマス)に立っているあいだは、段ボールの床を外せない')
ok(remove(lua, 1, int(pr['piece']['id']))['ok'] is True and oremove(lua, 1, fid)['ok'] is True, '柱を先に外せば、床も外せる')
# 同じマスに床が 2 枚: 1 枚外しても、マスは、まだ見えない床としてある
lua = fresh()
lua.execute('ITEMS[1].shelter_floor_card = 10')
a = oplace(lua, 1, 'cardfloor', 1000, 1000, 30, z0=0.0)['object']['id']
b = oplace(lua, 1, 'cardfloor', 1500, 1300, 30)['object']['id']
place(lua, 1, 'pillar', 0, 0)
ok(oremove(lua, 1, int(a))['ok'] is True, '同じマスに、段ボールの床が 2 枚あれば、1 枚外しても、柱は、孤立しない')
ok(reason(oremove(lua, 1, int(b))) == 'supports', '最後の 1 枚は、外せない(柱が頼っている)')
# 床の数: 見えないマスは、床の数を二重に数えない(段ボール 2 枚 = 1 マス)
lua = fresh(config_after_load='Config.Build.WallsNeedPillars = true')
lua.execute('ITEMS[1].shelter_floor_card = 10')
oplace(lua, 1, 'cardfloor', 1000, 1000, 30, z0=0.0)
oplace(lua, 1, 'cardfloor', 1500, 1300, 30)
ok(oplace(lua, 1, 'card', 1000, 1000, 780)['ok'] is True, '段ボール 2 枚(1 マス)で、段ボールの壁は、柱が要らない(見えないマスを足して、2 マスと数えない)')
place(lua, 1, 'pillar', 0, 0)
place(lua, 1, 'pillar', 1, 0)
ok(oplace(lua, 1, 'card', 1000, 1000, 780)['ok'] is True, '柱を立てたあとも、同じ')
# 再起動
lua = fresh(keep_db=True)
ok(place(lua, 1, 'pillar', 1, 1)['ok'] is True, '再起動しても、見えないマスの角に、柱を立てられる')

# ---- 12. 段ボールの床だけの家で、ほかの部品も、全部使える(通しの試験)----------------------------------------------------------------------
lua = fresh(config_after_load='Config.Build.WallsNeedPillars = true')
lua.execute('ITEMS[1].shelter_floor_card = 20; ITEMS[1].shelter_ceiling_card = 20; ITEMS[1].shelter_wall_tin = 20; ITEMS[1].shelter_door = 10; ITEMS[1].shelter_pillar = 40; ITEMS[1].shelter_ceiling = 20; ITEMS[1].shelter_floor = 40')
fc = oplace(lua, 1, 'cardfloor', 1000, 1000, 30, z0=0.0)
ok(fc['ok'] is True, '(段ボールの床だけの家 = 見えないマス (0, 0))')
fcid = int(fc['object']['id'])
door = place(lua, 1, 'door', 0, 0, 0)
ok(door['ok'] is True, 'ドア: 見えないマスのふち(南のふち)に置ける')
ok(place(lua, 1, 'door', 0, 0, 1)['ok'] is True, 'ドア: 西のふちにも置ける')
ok(reason(place(lua, 1, 'door', 5, 5, 0)) == 'noconnect', 'ドア: 見えないマスから離れたふちには、置けない')
tg = door_toggle = lua.eval("function(src, id) MS = MS + 300 return T.door(src, id) end")(1, int(door['piece']['id']))
ok(tg['ok'] is True and tg['state'] == 1, 'ドアを開けられる')
for c in ((0, 0), (1, 0), (0, 1), (1, 1)):
    ok(place(lua, 1, 'pillar', *c)['ok'] is True, f'柱: 見えないマスの角 {c}')
ok(place(lua, 1, 'ceiling', 0, 0)['ok'] is True, '天井(パレット = 2 階の床): 柱 4 本の上')
ok(place(lua, 1, 'pillar', 0, 0, 0, lvl=1)['ok'] is True and place(lua, 1, 'pillar', 1, 0, 0, lvl=1)['ok'] is True, '上の階の柱: 天井(2 階の床)の上に立てられる')
ok(place(lua, 1, 'ceiling', 0, 0, 0, lvl=1)['ok'] is True, '上の階の天井(屋根)')
ok(oplace(lua, 1, 'board', 1000, 1000, 0)['ok'] is True and oplace(lua, 1, 'tin', 500, 500, 0)['ok'] is True, '壁(板・トタン): 柱が近くにあれば、置ける')
ok(oplace(lua, 1, 'cardroof', 1000, 1000, 2100)['ok'] is True, '天井(段ボール): 柱の近くなら、置ける')
ok(reason(oremove(lua, 1, fcid)) == 'supports', '段ボールの床(見えないマス)は、柱・ドア・天井などが頼っているあいだは、外せない')
ok(reason(place(lua, 1, 'floor', 1, 1)) == 'noconnect', '格子の床(パレット): 見えないマスの斜めのマスには、つながらないので、置けない')
ok(place(lua, 1, 'floor', 1, 0)['ok'] is True and place(lua, 1, 'floor', 0, 0)['ok'] is True, '格子の床(パレット): 見えないマスの上・となりに、置ける')
ok(oplace(lua, 1, 'cardfloor', 3000, 1000, 30)['ok'] is True, '段ボールの床を、もう 1 枚(別のマス)')
ok(place(lua, 1, 'pillar', 2, 0)['ok'] is True, '2 枚目の段ボールの床の(となりのマスの)角にも、柱')
ok(oplace(lua, 1, 'tin', 2800, 700, 0)['ok'] is True, '壁(トタン): 新しい足場のそばにも、置ける')
# 外す順番
ok(remove(lua, 1, int(door['piece']['id']))['ok'] is True, 'ドアを外せる')
# 再起動
lua = fresh(keep_db=True, config_after_load='Config.Build.WallsNeedPillars = true')
lst = lua.eval("T.list(1)")
kinds = sorted(set(lst['pieces'][i]['kind'] for i in range(1, len(lst['pieces']) + 1)))
okinds = sorted(set(lst['objects'][i]['kind'] for i in range(1, len(lst['objects']) + 1)))
ok('door' in kinds and 'pillar' in kinds and 'ceiling' in kinds and 'floor' in kinds and 'cardfloor' in okinds and 'board' in okinds, f'再起動しても、全部が戻る: 部品 {kinds} / 物 {okinds}')
lua.execute('ITEMS[1].shelter_pillar = 10')
ok(reason(place(lua, 1, 'pillar', 5, 5)) == 'nofloor', '再起動後も、離れた角には、柱を立てられない')
# 火: 段ボールの床が燃え尽きても、止まらない(頼っていた部品は、残る)
cf2 = [o for o in lst['objects'].values() if o['kind'] == 'cardfloor']
ok(len(cf2) >= 1, '(段ボールの床が残っている)')
# 片付け
lua.execute("CMDS['scrap_clearbase'].cb(0, { target = 1 }, '')")
ok(count('bases') == 0 and count('pieces') == 0 and count('objects') == 0, '/scrap_clearbase: 部品も、自由に置いた物(段ボールの床を含む)も、全部消える')
ok(oplace(lua, 1, 'cardfloor', 1000, 1000, 30, z0=0.0)['ok'] is True, '片付けたあとは、また、段ボールの床から、始められる')


# ---- 13. 収納箱(アイテム用のスタッシュ)---------------------------------------------------------------------------------------------
lua = fresh(config_after_load='Config.Build.WallsNeedPillars = true; Config.Build.PillarlessCells = 0')
lua.execute('ITEMS[1].shelter_floor_card = 20; ITEMS[1].shelter_wall = 20')
ok(oplace(lua, 1, 'cardfloor', 1000, 1000, 30, z0=0.0)['ok'] is True, '(準備)段ボールの床から始める')
ok(reason(oplace(lua, 1, 'board', 1200, 1200, 0)) == 'wallpillar', '(準備)柱の要る設定では、柱が無いと、木の壁は置けない')
before = lua.eval('ITEMS[1].shelter_stash')
st = oplace(lua, 1, 'stash', 1200, 1200, 0)
ok(st['ok'] is True and lua.eval('ITEMS[1].shelter_stash') == before - 1, '収納箱: 柱が無くても置ける(柱は要らない)・アイテムが 1 つ減る')
sid = int(st['object']['id'])
sname = f'scrap_shelter_stash_{sid}'
reg = lua.eval(f"STASH.registered['{sname}']")
ok(reg is not None and reg['slots'] == 30 and reg['weight'] == 100000 and reg['label'] == LOCALE_EN['piece_stash'], f'置くと、ox_inventory の収納を登録する(枠 30・重さ 100 kg・名前は、物の番号から): {dict(reg.items()) if reg else None}')
ok(st['object']['kind'] == 'stash', 'クライアントへの形は、ほかの物と同じ(kind = stash)')

# 開く: 持ち主・近く
lua.execute('STASH.opened = {}')
ok(ostash(lua, 1, sid)['ok'] is True and lua.eval('#STASH.opened') == 1 and lua.eval('STASH.opened[1].id') == sname and lua.eval('STASH.opened[1].src') == 1, '持ち主が、近くで開くと、その箱の収納を開く')
ok(reason(ostash(lua, 2, sid)) == 'notmine', 'ほかの人は、開けられない(持ち主だけ)')
ok(reason(ostash(lua, 1, 999999)) == 'invalid' and reason(ostash(lua, 1, 'x')) == 'invalid' and reason(ostash(lua, 1, 1.5)) == 'invalid', '無い・変な番号は、断る')
fl = [o for o in lua.eval('Objects.state.objects').values() if o['kind'] == 'cardfloor'][0]
ok(reason(ostash(lua, 1, int(fl['id']))) == 'invalid', '収納箱でない物は、開けられない')
lua.execute('POS[1] = { x = 1.0, y = 1.0, z = 1.0 }; POS[1].x = 9.0')
ok(reason(ostash(lua, 1, sid)) == 'far', '遠く(3.5 m より遠い)からは、開けられない')
lua.execute('POS[1] = { x = 1.0, y = 1.0, z = 1.0 }')
lua.execute('STASH.openOk = false')
ok(reason(ostash(lua, 1, sid)) == 'unavailable', 'ox_inventory が開けなかったら、断る')
lua.execute('STASH.openOk = true')
lua.execute('CHARS[1] = nil')
ok(reason(ostash(lua, 1, sid)) == 'nochar', 'キャラクターが無ければ、断る')
lua.execute("CHARS[1] = 'CHAR1'")

# 解体: 中に物が入っていたら、できない
lua.execute(f"STASH.items['{sname}'] = 3")
ok(reason(oremove(lua, 1, sid)) == 'notempty' and ocount('kind = %s', ('stash',)) == 1, '中に物が入っている箱は、解体できない(箱は残る)')
lua.execute(f"STASH.items['{sname}'] = nil")
ok(oremove(lua, 1, sid)['ok'] is True and ocount('kind = %s', ('stash',)) == 0, '空にすれば、解体できる')

lua.execute('ITEMS[1].shelter_stash = 0')
ok(reason(oplace(lua, 1, 'stash', 1000, 1300, 0)) == 'noitem', 'アイテムが無ければ、置けない')
lua.execute('ITEMS[1].shelter_stash = 8')

# 上限・個数
ids = []
for i in range(6):
    r = oplace(lua, 1, 'stash', 1000 + i * 100, 1000, 0)
    ok(r['ok'] is True, f'収納箱 {i + 1} 個目')
    ids.append(int(r['object']['id']))
ok(reason(oplace(lua, 1, 'stash', 1700, 1000, 0)) == 'limit', '収納箱は、1 軒に 6 個まで(Limits.stash)')

# 壊れたとき(火・襲撃): 中身は無くなる(収納を空にする)
lua.execute(f"STASH.items['scrap_shelter_stash_{ids[0]}'] = 5; STASH.cleared = {{}}")
ok(lua.eval(f'Objects.destroy({ids[0]})') is True and lua.eval(f"STASH.cleared[1]") == f'scrap_shelter_stash_{ids[0]}', '壊れた(火など)収納箱は、中身が消える(収納を空にする)')

# 再起動: 登録し直す。ox_inventory を起動し直したときも、登録し直す
lua.execute('STASH.registered = {}')
lua = fresh(keep_db=True, config_after_load='Config.Build.WallsNeedPillars = true; Config.Build.PillarlessCells = 0')
ok(lua.eval(f"STASH.registered['scrap_shelter_stash_{ids[1]}']") is not None and lua.eval(f"STASH.registered['scrap_shelter_stash_{ids[0]}']") is None, '再起動のあと、残っている収納箱の収納を、登録し直す(壊れた箱の分は、登録しない)')
lua.execute('STASH.registered = {}')
lua.execute("HANDLERS['onServerResourceStart']('some_other_resource')")
ok(lua.eval('next(STASH.registered)') is None, '別の資源が起動しても、何もしない')
lua.execute("HANDLERS['onServerResourceStart']('ox_inventory')")
ok(lua.eval(f"STASH.registered['scrap_shelter_stash_{ids[1]}']") is not None, 'ox_inventory を起動し直したら、登録し直す')

# 片付け(/scrap_clearbase): 収納の中身も消える
lua.execute('STASH.cleared = {}')
lua.execute("CMDS['scrap_clearbase'].cb(0, { target = 1 }, '')")
ok(int(lua.eval('#STASH.cleared')) == 5 and ocount('kind = %s', ('stash',)) == 0, '/scrap_clearbase: 収納箱の中身も、消える(5 つ)')

# 収納が使えないインベントリ
lua = fresh()
lua.execute('ITEMS[1].shelter_floor_card = 20; STASH.supported = false')
oplace(lua, 1, 'cardfloor', 1000, 1000, 30, z0=0.0)
before = lua.eval('ITEMS[1].shelter_stash')
ok(reason(oplace(lua, 1, 'stash', 1200, 1200, 0)) == 'unavailable' and lua.eval('ITEMS[1].shelter_stash') == before, '収納が使えないインベントリでは、収納箱は置けない(アイテムは減らない)')

drop_tables()
print(f'{COUNT[0] - len(FAILS)} OK / {len(FAILS)} NG')
sys.exit(1 if FAILS else 0)
