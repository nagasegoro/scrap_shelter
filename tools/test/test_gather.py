"""scrap_shelter の「集める」(server/db.lua・server/gather.lua・shared/key.lua)を、FiveM / ox_lib の偽物(モック)と、本物の MariaDB で試験する。
表は、試験用の名前の頭(sst_)で作り、終わったら消す。FiveM のサーバー(ゲーム)は使わない。

使い方(lupa と pymysql が入った Python で):
    python -X utf8 tools/test/test_gather.py <リソースのフォルダ> <DB 接続情報のファイル(qbox_db_credentials.txt)>
接続情報のファイルは、db_name= / db_user= / db_password= の行を読む(値は表示しない)。
"""
import json
import locale
import sys
from decimal import Decimal
from pathlib import Path

import pymysql
from lupa import LuaRuntime

# Python が日本語ロケールにすると、Lua の %c などに影響する。ゲームの中は C ロケール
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


def drop_tables():
    cur = conn.cursor()
    for t in ('gather', 'bags', 'objects', 'pieces', 'bases', 'meta'):
        cur.execute(f'DROP TABLE IF EXISTS `{PREFIX}{t}`')


def conv(v):
    if isinstance(v, Decimal):
        return int(v) if v == v.to_integral_value() else float(v)
    if isinstance(v, bytes):
        return v.decode('utf-8')
    return v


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
    g.LOCALE_EN = lua.table_from(LOCALE_EN)
    g.py_read = lambda rel: (ROOT / rel).read_text(encoding='utf-8')
    return lua


PRELUDE = r'''
T = {}
PRINTED, CALLBACKS, HANDLERS, NOTIFIED = {}, {}, {}, {}
NOW, MS = 1800000000, 100000
POS, CHARS, FULL, GIVEN, LABELS = {}, {}, {}, {}, { cardboard = 'Cardboard', scrap_wood = 'Scrap wood', scrapmetal = 'Scrap Metal', duct_tape = 'Duct tape' }
ROLL, COUNTFORCE = nil, nil

function print(...)
    local t = {}
    for i = 1, select('#', ...) do t[#t + 1] = tostring((select(i, ...))) end
    PRINTED[#PRINTED + 1] = table.concat(t, '\t')
end
function locale(k, ...) local s = LOCALE_EN[k] if not s then return k end if select('#', ...) > 0 then return s:format(...) end return s end

-- 本物の joaat(Jenkins one-at-a-time)。モデルの名前 → 番号(符号なし 32 ビット)
function joaat(s)
    local h = 0
    for c in s:lower():gmatch('.') do
        h = (h + c:byte()) & 0xFFFFFFFF
        h = (h + (h << 10)) & 0xFFFFFFFF
        h = h ~ (h >> 6)
    end
    h = (h + (h << 3)) & 0xFFFFFFFF
    h = h ~ (h >> 11)
    h = (h + (h << 15)) & 0xFFFFFFFF
    return h
end

os.time = function() return NOW end
function GetGameTimer() return MS end

-- スレッド: 最初の Wait で止める(本物のように、あとから動かせる)
THREADS = {}
function CreateThread(fn)
    local co = coroutine.create(fn)
    THREADS[#THREADS + 1] = co
    local ok, err = coroutine.resume(co)
    if not ok then error(err) end
end
function Wait(ms) if coroutine.isyieldable() then coroutine.yield(ms) end end

function AddEventHandler(n, cb) HANDLERS[n] = cb end

lib = { callback = { register = function(name, fn) CALLBACKS[name] = fn end } }

-- oxmysql の偽物(本物の MariaDB につなぐ)
MySQL = {
    query = setmetatable({ await = function(sql, params) return py_query(sql, params) end }, { __call = function(_, sql, params) return py_query(sql, params) end }),
    scalar = { await = function(sql, params) return py_scalar(sql, params) end },
}

-- ほかのファイルは Bridge だけを通す(Bridge 自体の試験は test_server.py)
Bridge = {
    playerKey = function(src) return CHARS[src] end,
    canCarry = function(src, item, count) return not FULL[src] end,
    giveItem = function(src, item, count) GIVEN[#GIVEN + 1] = { src = src, item = item, count = count } return true end,
    itemLabel = function(item) return LABELS[item] or item end,
}

-- 体と座標(GetPlayerPed(src) = src。体が無いときは 0)
PEDS = {}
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

function T.start(src, ...) return CALLBACKS['scrap_shelter:gather:start'](src, ...) end
function T.finish(src) return CALLBACKS['scrap_shelter:gather:finish'](src) end
function T.cancel(src) return CALLBACKS['scrap_shelter:gather:cancel'](src) end

-- 乱数: ROLL があれば、確率の判定(math.random(100))を、その値にする。COUNTFORCE があれば、個数をその値にする
local real_random = math.random
math.random = function(...)
    local a, b = ...
    if b == nil and a == 100 and ROLL then return ROLL end
    if b ~= nil and COUNTFORCE then return COUNTFORCE end
    return real_random(...)
end
'''

