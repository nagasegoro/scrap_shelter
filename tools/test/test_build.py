"""scrap_shelter の「建てる」(server/build.lua・server/db.lua の家と部品)を、FiveM / ox_lib / Bridge の偽物(モック)と、本物の MariaDB で試験する。
表は、試験用の名前の頭(sst_)で作り、終わったら消す。FiveM のサーバー(ゲーム)は使わない。

使い方(lupa と pymysql が入った Python で):
    python -X utf8 tools/test/test_build.py <リソースのフォルダ> <DB 接続情報のファイル(qbox_db_credentials.txt)>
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
function T.door(src, id, want) return CALLBACKS['scrap_shelter:build:door'](src, id, want) end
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
Config.Build.GridWalls = true
-- 材質違いの床(同じ形の別の種類)の、仕組みの試験用。実際の段ボールの床は、自由に置く物(test_objects.py)
Config.Build.Pieces.floor_card = { shape = 'floor', item = 'shelter_floor_card', label = 'piece_floor_card', parts = { { model = 'prop_rub_cardpile_06', x = 0.055, y = -0.23, z = 0.0 }, { model = 'prop_rub_cardpile_06', x = 0.055, y = 0.29, z = 0.025 } } }          -- この試験は、格子の壁(前の方式)を試す。自由に置く壁材は、test_objects.py
ITEMS[1] = { shelter_floor = 40, shelter_wall = 40, shelter_ceiling = 20, shelter_door = 5, shelter_floor_card = 10, shelter_wall_card = 10, shelter_pillar = 20, shelter_ladder = 5 }
ITEMS[2] = { shelter_floor = 10, shelter_wall = 10, shelter_ceiling = 10, shelter_door = 10, shelter_floor_card = 10, shelter_wall_card = 10, shelter_pillar = 10, shelter_ladder = 10 }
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


def door(lua, src, pid, want=None):
    lua.execute('MS = MS + 300')
    return lua.eval('T.door')(src, pid, want)


def reason(res):
    return None if res['ok'] is True else res['reason']


def items(lua, src, name):
    return lua.eval(f"ITEMS[{src}].{name}")


drop_tables()

# ---- 1. 起動 ------------------------------------------------------------------------------------------------------
lua = fresh()
ok(lua.eval("T.printed('Database ready: schema version 6')"), '起動で、表の版が 6(自由に置く物・寝袋の表)になる')
ok(lua.eval("T.list(1)")['mine'] is None and len(lua.eval("T.list(1)")['pieces']) == 0, '最初は、部品が無い')
ok(lua.eval('USE') is not None, '部品のアイテムを「使う」を受け取る')

lua2 = fresh(init_fails=True)
ok(reason(place(lua2, 1, 'floor', 0, 0)) == 'unavailable', 'データベースの準備に失敗したら、建てるのは止める')

# ---- 2. 最初の床 ---------------------------------------------------------------------------------------------------
res = place(lua, 1, 'floor', 0, 0)
ok(res['ok'] is True and res['piece']['kind'] == 'floor' and res['piece']['z0'] == 0.0 and res['left'] == 39, f'最初の床: 置ける・床のアイテムが 1 つ減る: {res["ok"]} {res["left"]}')
ok(count('bases') == 1 and count('pieces') == 1, '家と部品が、データベースに保存される')
ev = lua.eval("T.lastEvent('scrap_shelter:client:build:add')")
ok(ev is not None and ev['target'] == -1 and ev['args'][1]['id'] == res['piece']['id'], '全員に知らせる(-1)')
ok('owner' not in dict(ev['args'][1].items()) and set(dict(ev['args'][1].items())) == {'id', 'base', 'kind', 'gx', 'gy', 'dir', 'lvl', 'state', 'z0'}, '持ち主の識別子は、クライアントに送らない')
cur = conn.cursor()
cur.execute(f'SELECT owner, z0 FROM `{PREFIX}bases`')
row = cur.fetchone()
ok(row['owner'] == 'CHAR1' and row['z0'] == 0.0, f'家の持ち主と、地面の高さ z0 が保存される: {row}')
lst = lua.eval("T.list(1)")
ok(lst['mine'] == res['piece']['base'] and len(lst['pieces']) == 1, '一覧: 自分の家の番号(mine)がわかる')
ok(lua.eval("T.list(2)")['mine'] is None and len(lua.eval("T.list(2)")['pieces']) == 1, '一覧: ほかの人の家は、自分の家ではない(mine は無し)が、部品は見える')

# ---- 3. 検証 -------------------------------------------------------------------------------------------------------
lua = fresh()
ok(reason(place(lua, 1, 'wall', 0, 0, 0)) == 'firstfloor', '最初に壁は置けない')
ok(reason(place(lua, 1, 'nothing', 0, 0)) == 'invalid', '知らない種類は断る')
ok(reason(place(lua, 1, 5, 0, 0)) == 'invalid', '種類が文字列でなければ断る')
ok(reason(place(lua, 1, 'floor', 0.5, 0)) == 'invalid' and reason(place(lua, 1, 'floor', 0, 'a')) == 'invalid', '格子の番号が整数でなければ断る')
ok(reason(place(lua, 1, 'floor', 10 ** 7, 0)) == 'invalid', '格子の番号が大きすぎれば断る')
ok(reason(place(lua, 1, 'floor', 0, 0, 0, 'x')) == 'invalid', '最初の床: 高さが数字でなければ断る')
ok(reason(place(lua, 1, 'floor', 0, 0, 0, float('nan'))) == 'invalid' and reason(place(lua, 1, 'floor', 0, 0, 0, float('inf'))) == 'invalid', '最初の床: 高さが NaN・無限大なら断る')
ok(reason(place(lua, 1, 'floor', 0, 0, 0, 10.0)) == 'zfar', '最初の床: 足元と違う高さの地面は断る(10 m)')
ok(reason(place(lua, 1, 'floor', 0, 0, 0, 2.5)) is None, '最初の床: 足元との差が許す範囲(2.5 m)なら通る')
lua = fresh()
ok(reason(place(lua, 1, 'floor', 20, 20)) == 'far', '遠い所(28 m)は断る')
lua.execute('PEDS[1] = 0')
ok(reason(place(lua, 1, 'floor', 0, 0)) == 'far', '体が無ければ断る')
lua.execute('PEDS[1] = nil; CHARS[1] = nil')
ok(reason(place(lua, 1, 'floor', 0, 0)) == 'nochar', 'キャラクターを選んでいなければ断る')
lua.execute("CHARS[1] = 'CHAR1'; Config.Build.Enabled = false")
ok(reason(place(lua, 1, 'floor', 0, 0)) == 'disabled', '無効なら断る')
lua.execute("Config.Build.Enabled = true; Config.Build.Forbidden = { { x = 1.0, y = 1.0, radius = 5.0 } }")
ok(reason(place(lua, 1, 'floor', 0, 0)) == 'forbidden', '建てられない円の中は断る')
lua.execute("Config.Build.Forbidden = {}; ITEMS[1].shelter_floor = 0")
ok(reason(place(lua, 1, 'floor', 0, 0)) == 'noitem' and count('pieces') == 0 and count('bases') == 0, '部品を持っていなければ断る(何も保存しない)')
lua.execute("ITEMS[1].shelter_floor = 5")

# 連打
res = place(lua, 1, 'floor', 0, 0)
ok(res['ok'] is True, '(準備)最初の床')
ok(reason(place(lua, 1, 'floor', 1, 0, wait=False)) == 'busy', '操作が速すぎれば断る(連打の制限)')
ok(reason(place(lua, 1, 'floor', 1, 0)) is None, '少し待てば通る')

# ---- 4. つなげて建てる ----------------------------------------------------------------------------------------------
lua = fresh()
place(lua, 1, 'floor', 0, 0)
ok(reason(place(lua, 1, 'floor', 0, 0)) == 'occupied', '同じマスの床は断る')
ok(reason(place(lua, 1, 'floor', 2, 2)) == 'noconnect', '斜めには、つなげられない')
ok(reason(place(lua, 1, 'floor', 1, 0)) is None and reason(place(lua, 1, 'floor', 0, 1)) is None, '隣のマスに、床をつなげられる')
ok(reason(place(lua, 1, 'wall', 0, 0, 0)) is None, '壁: 床のふちに置ける')
ok(reason(place(lua, 1, 'door', 0, 0, 0)) == 'occupied', '同じふちに、ドアは重ねられない')
ok(reason(place(lua, 1, 'door', 0, 0, 1)) is None, 'ドア: 別のふちには置ける')
ok(reason(place(lua, 1, 'wall', 0, 0, 2)) == 'invalid', '壁の向きは、0 か 1 だけ')
ok(reason(place(lua, 1, 'wall', 3, 3, 0)) == 'noconnect', '床に接しないふちには置けない')
ok(reason(place(lua, 1, 'ceiling', 0, 0)) == 'nopillar', '天井: 柱が無ければ置けない')
ok(reason(place(lua, 1, 'pillar', 0, 0)) is None, '柱: 床のマスの角に立てられる')
ok(reason(place(lua, 1, 'ceiling', 0, 0)) == 'nopillar', '天井: 柱が 1 本では置けない')
ok(reason(place(lua, 1, 'pillar', 1, 1)) is None, '柱: 2 本目')
ok(reason(place(lua, 1, 'pillar', 5, 5)) == 'nofloor', '柱: 床に接しない所には立てられない')
ok(reason(place(lua, 1, 'ceiling', 0, 0)) is None, '天井: 床の上で、角に柱が 2 本あれば置ける')
ok(reason(place(lua, 1, 'ceiling', 1, 0)) == 'nopillar', '天井: 別のマスは、そのマスの角の柱が要る(隣のマスの柱は、1 本だけ)')
ok(reason(place(lua, 1, 'ceiling', 3, 3)) == 'nofloor', '天井: 床の無いマスは断る')
ok(count('pieces') == 8, f'保存された部品: 床 3 + 壁 1 + ドア 1 + 柱 2 + 天井 1 = 8: {count("pieces")}')
# 2 番目以降は、家の z0 を使う(クライアントが言う高さは無視)
res = place(lua, 1, 'floor', 1, 1, 0, 99.0)
ok(res['ok'] is True and res['piece']['z0'] == 0.0, '2 つ目以降は、家の地面の高さを使い、クライアントが言う高さは無視する')

# ---- 5. 上限 ------------------------------------------------------------------------------------------------------
lua = fresh(config_after_load='Config.Build.MaxPieces = 4')
place(lua, 1, 'floor', 0, 0)
place(lua, 1, 'floor', 1, 0)
place(lua, 1, 'wall', 0, 0, 0)
place(lua, 1, 'wall', 0, 0, 1)
ok(count('pieces') == 4, '(準備)上限まで置く')
ok(reason(place(lua, 1, 'floor', 0, 1)) == 'limit', '上限に達したら断る')
ok(items(lua, 1, 'shelter_floor') == 38, '断ったときは、部品が減らない')

# ---- 6. ほかの人 ---------------------------------------------------------------------------------------------------
lua = fresh()
a = place(lua, 1, 'floor', 0, 0)
ok(a['ok'] is True, '(準備)A の最初の床')
lua.execute("POS[2] = { x = 3.0, y = 1.0, z = 1.0 }")      # B も、A の家のそば
ok(reason(place(lua, 2, 'floor', 0, 0)) == 'occupied', 'ほかの人の床と同じ場所には置けない')
ok(reason(place(lua, 2, 'wall', 1, 0, 0)) == 'firstfloor', 'B は自分の家が無いので、最初は床から(A の床のふちでも、壁は置けない)')
b = place(lua, 2, 'floor', 1, 0, 0, 0.0)
ok(b['ok'] is True and b['piece']['base'] != a['piece']['base'], 'B は、A の床の隣でも、自分の家を始められる(別の家)')
ok(count('bases') == 2, '家が 2 軒')
ok(reason(place(lua, 2, 'wall', 0, 0, 1)) == 'noconnect', 'B は、A の床のふちには壁を置けない(自分の床にだけつながる)')
ok(reason(remove(lua, 2, a['piece']['id'])) == 'notmine', 'ほかの人の部品は、外せない')
ok(reason(door(lua, 2, a['piece']['id'])) == 'notmine', 'ほかの人の部品は、ドアの操作もできない')
ok(count('pieces') == 2, '(確認)断ったものは、消えていない')

# ---- 7. 外す -------------------------------------------------------------------------------------------------------
lua = fresh()
f0 = place(lua, 1, 'floor', 0, 0)['piece']
f1 = place(lua, 1, 'floor', 1, 0)['piece']
w = place(lua, 1, 'wall', 0, 0, 0)['piece']
p1 = place(lua, 1, 'pillar', 1, 0)['piece']
p2 = place(lua, 1, 'pillar', 1, 1)['piece']
c = place(lua, 1, 'ceiling', 1, 0)['piece']
lua.execute('EVENTS = {}')
ok(c['kind'] == 'ceiling' and p1['kind'] == 'pillar', '(準備)柱 2 本(床 (0,0) と (1,0) の境の角)の上に、天井')
ok(reason(remove(lua, 1, f1['id'])) == 'supports', '天井が載っている床は、外せない(先に天井から)')
ok(reason(remove(lua, 1, p1['id'])) == 'supports', '天井を支えている柱は、外せない(柱が 1 本になる)')
ok(count('pieces') == 6, '(確認)断ったものは、消えていない')
before = items(lua, 1, 'shelter_ceiling')
ok(remove(lua, 1, c['id'])['ok'] is True, '天井を外せる')
ok(items(lua, 1, 'shelter_ceiling') == before, '外した部品は、持ち物に戻らない(壊れる)')
ok(count('pieces') == 5 and lua.eval("T.lastEvent('scrap_shelter:client:build:remove')")['args'][1] == c['id'], 'データベースから消え、全員に知らせる')
ok(reason(remove(lua, 1, f1['id'])) is None, '天井が無ければ、床を外せる(柱は、もう 1 つの床にも支えられている)')
ok(reason(remove(lua, 1, f0['id'])) == 'supports', '壁と柱が接している唯一の床は、外せない')
lua.execute('CANCARRY[1] = true')
ok(remove(lua, 1, w['id'])['ok'] is True and count('pieces') == 3, '持ち物がいっぱいでも外せる(アイテムは戻らないので)')
lua.execute('CANCARRY[1] = nil')
w2 = place(lua, 1, 'wall', 0, 0, 0)
ok(w2['ok'] is True, '外した場所に、また置ける(場所が空く)')
ok(remove(lua, 1, w2['piece']['id'])['ok'] is True, '(後片付け)壁')
ok(reason(remove(lua, 1, f0['id'])) == 'supports', '柱が立っている床は、外せない(先に柱から)')
ok(remove(lua, 1, p1['id'])['ok'] is True and remove(lua, 1, p2['id'])['ok'] is True, '天井が無ければ、柱を外せる')
ok(remove(lua, 1, f0['id'])['ok'] is True, '最後の部品を外せる')
ok(count('pieces') == 0 and count('bases') == 0, '最後の部品を外すと、家も消える')
res = place(lua, 1, 'floor', 3, 3, 0, 2.0)
ok(res['ok'] is True and res['piece']['z0'] == 2.0 and count('bases') == 1, '家が無くなれば、地面の高さは、また最初の床で決まる')
ok(reason(remove(lua, 1, 999999)) == 'invalid' and reason(remove(lua, 1, 'x')) == 'invalid' and reason(remove(lua, 1, 1.5)) == 'invalid', '存在しない・不正な番号は断る')
lua.execute("POS[1] = { x = 500.0, y = 500.0, z = 1.0 }")
ok(reason(remove(lua, 1, res['piece']['id'])) == 'far', '遠くからは外せない')

# ---- 8. ドア -------------------------------------------------------------------------------------------------------
lua = fresh()
place(lua, 1, 'floor', 0, 0)
d = place(lua, 1, 'door', 0, 0, 0)['piece']
w = place(lua, 1, 'wall', 0, 0, 1)['piece']
ok(d['state'] == 0, 'ドアは、閉じた状態で始まる')
lua.execute('EVENTS = {}')
r = door(lua, 1, d['id'])
ok(r['ok'] is True and r['state'] == 1, 'ドアを開ける')
cur.execute(f'SELECT state FROM `{PREFIX}pieces` WHERE id = %s', (d['id'],))
ok(cur.fetchone()['state'] == 1, '開いた状態が保存される')
ev = lua.eval("T.lastEvent('scrap_shelter:client:build:door')")
ok(ev['target'] == -1 and ev['args'][1] == d['id'] and ev['args'][2] == 1, '全員に知らせる')
ok(door(lua, 1, d['id'])['state'] == 0, 'もう一度で閉じる')
ok(reason(door(lua, 1, w['id'])) == 'invalid', 'ドアでない部品は、開け閉めできない')
ok(reason(door(lua, 1, d['id'] + 1000)) == 'invalid', '存在しない番号は断る')
lua.execute("POS[1] = { x = 500.0, y = 500.0, z = 1.0 }")
ok(reason(door(lua, 1, d['id'])) == 'far', '遠くからは、開け閉めできない')
lua.execute("POS[1] = { x = 1.0, y = 1.0, z = 1.0 }")

# 状態を指定した開け閉め(近づくと開く・離れると閉まる、の自動。同じ状態なら、何もしない = 重なっても、逆にならない)
ok(door(lua, 1, d['id'], 0)['state'] == 0, '閉じているドアに「閉じて」と頼んでも、閉じたまま(ok)')
lua.execute('EVENTS = {}')
r = door(lua, 1, d['id'], 1)
ok(r['ok'] is True and r['state'] == 1 and lua.eval("T.events('scrap_shelter:client:build:door')") == 1, '「開けて」: 開く(全員に知らせる)')
lua.execute('EVENTS = {}')
r = door(lua, 1, d['id'], 1)
ok(r['ok'] is True and r['state'] == 1 and lua.eval("T.events('scrap_shelter:client:build:door')") == 0, 'もう開いているドアに「開けて」: 開いたまま・知らせも書き込みもしない')
cur.execute(f'SELECT state FROM `{PREFIX}pieces` WHERE id = %s', (d['id'],))
ok(cur.fetchone()['state'] == 1, '保存されている状態も、開いたまま')
lua.execute("T.door(1, %d, 1); T.door(1, %d, 1)" % (d['id'], d['id']))      # 連続で頼んでも(間隔の制限に当たらない)、開いたまま
ok(door(lua, 1, d['id'], 1)['state'] == 1, '連続で「開けて」と頼んでも、閉じたり、制限で断られたりしない')
ok(door(lua, 1, d['id'], 0)['state'] == 0, '「閉じて」: 閉じる')
r = door(lua, 1, d['id'], 2)
ok(r['ok'] is True and r['state'] == 2, '「反対側へ開けて」(2): 開く(押して開けるドアが、人と反対へ開くための状態)')
cur.execute(f'SELECT state FROM `{PREFIX}pieces` WHERE id = %s', (d['id'],))
ok(cur.fetchone()['state'] == 2 and door(lua, 1, d['id'], 2)['state'] == 2, '2 も保存される(同じ状態なら、何もしない)')
ok(door(lua, 1, d['id'])['state'] == 0, '切り替え(状態を指定しない)は、開いていれば(1 でも 2 でも)閉じる')
ok(door(lua, 1, d['id'])['state'] == 1, '閉じていれば、1 に開く')
ok(door(lua, 1, d['id'], 0)['state'] == 0, '「閉じて」: 閉じる')
ok(reason(door(lua, 1, d['id'], 3)) == 'invalid' and reason(door(lua, 1, d['id'], 'x')) == 'invalid' and reason(door(lua, 1, d['id'], -1)) == 'invalid' and reason(door(lua, 1, d['id'], 1.5)) == 'invalid', '0・1・2 以外は、断る')
ok(reason(door(lua, 2, d['id'], 1)) in ('notmine', 'nochar'), 'ほかの人は、状態を指定しても、開け閉めできない')

# ---- 9. 再起動しても残る ---------------------------------------------------------------------------------------------
ok(door(lua, 1, d['id'])['state'] == 1, '(開けた状態にしておく)')
place(lua, 1, 'floor', 1, 0)
lua = fresh(keep_db=True)       # = サーバーの再起動(データベースは残っている)
lst = lua.eval("T.list(1)")
ok(len(lst['pieces']) == 4 and lst['mine'] is not None, f'再起動後も、部品と持ち主が残る: {len(lst["pieces"])}')
dd = [p for p in (lst['pieces'][i] for i in range(1, len(lst['pieces']) + 1)) if p['kind'] == 'door'][0]
ok(dd['state'] == 0 and dd['z0'] == 0.0, '開けっ放しのまま再起動しても、ドアは閉まった状態から始まる(家の高さは残る)')
cur.execute(f'SELECT state FROM `{PREFIX}pieces` WHERE id = %s', (dd['id'],))
ok(cur.fetchone()['state'] == 0, '閉まった状態は、データベースにも書き戻される')
ok(reason(place(lua, 1, 'floor', 1, 0)) == 'occupied', '再起動後も、場所は塞がっている')
ok(reason(place(lua, 1, 'floor', 2, 0)) is None, '再起動後も、つなげて建てられる(床の一覧が戻っている)')
ok(remove(lua, 1, dd['id'])['ok'] is True, '再起動後も、外せる(持ち主が戻っている)')

# 開いたドアは、ひとりでに閉まる(サーバーが閉める。DoorCloseDelay = 3 秒)
luaC = fresh()
place(luaC, 1, 'floor', 0, 0)
dC = place(luaC, 1, 'door', 0, 0, 0)['piece']
luaC.execute('TIMEOUTS = {}; EVENTS = {}')
ok(door(luaC, 1, dC['id'], 1)['state'] == 1, '(準備)ドアを開ける')
ok(int(luaC.eval('#TIMEOUTS')) == 1 and luaC.eval('TIMEOUTS[1].ms') == 3000, f'開けると、3 秒後に閉める予約が入る(ドアのそばにいても、閉まる): {luaC.eval("#TIMEOUTS")}')
luaC.execute('EVENTS = {}')
ok(luaC.eval('T.fireTimeouts()') == 1, '(3 秒たつ)')
ev = luaC.eval("T.lastEvent('scrap_shelter:client:build:door')")
ok(ev is not None and ev['target'] == -1 and ev['args'][1] == dC['id'] and ev['args'][2] == 0, '3 秒たつと、サーバーが、ドアを閉めて、全員に知らせる')
cur.execute(f'SELECT state FROM `{PREFIX}pieces` WHERE id = %s', (dC['id'],))
ok(cur.fetchone()['state'] == 0, '閉まった状態が保存される')
luaC.execute('TIMEOUTS = {}')
ok(door(luaC, 1, dC['id'], 2)['state'] == 2 and int(luaC.eval('#TIMEOUTS')) == 1, '反対へ開けたドア(2)も、同じように閉まる予約が入る')
ok(door(luaC, 1, dC['id'], 2)['state'] == 2 and int(luaC.eval('#TIMEOUTS')) == 1, 'もう開いているドアに頼み直しても、予約は増えない(重ならない)')
ok(door(luaC, 1, dC['id'], 0)['state'] == 0, '自分で閉めた(0)')
luaC.execute('EVENTS = {}')
luaC.execute('T.fireTimeouts()')
ok(luaC.eval("T.lastEvent('scrap_shelter:client:build:door')") is None, '古い予約は、閉めたあとは、何もしない(もう一度閉めて、知らせたりしない)')
ok(door(luaC, 1, dC['id'], 1)['state'] == 1, '(開ける)')
luaC.execute('TIMEOUTS_OLD = TIMEOUTS; TIMEOUTS = {}')
ok(door(luaC, 1, dC['id'], 0)['state'] == 0 and door(luaC, 1, dC['id'], 1)['state'] == 1, '(閉めて、すぐ開け直す)')
luaC.execute('EVENTS = {}; TIMEOUTS = TIMEOUTS_OLD; T.fireTimeouts()')
ok(luaC.eval("T.lastEvent('scrap_shelter:client:build:door')") is None, '開け直したあとに、前の予約の時刻が来ても、閉めない(新しい予約の分で閉まる)')
remove(luaC, 1, dC['id'])
luaC.execute('EVENTS = {}')
luaC.execute('T.fireTimeouts()')
ok(luaC.eval("T.lastEvent('scrap_shelter:client:build:door')") is None, '解体したドアは、閉めようとしない(エラーにもならない)')
luaD = fresh(config_after_load='Config.Build.DoorCloseDelay = 0')
place(luaD, 1, 'floor', 0, 0)
dD = place(luaD, 1, 'door', 0, 0, 0)['piece']
luaD.execute('TIMEOUTS = {}')
door(luaD, 1, dD['id'], 1)
ok(int(luaD.eval('#TIMEOUTS')) == 0, 'DoorCloseDelay = 0 なら、自動では閉まらない(設定)')

# 梯子はやめた(v0.10.3): 前の版で置いた梯子が、データベースに残っていても、読み込みは止まらない・一覧にも出ない
lua = fresh()
place(lua, 1, 'floor', 0, 0)
cur.execute(f"SELECT base_id FROM `{PREFIX}pieces` ORDER BY id LIMIT 1")
bid_ = cur.fetchone()['base_id']
cur.execute(f"INSERT INTO `{PREFIX}pieces` (base_id, kind, gx, gy, dir, lvl, slot) VALUES (%s, 'ladder', 0, 0, 0, 0, 'L:0:1:0:0')", (bid_,))
lua = fresh(keep_db=True)
lst = lua.eval('T.list(1)')
ok(sorted(lst['pieces'][i]['kind'] for i in range(1, len(lst['pieces']) + 1)) == ['floor'] and lua.eval("T.printed('Database ready')"), '前の版の梯子が残っていても、読み込みは進み、一覧には出ない')
ok('ladder' not in list(lua.eval('Config.Build.Pieces').keys()), '梯子は、部品の種類に無い')

# ---- 10. 割り込み・失敗の巻き戻し --------------------------------------------------------------------------------------------
lua = fresh()
lua.execute("""
POS[2] = { x = 3.0, y = 1.0, z = 1.0 }
local orig = Store.pieceInsert
RACE_RESULTS = {}
Store.pieceInsert = function(...)
    if RACE then
        MS = MS + 1000
        RACE_RESULTS.other = T.place(2, 'floor', 0, 0, 0, 0.0)       -- 同じ場所を、別の人が
        RACE_RESULTS.same = T.place(1, 'floor', 1, 0, 0, 0.0)        -- 同じ人が、別の場所を(まだ最初の床の最中)
    end
    return orig(...)
