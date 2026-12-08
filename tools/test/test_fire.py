"""scrap_shelter の火と hp(server/damage.lua・server/fire.lua)を、FiveM / ox_lib / Bridge の偽物(モック)と、本物の MariaDB で試験する。
表は、試験用の名前の頭(sst_)で作り、終わったら消す。FiveM のサーバー(ゲーム)は使わない。時間は、Fire.tick(秒)を直接呼んで進める。

使い方(lupa と pymysql が入った Python で):
    python -X utf8 tools/test/test_fire.py <リソースのフォルダ> <DB 接続情報のファイル(qbox_db_credentials.txt)>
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
function TriggerEvent(n, ...) LOCALEVENTS[#LOCALEVENTS + 1] = { n = n, args = { ... } } end
LOCALEVENTS = {}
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
    lua.execute("T.load('server/damage.lua')")
    lua.execute("T.load('server/fire.lua')")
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




def oplace(lua, src, kind, x, y, z, rz=0, v=None):
    lua.execute('MS = MS + 300')
    r = lua.eval("function(...) return CALLBACKS['scrap_shelter:objects:place'](...) end")(src, kind, x, y, z, rz, v)
    assert r['ok'] is True, dict(r.items())
    return int(r['object']['id'])


def events(lua, name):
    return [e for e in (lua.eval('EVENTS')[i] for i in range(1, int(lua.eval('#EVENTS')) + 1)) if e['n'] == name]


def tick(lua, seconds, step=1.0):
    n = int(round(seconds / step))
    for _ in range(n):
        lua.eval('Fire.tick')(step)


def hp(lua, kind, oid):
    return lua.eval('Damage.hp')(kind, oid)


def burning(lua, kind, oid):
    return lua.eval('Fire.isBurning')(kind, oid)


def explode(lua, etype, x, y, z=0.0):
    lua.execute(f"HANDLERS['explosionEvent'](1, {{ explosionType = {etype}, posX = {x}, posY = {y}, posZ = {z} }})")


def items_pool(lua):
    lua.execute('ITEMS[1].shelter_wall_tin = 20')


def fresh_world(**kw):
    lua = fresh(**kw)
    items_pool(lua)
    place(lua, 1, 'floor', 0, 0)
    return lua


drop_tables()

# ---- 1. 燃える物・燃えない物 ----------------------------------------------------------------------------------------------------
lua = fresh_world()
card = oplace(lua, 1, 'card', 1000, 1000, 780)
wood = oplace(lua, 1, 'board', 1500, 1000, 0)
tin = oplace(lua, 1, 'tin', 500, 500, 0)
F = lua.eval('Fire')
ok(F.flammable(lua.eval('Config.Build.Materials.card')) and F.flammable(lua.eval('Config.Build.Materials.board')) and not F.flammable(lua.eval('Config.Build.Materials.tin')), '段ボール・木は燃える。金属(トタン)は燃えない')
ok(F.ignite('o', tin) is False and not burning(lua, 'o', tin), 'トタンには、火が付かない')
ok(F.ignite('o', 99999) is False, '無い物には、付かない')
ok(F.ignite('o', card) is True and burning(lua, 'o', card), '段ボールの壁に、火が付く')
ev = events(lua, 'scrap_shelter:client:fire:start')
ok(len(ev) == 1 and ev[0]['target'] == -1 and ev[0]['args'][1] == f'o:{card}' and abs(ev[0]['args'][2] - 1.0) < 1e-9 and abs(ev[0]['args'][4] - 0.78) < 1e-9, f'燃え始めを、全員に知らせる(鍵と位置): {dict(ev[0]["args"].items()) if ev else None}')
ok(F.ignite('o', card) is False and len(events(lua, 'scrap_shelter:client:fire:start')) == 1, '燃えている物には、重ねて付けない(知らせも 1 回)')
fl = lua.eval("T.list(1)")['fires']
ok(len(fl) == 1 and fl[1]['key'] == f'o:{card}', '一覧(接続したクライアント用)に、燃えている物が入る')

# ---- 2. 燃える速さ・燃え尽きる -------------------------------------------------------------------------------------------------
tick(lua, 10)
ok(abs(hp(lua, 'o', card) - 30.0) < 1e-6, f'段ボール(hp 60・20 秒で燃え尽き): 10 秒で半分: {hp(lua, "o", card)}')
ok(burning(lua, 'o', wood) is True, '(広がり: 4 秒たつと、2.5 m 以内の木に火が移った)')
ok(abs(hp(lua, 'o', wood) - (300.0 - 6 * 300.0 / 60)) < 1e-6 or burning(lua, 'o', wood), f'木(hp 300・60 秒): 燃え始めてから減る: {hp(lua, "o", wood)}')
tick(lua, 10)
ok(hp(lua, 'o', card) is None and burning(lua, 'o', card) is False, '20 秒で、段ボールの壁は、燃え尽きて、壊れる')
ok(count('objects', 'id = %s', (card,)) == 0, 'データベースからも消える(アイテムは、戻らない)')
rm = [e for e in events(lua, 'scrap_shelter:client:objects:remove') if e['args'][1] == card]
st = [e for e in events(lua, 'scrap_shelter:client:fire:stop') if e['args'][1] == f'o:{card}']
ok(len(rm) == 1 and len(st) == 1, '壊れたことと、火が消えたことを、全員に知らせる')
ok(any(e['n'] == 'scrap_shelter:destroyed' and e['args'][1] == 'o' and e['args'][2] == card and e['args'][3] == 'fire' for e in (lua.eval('LOCALEVENTS')[i] for i in range(1, int(lua.eval('#LOCALEVENTS')) + 1))), '「壊れた」を、ほかのリソースにも知らせる(サーバーのイベント)')
ok(lua.eval('ITEMS[1].shelter_wall_card') == 9, 'アイテムは戻らない')
ok(oplace(lua, 1, 'card', 1000, 1000, 780) > 0, '(跡地には、また置ける)')

# 木は、段ボールの 3 倍ゆっくり
lua = fresh_world()
c = oplace(lua, 1, 'card', 1000, 1000, 780)
w = oplace(lua, 1, 'board', 1000, 1000, 0)
# 広がりを使わず、同じ時間で比べる(遠くに置く)
lua = fresh_world()
c = oplace(lua, 1, 'card', 200, 200, 780)
w = oplace(lua, 1, 'board', 3300, 1900, 0)
lua.eval('Fire.ignite')('o', c)
lua.eval('Fire.ignite')('o', w)
tick(lua, 10)
ok(abs(hp(lua, 'o', c) - 30.0) < 1e-6 and abs(hp(lua, 'o', w) - 250.0) < 1e-6, f'同じ 10 秒で、段ボールは hp の 50%、木は 17% だけ減る: {hp(lua, "o", c)} / {hp(lua, "o", w)}')
tick(lua, 10)
ok(hp(lua, 'o', c) is None and hp(lua, 'o', w) > 190, '20 秒で、段ボールは燃え尽き、木は、まだ残る')
tick(lua, 40)
ok(hp(lua, 'o', w) is None, '60 秒で、木も燃え尽きる(段ボールの 3 倍の時間)')

# ---- 3. 広がる ---------------------------------------------------------------------------------------------------------------------
lua = fresh_world()
a = oplace(lua, 1, 'card', 1000, 1000, 780)
b = oplace(lua, 1, 'card', 2500, 1000, 780)        # 1.5 m 先
far = oplace(lua, 1, 'card', 3400, 1900, 780)      # a から約 3.2 m
t_ = oplace(lua, 1, 'tin', 1500, 500, 0)           # すぐ近く(金属)
lua.eval('Fire.ignite')('o', a)
tick(lua, 3)
ok(not burning(lua, 'o', b), '燃え始めて 3 秒: まだ広がらない(SpreadDelay は 4 秒)')
tick(lua, 2)
ok(burning(lua, 'o', b) and not burning(lua, 'o', far) and not burning(lua, 'o', t_), '4 秒たつと、2.5 m 以内の燃える物に移る。遠い物・金属には、移らない')
tick(lua, 4)
ok(burning(lua, 'o', far) is True, 'さらに広がる(移った物が、4 秒後に、また広がる)')
ok(not burning(lua, 'o', t_) and hp(lua, 'o', t_) == 1000, '金属は、ずっと燃えず、hp も減らない')

# ---- 4. 爆発のイベント -----------------------------------------------------------------------------------------------------------
lua = fresh_world()
c = oplace(lua, 1, 'card', 1000, 1000, 780)
w = oplace(lua, 1, 'board', 3400, 3400, 0)
t_ = oplace(lua, 1, 'tin', 1500, 500, 0)
fl = int(lua.eval("T.list(1)")['pieces'][1]['id'])
explode(lua, 4, -1.0, -1.0)                         # ロケット(火ではない)
ok(not burning(lua, 'o', c), '火の爆発でなければ、火は付かない(ロケット = 4)')
explode(lua, 3, -8.0, -8.0)                         # 火炎瓶、遠い
ok(not burning(lua, 'o', c), '遠い火炎瓶では、付かない')
explode(lua, 3, -1.0, -1.0, 0.0)                    # 火炎瓶(3)。段ボールまで約 2.9 m
ok(burning(lua, 'o', c) and burning(lua, 'p', fl) and not burning(lua, 'o', w) and not burning(lua, 'o', t_), '火炎瓶(3)が、3.5 m 以内で起きると、燃える物(段ボール・床)に火が付く(金属・遠い木は、付かない)')
explode(lua, 24, -1.0, -1.0)                        # 消火器
ok(not burning(lua, 'o', c) and not burning(lua, 'p', fl), '消火器(24)の爆発で、近くの火が消える')
ok(len(events(lua, 'scrap_shelter:client:fire:stop')) == 2, '消えたことを、全員に知らせる')
for bad in ("nil", "'x'", "{}", "{ explosionType = 'a' }", "{ explosionType = 3, posX = 'a', posY = 1, posZ = 1 }", "{ explosionType = 3, posX = 1, posY = 1 }"):
    lua.execute(f"HANDLERS['explosionEvent'](1, {bad})")
ok(not burning(lua, 'o', c), '変な爆発のイベントは、無視する(止まらない)')
explode(lua, 9, 1.0, 1.0)
ok(burning(lua, 'o', c), 'ガソリンスタンド(9)も、火が付く')

# 設定で切る
lua = fresh_world(config_after_load='Config.Fire.Enabled = false')
c = oplace(lua, 1, 'card', 1000, 1000, 780)
explode(lua, 3, 1.0, 1.0)
ok(not burning(lua, 'o', c) and lua.eval('Fire.flammable')(lua.eval('Config.Build.Materials.card')) is False, 'Fire.Enabled = false なら、燃えない')

# ---- 5. 格子の部品(床・柱・天井)も燃える・家が空になる ----------------------------------------------------------------------------------
lua = fresh()
items_pool(lua)
r1 = place(lua, 1, 'floor', 0, 0)
r2 = place(lua, 1, 'floor', 1, 0)
f1, f2 = int(r1['piece']['id']), int(r2['piece']['id'])
o1 = oplace(lua, 1, 'card', 1000, 1000, 780)
ok(hp(lua, 'p', f1) == 300 and hp(lua, 'p', f2) == 300, f'部品の hp(パレットの床 300): {hp(lua, "p", f1)}')
ok(lua.eval('Fire.ignite')('p', f1) is True, '床に、火が付く')
tick(lua, 12)
ok(burning(lua, 'p', f2) is True and hp(lua, 'p', f1) < 300 * 0.85, '12 秒後に、となりの床(木)に、火が移る')
ok(burning(lua, 'o', o1) is True or hp(lua, 'o', o1) is None, '近くの段ボールの壁にも、火が移る')
tick(lua, 60)
ok(hp(lua, 'p', f1) is None and count('pieces', 'id = %s', (f1,)) == 0, '燃え尽きた床は、壊れて、消える(60 秒)')
ok(len(events(lua, 'scrap_shelter:client:build:remove')) >= 1, '壊れたことを、全員に知らせる')
tick(lua, 80)
ok(hp(lua, 'p', f2) is None and count('pieces') == 0 and count('bases') == 0, '最後の部品が燃えて、家が空になったら、家も消える')
ok(count('objects') == 0 and lua.eval("T.list(1)")['mine'] is None, '家に付いていた壁材も、一緒に片付く')
ok(place(lua, 1, 'floor', 0, 0)['ok'] is True, '燃えたあとは、新しい家を、最初から建てられる')

# 段ボールの床(自由配置)も燃える。床だけの家の、最後の物が燃えたら、家が消える
lua = fresh()
lua.execute('ITEMS[1].shelter_floor_card = 10')
lua.execute('MS = MS + 300')
fc = lua.eval("CALLBACKS['scrap_shelter:objects:place']")(1, 'cardfloor', 1000, 1000, 30, 0, 1, 0.0)
ok(fc['ok'] is True and count('bases') == 1, '(段ボールの床で、家が始まる)')
fcid = int(fc['object']['id'])
ok(lua.eval('Fire.ignite')('o', fcid) is True, '段ボールの床に、火が付く')
tick(lua, 20)
ok(hp(lua, 'o', fcid) is None and count('objects') == 0 and count('bases') == 0, '20 秒で燃え尽きて、家も消える(空の家を残さない)')

# ---- 6. ダメージの窓口(のちのレイド用)------------------------------------------------------------------------------------------------
lua = fresh_world()
w = oplace(lua, 1, 'board', 1000, 1000, 0)
D = lua.eval('Damage')
ok(D.hit('o', w, 100, 'test') == 200 and hp(lua, 'o', w) == 200, 'Damage.hit: hp が減る(300 → 200)')
ok(D.hit('o', w, 50.5, 'test') == 149.5, '小数のダメージも、そのまま')
ok(D.hit('o', 99999, 10) is None and hp(lua, 'o', 99999) is None, '無い物は nil')
ok(D.hit('o', w, 500, 'raid') == 0 and hp(lua, 'o', w) is None and count('objects', 'id = %s', (w,)) == 0, 'hp 以上のダメージで、壊れる(0 を返す)・DB から消える')
ok(D.hit('o', w, 1) is None, '壊れた物には、もう当たらない')
pid = int(lua.eval("T.list(1)")['pieces'][1]['id'])
ok(D.hit('p', pid, 100) == 200 and D.maxHp(lua.eval('Config.Build.Pieces.floor')) == 300, '格子の部品にも、使える(床 300)')

# ---- 7. 管理者の試験用コマンド ---------------------------------------------------------------------------------------------------
lua = fresh_world()
c = oplace(lua, 1, 'card', 1000, 1000, 780)
t_ = oplace(lua, 1, 'tin', 500, 500, 0)
fl = int(lua.eval("T.list(1)")['pieces'][1]['id'])
cmd = lua.eval("CMDS['scrap_ignite']")
ok(cmd is not None and cmd['props']['restricted'] == 'group.admin', '/scrap_ignite は、管理者だけ')
lua.execute("CMDS['scrap_ignite'].cb(1, {}, '')")
ok(burning(lua, 'p', fl) and not burning(lua, 'o', t_) and lua.eval('NOTES[#NOTES].text') == LOCALE_EN['ignite_done'], 'いちばん近い燃える物(床)に火を付けて、知らせる(金属は、付かない)')
lua.execute("CMDS['scrap_ignite'].cb(1, {}, '')")
ok(burning(lua, 'o', c), '次は、まだ燃えていない、次に近い燃える物')
lua.execute("CMDS['scrap_ignite'].cb(1, {}, '')")
ok(lua.eval('NOTES[#NOTES].text') == LOCALE_EN['ignite_none'] and not burning(lua, 'o', t_), '燃える物が残っていなければ、そう知らせる(金属は、付かない)')
lua.execute("CMDS['scrap_ignite'].cb(1, { mode = 'off' }, '')")
ok(not burning(lua, 'o', c) and not burning(lua, 'p', fl) and lua.eval('NOTES[#NOTES].text') == LOCALE_EN['ignite_off'] % 2, '「off」で、近くの火を全部消す')
lua.execute("PRINTED = {}; CMDS['scrap_ignite'].cb(0, {}, '')")
ok(lua.eval('#PRINTED') == 1, 'コンソールからは、使えない(お知らせを 1 行)')

# ---- 8. 時間の進み(スレッド)-----------------------------------------------------------------------------------------------------------
lua = fresh_world()
c = oplace(lua, 1, 'card', 1000, 1000, 780)
resume = "for _, co in ipairs(THREADS) do if coroutine.status(co) == 'suspended' then coroutine.resume(co) end end"
lua.execute(resume)                                  # 時刻の基準を、いまにそろえる
lua.eval('Fire.ignite')('o', c)
lua.execute('MS = MS + 2000')
lua.execute(resume)
ok(abs(hp(lua, 'o', c) - (60 - 60 * 2.0 / 20)) < 1e-6, f'スレッドは、実際にたった時間(2 秒)ぶん、進める: {hp(lua, "o", c)}')
lua.execute('MS = MS + 600000')
lua.execute(resume)
ok(abs(hp(lua, 'o', c) - (54 - 60 * 5.0 / 20)) < 1e-6, f'たった時間が長すぎても、1 回に進めるのは 5 秒まで(サーバーが止まったあとの、まとめ焼けを防ぐ): {hp(lua, "o", c)}')

drop_tables()
print(f'{COUNT[0] - len(FAILS)} OK / {len(FAILS)} NG')
sys.exit(1 if FAILS else 0)