SETUP = """
Config = nil
T.load('config.lua')
Config.TablePrefix = 'sst_'
POS[1] = { x = 100.0, y = 200.0, z = 30.0 }
POS[2] = { x = 101.0, y = 200.0, z = 30.0 }
POS[3] = { x = 100.0, y = 200.0, z = 30.0 }
CHARS[1] = 'CHAR1'
CHARS[2] = 'CHAR2'
"""


def fresh(extra='', init_fails=False, config_after_shared='', keep_db=False):
    # 節ごとに、調べ終わりの記録を空にする(再起動の試験だけ keep_db=True で残す)
    if not keep_db and table_exists('gather'):
        conn.cursor().execute(f'DELETE FROM `{PREFIX}gather`')

    lua = make_runtime()
    lua.execute(PRELUDE)
    lua.execute(SETUP)
    lua.execute("T.load('shared/key.lua')")
    if config_after_shared:
        lua.execute(config_after_shared)
    lua.execute("T.load('server/db.lua')")
    if init_fails:
        lua.execute("Store.init = function() error('boom') end")
    if extra:
        lua.execute(extra)
    lua.execute("T.load('server/gather.lua')")
    lua.execute("T.load('server/boot.lua')")
    return lua


def row_count(table):
    cur = conn.cursor()
    cur.execute(f'SELECT COUNT(*) AS n FROM `{PREFIX}{table}`')
    return cur.fetchone()['n']


def table_exists(table):
    cur = conn.cursor()
    cur.execute('SELECT COUNT(*) AS n FROM information_schema.TABLES WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s', (PREFIX + table,))
    return cur.fetchone()['n'] > 0


def start_ok(lua, src, sid, name, x, y, z):
    h = lua.eval(f"joaat('{name}')")
    return lua.eval('T.start')(src, sid, h, x, y, z)


def advance(lua, ms=4600):
    lua.execute(f'MS = MS + {ms}')


# ---- 0. 準備 -----------------------------------------------------------------------------------------------------
drop_tables()

# ---- 1. 表の自動作成・版管理 -----------------------------------------------------------------------------------------
lua = fresh()
ok(table_exists('meta') and table_exists('gather') and table_exists('bases') and table_exists('pieces'), '起動で、表が自動で作られる(SQL を手で流さない)')
cur = conn.cursor()
cur.execute(f'SELECT v FROM `{PREFIX}meta` WHERE k = %s', ('schema_version',))
ver = cur.fetchone()
ok(ver is not None and int(ver['v']) == lua.eval('Store.schemaVersion'), f'表の版が記録される: {ver}')
ok(lua.eval("T.printed('Database ready: schema version 6')"), '「データベースの準備ができた」を知らせる')
before = row_count('meta')
ok(lua.eval('Store.init()') == lua.eval('Store.schemaVersion') and row_count('meta') == before, '何度呼んでも壊れない(版は進めない)')
cur.execute(f'SHOW COLUMNS FROM `{PREFIX}gather`')
cols = {r['Field']: r['Type'] for r in cur.fetchall()}
ok(set(cols) == {'k', 'until_at'} and 'bigint' in cols['until_at'].lower(), f'gather の列: {cols}')