end
RACE = true
""")
res = place(lua, 1, 'floor', 0, 0)
lua.execute('RACE = false')
ok(res['ok'] is True, '(準備)割り込みのある最初の床')
ok(lua.eval('RACE_RESULTS.other.reason') == 'occupied', '置いている最中の場所は、ほかの人も置けない(場所を先に押さえる)')
ok(lua.eval('RACE_RESULTS.same.reason') == 'busy', '同じ人の操作も、最中は待たせる')
ok(count('pieces') == 1, '割り込みは、保存されていない')

# 保存に失敗したら、巻き戻す(同じ場所の行が、すでにデータベースにある = UNIQUE で失敗)
lua = fresh()
cur.execute(f"INSERT INTO `{PREFIX}bases` (owner, z0) VALUES ('GHOST', 0)")
ghost = cur.lastrowid
cur.execute(f"INSERT INTO `{PREFIX}pieces` (base_id, kind, gx, gy, dir, slot) VALUES (%s, 'floor', 0, 0, 0, 'F:0:0')", (ghost,))
res = place(lua, 1, 'floor', 0, 0)
ok(reason(res) == 'unavailable', f'保存に失敗したら断る: {reason(res)}')
ok(count('bases', "owner = 'CHAR1'") == 0, '新しく作りかけた家は、消える')
ok(items(lua, 1, 'shelter_floor') == 40, '部品は減らない')
ok(lua.eval("Build.state.slots['F:0:0']") is None, '押さえた場所が、戻る')
cur.execute(f"DELETE FROM `{PREFIX}pieces`")
cur.execute(f"DELETE FROM `{PREFIX}bases`")
ok(place(lua, 1, 'floor', 0, 0)['ok'] is True, '失敗のあとでも、置ける')

# アイテムを消せなかったら、巻き戻す
lua = fresh()
lua.execute('NOREMOVE[1] = true')
res = place(lua, 1, 'floor', 0, 0)
ok(reason(res) == 'noitem' and count('pieces') == 0 and count('bases') == 0, 'アイテムを減らせなかったら、置かない(保存も戻す)')
lua.execute('NOREMOVE[1] = nil')
ok(place(lua, 1, 'floor', 0, 0)['ok'] is True, '直れば、置ける')

# ---- 11. 部品のアイテムを使う ------------------------------------------------------------------------------------------
lua = fresh()
lua.execute('EVENTS = {}')
lua.execute("USE(1, 'shelter_wall', 3)")
ev = lua.eval("T.lastEvent('scrap_shelter:client:build:start')")
ok(ev is not None and ev['target'] == 1 and ev['args'][1] == 'wall', 'shelter_wall を使うと、そのクライアントが建築モードに入る')
lua.execute('EVENTS = {}')
lua.execute("USE(1, 'cardboard', 3)")
ok(lua.eval("T.events('scrap_shelter:client:build:start')") == 0, '部品でないアイテムは、無視する')
lua.execute("CHARS[1] = nil; USE(1, 'shelter_floor', 1)")
ok(lua.eval("T.events('scrap_shelter:client:build:start')") == 0, 'キャラクターを選んでいなければ、無視する')

# ---- 12. 管理者: 家を片付ける -------------------------------------------------------------------------------------------------
lua = fresh()
place(lua, 1, 'floor', 0, 0)
place(lua, 1, 'floor', 1, 0)
place(lua, 1, 'wall', 0, 0, 0)
cmd = lua.eval("CMDS['scrap_clearbase']")
ok(cmd is not None and cmd['props']['restricted'] == 'group.admin', '/scrap_clearbase は、標準の group.admin')
lua.execute('EVENTS = {}; PRINTED = {}')
lua.execute("CMDS['scrap_clearbase'].cb(0, { target = 1 }, '')")
ok(count('pieces') == 0 and count('bases') == 0, '指定した人の家が、全部消える')
ok(lua.eval("T.events('scrap_shelter:client:build:remove')") == 3, '部品ごとに、全員に知らせる')
ok(lua.eval("T.printed('Cleared player 1')") and lua.eval("T.printed('3 pieces')"), 'コンソールに結果を出す')
ok(place(lua, 1, 'floor', 0, 0)['ok'] is True, '片付けたあとは、また最初から建てられる')
lua.execute("PRINTED = {}; CMDS['scrap_clearbase'].cb(0, {}, '')")
ok(lua.eval("T.printed('for use in game')"), 'コンソールから、対象なしでは使えない')
lua.execute("CMDS['scrap_clearbase'].cb(7, {}, '')")      # 7 番(キャラクター無し)が自分を指定
ok(lua.eval("NOTES[#NOTES].kind") == 'inform', 'キャラクターが無い人の指定は、何も消さず、知らせるだけ')

# ---- 13. 材質の違い(段ボールの床・段ボールの壁)---------------------------------------------------------------------------
lua = fresh()
r = place(lua, 1, 'floor_card', 0, 0)
ok(r['ok'] is True and r['piece']['kind'] == 'floor_card' and items(lua, 1, 'shelter_floor_card') == 9 and items(lua, 1, 'shelter_floor') == 40, '段ボールの床: 最初の床として置ける。減るのは、段ボールの床のアイテムだけ')
ok(reason(place(lua, 1, 'floor', 0, 0)) == 'occupied', 'パレットの床も、同じマスには置けない(形が同じ = 同じ場所の鍵)')
ok(reason(place(lua, 1, 'floor_card', 0, 0)) == 'occupied', '同じ材質でも、同じマスには置けない')
ok(place(lua, 1, 'floor', 1, 0)['ok'] is True, '段ボールの床の隣に、パレットの床をつなげられる(材質は混ぜてよい)')
ok(reason(place(lua, 1, 'floor_card', 3, 0)) == 'noconnect', '離れたマスには、材質に関係なく置けない')
wc = place(lua, 1, 'wall_card', 0, 0, 0)
ok(wc['ok'] is True and wc['piece']['kind'] == 'wall_card' and items(lua, 1, 'shelter_wall_card') == 9 and items(lua, 1, 'shelter_wall') == 40, '段ボールの壁: 床のふちに置ける。減るのは、段ボールの壁のアイテムだけ')
ok(reason(place(lua, 1, 'wall', 0, 0, 0)) == 'occupied' and reason(place(lua, 1, 'door', 0, 0, 0)) == 'occupied' and reason(place(lua, 1, 'wall_card', 0, 0, 0)) == 'occupied', '同じふちに、材質違いの壁・ドアは、置けない')
ok(place(lua, 1, 'wall', 0, 0, 1)['ok'] is True, '別のふちには、板の壁を置ける(壁の材質も混ぜてよい)')
lst = lua.eval('T.list(1)')
kinds = sorted(lst['pieces'][i]['kind'] for i in range(1, len(lst['pieces']) + 1))
ok(kinds == ['floor', 'floor_card', 'wall', 'wall_card'], f'一覧には、材質つきの種類が入る: {kinds}')
cur.execute(f'SELECT kind, slot FROM `{PREFIX}pieces` ORDER BY id')
rows = [(r['kind'], r['slot']) for r in cur.fetchall()]
ok(rows == [('floor_card', 'F:0:0'), ('floor', 'F:1:0'), ('wall_card', 'E:0:0:0'), ('wall', 'E:0:0:1')], f'データベースには、材質つきの種類と、形の鍵が入る: {rows}')

# アイテムは、材質ごと(板の壁のアイテムで、段ボールの壁は置けない)
lua.execute('ITEMS[1].shelter_wall_card = 0')
ok(reason(place(lua, 1, 'wall_card', 1, 0, 1)) == 'noitem' and items(lua, 1, 'shelter_wall') == 39, '段ボールの壁のアイテムが無ければ、板の壁のアイテムがあっても、置けない')
lua.execute('ITEMS[1].shelter_wall_card = 5')

# 外しても、アイテムは戻らない(壊れる)。支えの判定は、材質に関係ない
ok(reason(remove(lua, 1, lst['pieces'][1]['id'])) == 'supports', '段ボールの床は、壁が載っている間は、外せない(材質に関係なく、形で判定)')
before_card, before_wall = items(lua, 1, 'shelter_wall_card'), items(lua, 1, 'shelter_wall')
ok(remove(lua, 1, wc['piece']['id'])['ok'] is True and items(lua, 1, 'shelter_wall_card') == before_card and items(lua, 1, 'shelter_wall') == before_wall, '段ボールの壁を外しても、アイテムは増えない(壊れる)')

# 再起動しても、材質つきで残り、場所の鍵が正しく戻る
lua = fresh(keep_db=True)
lst = lua.eval('T.list(1)')
kinds = sorted(lst['pieces'][i]['kind'] for i in range(1, len(lst['pieces']) + 1))
ok(kinds == ['floor', 'floor_card', 'wall'], f'再起動後も、材質つきの種類が残る: {kinds}')
ok(reason(place(lua, 1, 'floor', 0, 0)) == 'occupied' and reason(place(lua, 1, 'wall_card', 0, 0, 1)) == 'occupied', '再起動後も、材質違いで、同じ場所は塞がっている(形の鍵が戻る)')

# ---- 14. 柱・階 ---------------------------------------------------------------------------------------------------
lua = fresh()
for cell in ((0, 0), (0, 1), (0, 2)):
    ok(place(lua, 1, 'floor', *cell)['ok'] is True, f'(準備)床 {cell}')
ok(place(lua, 1, 'pillar', 0, 2)['ok'] is True and place(lua, 1, 'pillar', 1, 2)['ok'] is True, '(準備)柱 2 本(マス (0, 2) の手前の角)')
landing = place(lua, 1, 'ceiling', 0, 2)
ok(landing['ok'] is True and landing['piece']['lvl'] == 0, '(準備)梯子が掛かる、上のマスの天井(= 2 階の床)')

# 上の階
up_p = place(lua, 1, 'pillar', 0, 2, 0, lvl=1)
ok(up_p['ok'] is True and up_p['piece']['lvl'] == 1, '上の階の柱: 下の階の天井(2 階の床)の上に立てられる')
ok(place(lua, 1, 'pillar', 1, 2, 0, lvl=1)['ok'] is True, '上の階の柱 2 本目')
ok(reason(place(lua, 1, 'pillar', 5, 5, 0, lvl=1)) == 'nofloor', '上の階の柱: 下の階の天井が無い所には立てられない')
up_w = place(lua, 1, 'wall', 0, 2, 0, lvl=1)
ok(up_w['ok'] is True and up_w['piece']['z0'] == 0.0 and up_w['piece']['lvl'] == 1, '上の階の壁(階 1)・家の地面の高さは、そのまま')
roof = place(lua, 1, 'ceiling', 0, 2, 0, lvl=1)
ok(roof['ok'] is True, '上の階の天井(屋根): 2 階の床の上で、2 階の柱が 2 本あれば置ける')
ok(reason(place(lua, 1, 'ceiling', 0, 2, 0, lvl=1)) == 'occupied', '同じ階の同じマスに、天井は 2 つ置けない')
ok(reason(place(lua, 1, 'ceiling', 0, 2, 0, lvl=2)) == 'nopillar', '3 階の天井: 3 階の柱が無ければ置けない')
ok(reason(place(lua, 1, 'pillar', 0, 2, 0, lvl=3)) == 'level' and reason(place(lua, 1, 'pillar', 0, 2, 0, lvl=-1)) == 'level', '階の範囲の外は断る(最大 3 階 = 0〜2)')
ok(reason(place(lua, 1, 'pillar', 0, 2, 0, lvl=1.5)) == 'invalid' and reason(place(lua, 1, 'pillar', 0, 2, 0, lvl='x')) == 'invalid', '階が整数でなければ断る')
ok(reason(place(lua, 1, 'floor', 1, 2, 0, lvl=1)) == 'level', '床は、1 階だけ')
ok(reason(remove(lua, 1, landing['piece']['id'])) == 'supports', '上の階の物が載っている天井は、外せない')
ok(reason(remove(lua, 1, up_p['piece']['id'])) == 'supports', '上の階の天井(屋根)を支えている柱は、外せない')
cur.execute(f"SELECT kind, lvl, slot FROM `{PREFIX}pieces` WHERE lvl > 0 ORDER BY id")
rows = [(r['kind'], r['lvl'], r['slot']) for r in cur.fetchall()]
ok(rows == [('pillar', 1, 'P:0:2:1'), ('pillar', 1, 'P:1:2:1'), ('wall', 1, 'E:0:2:0:1'), ('ceiling', 1, 'C:0:2:1')], f'上の階の部品は、階つきの鍵で保存される: {rows}')
ok(lua.eval("T.list(1)")['pieces'][1]['lvl'] == 0 and max(lua.eval("T.list(1)")['pieces'][i]['lvl'] for i in range(1, len(lua.eval("T.list(1)")['pieces']) + 1)) == 1, '一覧に、階(lvl)が入る')

# 再起動しても、階の場所が戻る
lua = fresh(keep_db=True)
lst = lua.eval('T.list(1)')
kinds = sorted((lst['pieces'][i]['kind'], lst['pieces'][i]['lvl']) for i in range(1, len(lst['pieces']) + 1))
ok(('pillar', 1) in kinds and ('ceiling', 1) in kinds, f'再起動後も、上の階の部品が残る: {kinds}')
ok(reason(place(lua, 1, 'pillar', 0, 2, 0, lvl=1)) == 'occupied', '再起動後も、上の階の柱の場所が塞がっている(押さえる鍵が戻る)')
ok(remove(lua, 1, roof['piece']['id'])['ok'] is True, '再起動後も、外せる(持ち主が戻っている)')


# 柱の規則を足す前に置いた天井(柱が無い)がある家: 外す・置くが止まらない
lua = fresh()
cur.execute(f"INSERT INTO `{PREFIX}bases` (owner, z0) VALUES ('CHAR1', 0)")
bid = cur.lastrowid
legacy = [('floor', 0, 0, 0, 'F:0:0'), ('floor', 1, 0, 0, 'F:1:0'), ('ceiling', 0, 0, 0, 'C:0:0'), ('wall', 0, 0, 0, 'E:0:0:0')]
for kind, gx, gy, dr, slot in legacy:
    cur.execute(f"INSERT INTO `{PREFIX}pieces` (base_id, kind, gx, gy, dir, slot) VALUES (%s, %s, %s, %s, %s, %s)", (bid, kind, gx, gy, dr, slot))
lua = fresh(keep_db=True)
lst = lua.eval('T.list(1)')
ids = {lst['pieces'][i]['kind']: lst['pieces'][i]['id'] for i in range(1, len(lst['pieces']) + 1)}
ok(len(lst['pieces']) == 4 and all(lst['pieces'][i]['lvl'] == 0 for i in range(1, 5)), '古い形(階の列が既定の 0)の部品も、読み込める')
ok(remove(lua, 1, ids['wall'])['ok'] is True, '柱の無い古い天井が残っていても、壁を外せる(古い天井を、孤立と数えない)')
ok(reason(place(lua, 1, 'wall', 0, 0, 0)) is None, '古い家に、新しい部品も、置ける')
ok(remove(lua, 1, ids['ceiling'])['ok'] is True, '柱の無い古い天井を、外せる')

drop_tables()
conn.close()
print(f'{COUNT[0] - len(FAILS)} OK / {len(FAILS)} NG')
sys.exit(1 if FAILS else 0)