# 不正な表の頭は、起動できない(SQL に混ぜ込めない)
lua2 = make_runtime()
lua2.execute(PRELUDE)
lua2.execute(SETUP)
lua2.execute("Config.TablePrefix = \"x'; DROP TABLE y; --\"")
try:
    lua2.execute("T.load('server/db.lua')")
    ok(False, '不正な表の頭を拒否する')
except Exception as e:
    ok('TablePrefix' in str(e), f'不正な表の頭を拒否する: {str(e)[:60]}')

# ---- 2. 始める: 検証 -------------------------------------------------------------------------------------------------
lua = fresh()
H = lua.eval("joaat('prop_pallet_01a')")
ok(0 < H < 2 ** 32, f'joaat は符号なし 32 ビット: {H}')
r = start_ok(lua, 1, 'wood', 'prop_pallet_01a', 105.0, 200.0, 30.0)
ok(r.ok is True and r.duration == 4500, f'正しい開始: ok と、進行バーの時間: {r.ok} {r.duration}')
lua.eval('T.cancel')(1)

def reason(res):
    return res.reason if res.ok is not True else None

# 種類・モデル
ok(reason(start_ok(lua, 1, 'nothing', 'prop_pallet_01a', 105.0, 200.0, 30.0)) == 'invalid', '知らない種類は断る')
ok(reason(start_ok(lua, 1, 'wood', 'prop_dumpster_01a', 105.0, 200.0, 30.0)) == 'invalid', '種類に入っていないモデルは断る')
ok(reason(lua.eval('T.start')(1, 'wood', 'not a number', 105.0, 200.0, 30.0)) == 'invalid', 'モデルが数字でなければ断る')
ok(reason(lua.eval('T.start')(1, 5, H, 105.0, 200.0, 30.0)) == 'invalid', '種類が文字列でなければ断る')
for bad in ("'x'", '0/0', '1/0', '-1/0', '1e9', 'nil'):
    res = lua.eval(f"T.start(1, 'wood', {H}, {bad}, 200.0, 30.0)")
    ok(reason(res) == 'invalid', f'座標が不正({bad})は断る')
# 符号つきのモデル番号(環境による違い)でも、同じ物として扱う
signed = H - 2 ** 32
res = lua.eval('T.start')(1, 'wood', signed, 105.0, 200.0, 30.0)
ok(res.ok is True, '符号つきのモデル番号でも通る(32 ビットにそろえる)')
lua.eval('T.cancel')(1)

# 距離
ok(reason(start_ok(lua, 1, 'wood', 'prop_pallet_01a', 120.0, 200.0, 30.0)) == 'far', '遠い物は断る(20 m)')
ok(lua.eval('T.start')(1, 'wood', H, 107.0, 200.0, 30.0).ok is True, '範囲の中(7 m)は通る')
lua.eval('T.cancel')(1)
ok(reason(start_ok(lua, 1, 'wood', 'prop_pallet_01a', 107.5, 200.0, 30.0)) == 'far', '範囲の外(7.5 m)は断る')
lua.execute('PEDS[1] = 0')
ok(reason(start_ok(lua, 1, 'wood', 'prop_pallet_01a', 105.0, 200.0, 30.0)) == 'far', '体が無い(0)なら断る')
lua.execute('PEDS[1] = nil')

# キャラクター
ok(reason(start_ok(lua, 3, 'wood', 'prop_pallet_01a', 105.0, 200.0, 30.0)) == 'nochar', 'キャラクターを選んでいない人は断る')

# 設定で無効
lua.execute('Config.Gather.Enabled = false')
ok(reason(start_ok(lua, 1, 'wood', 'prop_pallet_01a', 105.0, 200.0, 30.0)) == 'disabled', '無効なら断る')
lua.execute('Config.Gather.Enabled = true')

# 二重の開始
ok(start_ok(lua, 1, 'wood', 'prop_pallet_01a', 105.0, 200.0, 30.0).ok is True, '1 回目の開始')
ok(reason(start_ok(lua, 1, 'wood', 'prop_pallet_01a', 106.0, 200.0, 30.0)) == 'busy', '調べている最中の開始は断る(busy)')
advance(lua, 4600)
lua.eval('T.finish')(1)

# ---- 3. 終わる ---------------------------------------------------------------------------------------------------
lua = fresh()
lua.execute('GIVEN = {}')
# 始めていないのに「終わった」
ok(reason(lua.eval('T.finish')(1)) == 'invalid', '始めていない終わりは断る')

# 早すぎる終わり(進行バーを飛ばす不正)
start_ok(lua, 1, 'wood', 'prop_pallet_01a', 105.0, 200.0, 30.0)
advance(lua, 1000)
ok(reason(lua.eval('T.finish')(1)) == 'early', '時間が経つ前の「終わった」は断る(早すぎる)')
ok(reason(lua.eval('T.finish')(1)) == 'invalid', '断ったあとは、待ちが捨てられている')
ok(lua.eval('#GIVEN') == 0 and row_count('gather') == 0, '断ったときは、何も渡さず、調べ終わりにもしない')

# 放っておきすぎ
start_ok(lua, 1, 'wood', 'prop_pallet_01a', 105.0, 200.0, 30.0)
advance(lua, 4500 + 61000)
ok(reason(lua.eval('T.finish')(1)) == 'early', '長く放っておいた待ちは捨てる')

# 正しい終わり(確率 100 の行だけ・個数は最小)
lua.execute('ROLL = 100; COUNTFORCE = nil')
start_ok(lua, 1, 'wood', 'prop_pallet_01a', 105.0, 200.0, 30.0)
advance(lua, 4600)
res = lua.eval('T.finish')(1)
given = [(lua.eval(f'GIVEN[{i}].item'), lua.eval(f'GIVEN[{i}].count')) for i in range(1, int(lua.eval('#GIVEN')) + 1)]
ok(res.ok is True and len(given) == 1 and given[0][0] == 'scrap_wood' and 2 <= given[0][1] <= 3, f'素材が渡る: {given}')
ok(res['items'][1]['label'] == 'Scrap wood' and res['items'][1]['count'] == given[0][1], '画面に出す名前と個数を返す')
key = lua.eval(f"ScrapGatherKey({H}, 105.0, 200.0, 30.0)")
ok(row_count('gather') == 1, '調べ終わった物がデータベースに残る')
cur.execute(f'SELECT until_at FROM `{PREFIX}gather` WHERE k = %s', (key,))
row = cur.fetchone()
ok(row is not None and int(row['until_at']) == 1800000000 + 1800, f'また調べられる時刻 = 今 + Cooldown(1800 秒): {row}')

# 同じ物は、もう取れない(座標が少しずれても同じ物)
for dx in (0.0, 0.1, -0.1, 0.2):
    res = start_ok(lua, 1, 'wood', 'prop_pallet_01a', 105.0 + dx, 200.0, 30.0)
    ok(reason(res) == 'cooldown' and 1790 <= res.remaining <= 1800, f'同じ物(ずれ {dx})は、調べ終わり: {reason(res)} {res.remaining}')
# 0.5 m 以上離れた別の物は、取れる
ok(start_ok(lua, 1, 'wood', 'prop_pallet_01a', 106.0, 200.0, 30.0).ok is True, '別の場所の同じモデルは、取れる')
lua.eval('T.cancel')(1)
# 別のモデルは、取れる
ok(start_ok(lua, 1, 'wood', 'prop_pallet_02a', 105.0, 200.0, 30.0).ok is True, '同じ場所の別のモデルは、取れる')
lua.eval('T.cancel')(1)
# 時間が経てば、また取れる
lua.execute(f'NOW = NOW + 1801')
ok(start_ok(lua, 1, 'wood', 'prop_pallet_01a', 105.0, 200.0, 30.0).ok is True, 'Cooldown が過ぎれば、また取れる')
lua.eval('T.cancel')(1)

# ---- 4. 持ち物がいっぱい ---------------------------------------------------------------------------------------------
lua = fresh()
lua.execute('ROLL = 100; COUNTFORCE = nil; FULL[1] = true; GIVEN = {}')
start_ok(lua, 1, 'wood', 'prop_pallet_01a', 105.0, 200.0, 30.0)
advance(lua)
res = lua.eval('T.finish')(1)
ok(reason(res) == 'full' and lua.eval('#GIVEN') == 0 and row_count('gather') == 0, '持ち物がいっぱいなら、何も渡さず、調べ終わりにもしない')
lua.execute('FULL[1] = nil')
ok(start_ok(lua, 1, 'wood', 'prop_pallet_01a', 105.0, 200.0, 30.0).ok is True, 'あとで空けたら、同じ物をまた調べられる')
lua.eval('T.cancel')(1)

# ---- 5. 何も出なかったとき ---------------------------------------------------------------------------------------------
lua = fresh(config_after_shared="Config.Gather.Sources.empty = { label = 'gather_wood', models = { 'prop_bin_01a' }, loot = { { item = 'duct_tape', chance = 1, min = 1, max = 1 } } }")
lua.execute('ROLL = 100; COUNTFORCE = nil; GIVEN = {}')
start_ok(lua, 1, 'empty', 'prop_bin_01a', 105.0, 200.0, 30.0)
advance(lua)
res = lua.eval('T.finish')(1)
ok(res.ok is True and lua.eval('#GIVEN') == 0 and row_count('gather') == 1, '何も出なくても、調べ終わりにする(引き直し防止)')
ok(reason(start_ok(lua, 1, 'empty', 'prop_bin_01a', 105.0, 200.0, 30.0)) == 'cooldown', '何も出なかった物も、すぐには調べ直せない')

# ---- 6. 同じ物を 2 人が同時に -----------------------------------------------------------------------------------------
lua = fresh()
lua.execute('ROLL = 100; COUNTFORCE = nil; GIVEN = {}')
ok(start_ok(lua, 1, 'wood', 'prop_pallet_01a', 105.0, 200.0, 30.0).ok is True, 'A が始める')
ok(start_ok(lua, 2, 'wood', 'prop_pallet_01a', 105.0, 200.0, 30.0).ok is True, 'B も、同じ物を始められる(まだ取られていない)')
advance(lua)
ok(lua.eval('T.finish')(1).ok is True, 'A が先に終わる → 取れる')
res = lua.eval('T.finish')(2)
ok(reason(res) == 'cooldown' and lua.eval("#GIVEN") == 1, 'B は、先に取られていたので、何ももらえない')

# ---- 7. 取りすぎの防止(1 人あたりの回数)---------------------------------------------------------------------------------
lua = fresh()
for i in range(15):
    res = start_ok(lua, 1, 'wood', 'prop_pallet_01a', 100.0 + (i % 5), 200.0 + (i // 5) * 2, 30.0)
    ok(res.ok is True, f'{i + 1} 回目の開始')
    lua.eval('T.cancel')(1)
ok(reason(start_ok(lua, 1, 'wood', 'prop_pallet_01a', 99.0, 195.0, 30.0)) == 'limit', '16 回目は、断る(10 分に 15 回まで)')
ok(start_ok(lua, 2, 'wood', 'prop_pallet_01a', 99.0, 195.0, 30.0).ok is True, '別のキャラクターは、数えが別')
lua.eval('T.cancel')(2)
lua.execute('NOW = NOW + 601')
ok(start_ok(lua, 1, 'wood', 'prop_pallet_01a', 99.0, 195.0, 30.0).ok is True, '10 分たてば、また始められる')
lua.eval('T.cancel')(1)
# 同じキャラクターが、別の接続(src)になっても、数えは引き継ぐ
lua.execute("CHARS[7] = 'CHAR1'; POS[7] = { x = 100.0, y = 200.0, z = 30.0 }")
for i in range(15):
    start_ok(lua, 1, 'wood', 'prop_pallet_01a', 105.0, 200.0, 30.0)       # 範囲の中(5 m)。やめても、始めた回数は数える
    lua.eval('T.cancel')(1)
ok(reason(start_ok(lua, 7, 'wood', 'prop_pallet_01a', 105.0, 200.0, 30.0)) == 'limit', '接続し直しても、同じキャラクターの回数は引き継がれる')

# ---- 8. やめる・切断 ---------------------------------------------------------------------------------------------------
lua = fresh()
start_ok(lua, 1, 'wood', 'prop_pallet_01a', 105.0, 200.0, 30.0)
lua.eval('T.cancel')(1)
advance(lua)
ok(reason(lua.eval('T.finish')(1)) == 'invalid', 'やめたあとの「終わった」は断る')
ok(start_ok(lua, 1, 'wood', 'prop_pallet_01a', 105.0, 200.0, 30.0).ok is True, 'やめたあとは、また始められる')
lua.execute("source = 1; HANDLERS['playerDropped']()")
ok(lua.eval('Gather.pending[1]') is None, '切断したら、待ちを捨てる')

# ---- 9. 再起動しても残る --------------------------------------------------------------------------------------------------
lua = fresh()
lua.execute('ROLL = 100; COUNTFORCE = nil')
start_ok(lua, 1, 'trash', 'prop_bin_01a', 105.0, 200.0, 30.0)
advance(lua)
ok(lua.eval('T.finish')(1).ok is True, '(準備)ごみ箱を調べ終える')
# 期限切れの行を 1 つ足す
cur.execute(f'INSERT INTO `{PREFIX}gather` (k, until_at) VALUES (%s, %s)', ('expired:1:1:1', 1800000000 - 5))
lua = fresh(keep_db=True)      # = サーバーの再起動(データベースは残っている)
res = start_ok(lua, 1, 'trash', 'prop_bin_01a', 105.0, 200.0, 30.0)
ok(reason(res) == 'cooldown' and res.remaining > 1700, f'再起動のあとも、調べ終わりが残る: {reason(res)}')
cur.execute(f'SELECT COUNT(*) AS n FROM `{PREFIX}gather` WHERE k = %s', ('expired:1:1:1',))
ok(cur.fetchone()['n'] == 0, '起動のとき、期限切れの行は消す')

# ---- 10. 準備できていないとき・設定の誤り ----------------------------------------------------------------------------------
lua = fresh(init_fails=True)
ok(reason(start_ok(lua, 1, 'wood', 'prop_pallet_01a', 105.0, 200.0, 30.0)) == 'unavailable', 'データベースの準備に失敗したら、集めるのは止める')
ok(lua.eval("T.printed('boom')"), '失敗の原因を、サーバーのコンソールに出す')

bad = "Config.Gather.Sources.wood.loot[#Config.Gather.Sources.wood.loot + 1] = { item = 'x', chance = 100, min = 0, max = 1 }"
bad += "; Config.Gather.Sources.wood.loot[#Config.Gather.Sources.wood.loot + 1] = { item = 'y', chance = 150, min = 1, max = 1 }"
bad += "; Config.Gather.Sources.wood.loot[#Config.Gather.Sources.wood.loot + 1] = { item = 'z', chance = 50, min = 3, max = 2 }"
bad += "; Config.Gather.Sources.wood.loot[#Config.Gather.Sources.wood.loot + 1] = { item = 'w', chance = 50, min = 1.5, max = 2 }"
lua = fresh(config_after_shared=bad)
msgs = [lua.eval(f'PRINTED[{i}]') for i in range(1, int(lua.eval('#PRINTED')) + 1) if 'Bad gather setting' in lua.eval(f'PRINTED[{i}]')]
ok(len(msgs) == 4, f'誤った loot の行(個数 0・確率 150・min > max・小数)を知らせる: {len(msgs)}')
ok(lua.eval('#Config.Gather.Sources.wood.loot') == 2, '誤った行は使わない(正しい 2 行だけ残る)')

# ---- 11. 乱数のふるまい(本物の乱数で、範囲だけ確かめる)-----------------------------------------------------------------------
lua = fresh()
lua.execute('ROLL = nil; COUNTFORCE = nil; GIVEN = {}')
allowed = {'scrapmetal': (1, 2), 'cardboard': (1, 3), 'scrap_wood': (1, 1), 'duct_tape': (1, 1)}
found = {k: 0 for k in allowed}
n = 150
for i in range(n):
    src = 100 + i
    lua.execute(f"CHARS[{src}] = 'C{src}'; POS[{src}] = {{ x = 100.0, y = 200.0, z = 30.0 }}")
    h = lua.eval("joaat('prop_bin_01a')")
    lua.execute(f"POS[{src}] = {{ x = {100.0 + i * 3.0}, y = 200.0, z = 30.0 }}")
    res = lua.eval('T.start')(src, 'trash', h, 100.0 + i * 3.0, 200.0, 30.0)
    advance(lua)
    lua.eval('T.finish')(src)
for i in range(1, int(lua.eval('#GIVEN')) + 1):
    item, count = lua.eval(f'GIVEN[{i}].item'), lua.eval(f'GIVEN[{i}].count')
    ok(item in allowed and allowed[item][0] <= count <= allowed[item][1], f'ごみ箱の戦利品が範囲内: {item} x{count}')
    if item in found:
        found[item] += 1
ok(found['scrapmetal'] > n * 0.4 and found['scrapmetal'] < n * 0.8, f'scrapmetal は、約 60%: {found["scrapmetal"]}/{n}')
ok(found['cardboard'] > n * 0.25 and found['cardboard'] < n * 0.65, f'cardboard は、約 45%: {found["cardboard"]}/{n}')
ok(found['duct_tape'] < n * 0.25, f'duct_tape は、ほとんど出ない(約 8%): {found["duct_tape"]}/{n}')

# ---- 12. 貼り付け用のアイテム(install/ox_inventory)と、設定の食い違い --------------------------------------------------------
# ox_inventory に最初から入っている(貼らなくてよい)アイテム。この PC の ox_inventory 2.48.1 の data/items.lua で確認
STANDARD_ITEMS = {'scrapmetal'}
lua = fresh()
loot_items = set()
for sid in ('cardboard', 'wood', 'trash'):
    src = lua.eval(f'Config.Gather.Sources.{sid}.loot')
    for i in range(1, len(src) + 1):
        loot_items.add(src[i]['item'])

snippet_names = {}
for fname in ('items.lua', 'items.ja.lua'):
    body = (ROOT / 'install' / 'ox_inventory' / fname).read_text(encoding='utf-8')
    probe = LuaRuntime()
    fn = probe.eval('load')('return {\n' + body + '\n}')
    ok(not isinstance(fn, tuple), f'{fname}: 構文が正しい(`return {{ ... }}` で読める)')
    table = fn()
    snippet_names[fname] = {k: table[k] for k in table}
    for name, d in snippet_names[fname].items():
        ok(d['label'] and d['weight'] > 0 and d['client']['image'] == name + '.png', f'{fname}: {name} の定義(label・weight・image)')
        ok((ROOT / 'install' / 'ox_inventory' / 'images' / (name + '.png')).is_file(), f'{fname}: {name} のアイコンがある')

ok(set(snippet_names['items.lua']) == set(snippet_names['items.ja.lua']), 'English と日本語で、同じアイテムを定義している')
# 部品のアイテム(Config.Build.Pieces の item)
part_items = set()
pieces_cfg = lua.eval('Config.Build.Pieces')
for kind in pieces_cfg:
    part_items.add(pieces_cfg[kind]['item'])

mats_cfg = lua.eval('Config.Build.Materials')
for kind in mats_cfg:                          # 自由に置く壁(板・段ボール・トタン)と、寝袋のアイテムも、作業台で作る部品
    part_items.add(mats_cfg[kind]['item'])
part_items.add(lua.eval('Config.Bag.item'))

defined = set(snippet_names['items.lua'])
missing = (loot_items | part_items) - defined - STANDARD_ITEMS
ok(not missing, f'設定の loot と部品のアイテムは、すべて断片に定義があるか、標準のアイテム: 足りない = {missing}')
unused = defined - loot_items - part_items
ok(not unused, f'断片のアイテムは、設定で使われている: 余り = {unused}')
ok(all(snippet_names['items.lua'][n]['consume'] == 0 for n in part_items), '部品のアイテムは consume = 0(使っても減らない。置いたときに減る)')

# クラフト台の断片(crafting.lua)
body = (ROOT / 'install' / 'ox_inventory' / 'crafting.lua').read_text(encoding='utf-8')
probe = LuaRuntime()
probe.execute('vec3 = function(x, y, z) return { x = x, y = y, z = z } end')
fn = probe.eval('load')('return {\n' + body + '\n}')
ok(not isinstance(fn, tuple), 'crafting.lua: 構文が正しい')
benches = fn()
bench = benches[1]
recipes = {bench['items'][i]['name']: bench['items'][i] for i in range(1, len(bench['items']) + 1)}
ok(set(recipes) == part_items, f'作業台で作れる物 = 部品・壁・寝袋のアイテム全部: {set(recipes)}')
for name, r in recipes.items():
    ing = {k: r['ingredients'][k] for k in r['ingredients']}
    ok(set(ing) <= defined | STANDARD_ITEMS, f'{name} の材料は、定義のあるアイテムか標準のアイテム: {set(ing) - defined - STANDARD_ITEMS}')
    ok(r['count'] == 1 and r['duration'] >= 1000, f'{name}: 個数と時間')
# 材料は、集めて手に入る物だけ(loot のどれかで出る)
obtainable = loot_items | STANDARD_ITEMS
ok(all(set(r['ingredients'][k] and k for k in r['ingredients']) <= obtainable for r in recipes.values()), '作業台の材料は、集めて手に入る物だけ(作れない部品が無い)')
cfg_bench = lua.eval('Config.Bench[1]')
zone = bench['zones'][1]
ok(abs(zone['coords']['x'] - cfg_bench['x']) < 1e-6 and abs(zone['coords']['y'] - cfg_bench['y']) < 1e-6, 'クラフト台の座標は、Config.Bench(見える物)と同じ場所')
ok(abs(bench['points'][1]['x'] - cfg_bench['x']) < 1e-6 and abs(bench['points'][1]['y'] - cfg_bench['y']) < 1e-6, 'points も同じ場所')
ok(zone['coords']['z'] >= cfg_bench['z'] and zone['coords']['z'] - cfg_bench['z'] < 1.5, 'ゾーンの高さは、物の少し上')

# ---- 13. ox_inventory の標準(ゴミ箱を漁る)と、重ならない ------------------------------------------------------------------
# ox_inventory 2.48.1 の modules/inventory/client.lua: Inventory.Dumpsters(標準の「Search Dumpster」が付く物)。重なると、同じ物に選択肢が 2 つ出る
STD_DUMPSTERS = {218085040, 666561306, -58485588, -206690185, 1511880420, 682791951}
lua = fresh()
overlap_names = []
for sid in ('cardboard', 'wood', 'trash'):
    models = lua.eval(f'Config.Gather.Sources.{sid}.models')
    for i in range(1, len(models) + 1):
        h = lua.eval(f"joaat('{models[i]}')")
        if (h - 2 ** 32 if h >= 2 ** 31 else h) in STD_DUMPSTERS:
            overlap_names.append(models[i])
ok(not overlap_names, f'標準のゴミ箱(Search Dumpster)と、同じ物を使っていない: 重なり = {overlap_names}')

# ---- 後片付け ----------------------------------------------------------------------------------------------------
drop_tables()
conn.close()
print(f'{COUNT[0] - len(FAILS)} OK / {len(FAILS)} NG')
sys.exit(1 if FAILS else 0)
