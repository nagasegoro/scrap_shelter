"""scrap_shelter の「自由に置く物(壁材)」のクライアント側(client/free.lua)を、ゲームの関数・ox_target・ox_lib の偽物(モック)で、1 フレームずつ動かして確かめる。
確かめること: 物の出し入れ(近づく・離れる)・サーバーからの知らせ・置くモード(狙い → 半透明 → 緑/赤 → 向き・高さ・吸い付き → 置く)・解体。
ゲームでの見え方・操作感・当たり判定・ホイールのキーの番号は、ここでは確かめられない(実機で)。

使い方(lupa が入った Python で):
    python -X utf8 tools/test/test_client_free.py <リソースのフォルダ>
"""
import json
import math
import sys
from pathlib import Path

from lupa import LuaRuntime

ROOT = Path(sys.argv[1]).resolve()
FAILS, COUNT = [], [0]


def ok(cond, msg):
    COUNT[0] += 1
    if not cond:
        FAILS.append(msg)
        print('NG:', msg)


LOCALE_EN = json.loads((ROOT / 'locales' / 'en.json').read_text(encoding='utf-8'))

PRELUDE = r'''
T = {}
NET, HANDLERS, NOTIFIED, TEXTUI, BOXES, CALLS, TARGETS_ADDED, TARGETS_REMOVED, DISABLED = {}, {}, {}, {}, {}, {}, {}, {}, 0
OBJ, NEXT_OBJ = {}, 100
POS = { [1] = { x = 1.0, y = 1.0, z = 1.0 } }
REPLIES, PRESSED = {}, {}
RAY = { hit = true, x = 1.0, y = 1.0, z = 0.0 }
RAY_FLAGS = nil
CAM_YAW = 0.0
PROGRESS_RESULT = true
DEAD, IN_VEHICLE = false, false
HIDE_COUNT = 0

cache = { ped = 1 }
function locale(k, ...) local s = LOCALE_EN[k] if not s then return k end if select('#', ...) > 0 then return s:format(...) end return s end
function joaat(s) return s end                                         -- この試験では、モデルの番号 = 名前(物が何かを、読めるように)
function GetCurrentResourceName() return 'scrap_shelter' end
function GetGameTimer() return 12345 end
KVP = {}
function GetResourceKvpInt(k) return KVP[k] or 0 end
function SetResourceKvpInt(k, v) KVP[k] = v end
SERVER_EVENTS = {}
function TriggerServerEvent(n, ...) SERVER_EVENTS[#SERVER_EVENTS + 1] = { n = n, args = { ... } } end
function IsModelInCdimage(h) return not (MODEL_MISSING and MODEL_MISSING[h]) end
function SetModelAsNoLongerNeeded() end
MODEL_DIMS, MODEL_MISSING = {}, {}                                      -- 寸法を決めていない物は、大きさ 0 の箱(= 家のドアの寸法の確認で、はじかれる)
function GetModelDimensions(h) local d = MODEL_DIMS[h] if d then return d[1], d[2] end return { x = 0.0, y = 0.0, z = 0.0 }, { x = 0.0, y = 0.0, z = 0.0 } end

-- スレッド: Wait で止まり、step() で 1 回ずつ進む
THREADS = {}
function CreateThread(fn) THREADS[#THREADS + 1] = coroutine.create(fn) end
function Wait() coroutine.yield() end
function T.step(n)
    for _ = 1, n or 1 do
        for _, co in ipairs(THREADS) do
            if coroutine.status(co) == 'suspended' then
                local ok, err = coroutine.resume(co)
                if not ok then error(err) end
            end
        end
    end
end

function RegisterNetEvent(n, cb) NET[n] = cb end
COMMANDS = {}
function RegisterCommand(n, cb) COMMANDS[n] = cb end
function AddEventHandler(n, cb) HANDLERS[n] = cb end

-- 物
function CreateObjectNoOffset(hash, x, y, z) NEXT_OBJ = NEXT_OBJ + 1 OBJ[NEXT_OBJ] = { model = hash, x = x, y = y, z = z, h = 0.0 } return NEXT_OBJ end
function SetEntityHeading(e, h) OBJ[e].h = h end
function FreezeEntityPosition(e, f) OBJ[e].frozen = f end
function SetEntityCollision(e, a) OBJ[e].collision = a end
function SetEntityAlpha(e, a) OBJ[e].alpha = a end
function SetEntityCoordsNoOffset(e, x, y, z) OBJ[e].x, OBJ[e].y, OBJ[e].z = x, y, z end
function DoesEntityExist(e) return OBJ[e] ~= nil end
function DeleteEntity(e) OBJ[e] = nil end
function GetEntityCoords(e) if e == 1 then return POS[1] end local o = OBJ[e] return { x = o.x, y = o.y, z = o.z } end
function IsEntityDead() return DEAD end
function GetGameplayCamRot() return { x = 0.0, y = 0.0, z = CAM_YAW } end
function IsPedInAnyVehicle() return IN_VEHICLE end

function DrawBox(x1, y1, z1, x2, y2, z2, r, g, b, a) BOXES[#BOXES + 1] = { x1 = x1, y1 = y1, z1 = z1, x2 = x2, y2 = y2, z2 = z2, r = r, g = g, b = b } end
function DisableControlAction() DISABLED = DISABLED + 1 end
function IsControlJustPressed(_, key) if PRESSED[key] then PRESSED[key] = nil return true end return false end

lib = {
    requestModel = function(h) return h end,
    notify = function(d) NOTIFIED[#NOTIFIED + 1] = d end,
    showTextUI = function(t, o) TEXTUI[#TEXTUI + 1] = t end,
    hideTextUI = function() HIDE_COUNT = HIDE_COUNT + 1 end,
    progressCircle = function(d) CALLS[#CALLS + 1] = { name = 'progress', args = { d } } return PROGRESS_RESULT end,
    callback = {
        await = function(name, delay, ...)
            CALLS[#CALLS + 1] = { name = name, args = { ... } }
            local r = REPLIES[name]
            if type(r) == 'function' then return r(...) end
            return r
        end,
    },
    raycast = {
        fromCamera = function(flags)
            RAY_FLAGS = flags
            Wait()
            if not RAY.hit then return false end
            return true, 0, { x = RAY.x, y = RAY.y, z = RAY.z }
        end,
    },
}

exports = {
    ox_target = {
        addLocalEntity = function(_, list, options) TARGETS_ADDED[#TARGETS_ADDED + 1] = { list = list, options = options } end,
        removeLocalEntity = function(_, e) TARGETS_REMOVED[#TARGETS_REMOVED + 1] = e end,
    },
}

function T.load(rel)
    local fn, err = load(py_read(rel), '@' .. rel)
    assert(fn, err)
    return fn()
end

function T.objects()
    local out = {}
    for id, o in pairs(OBJ) do out[#out + 1] = { id = id, model = o.model, x = o.x, y = o.y, z = o.z, h = o.h, alpha = o.alpha, collision = o.collision } end
    table.sort(out, function(a, b) return a.id < b.id end)
    return out
end
'''

# 自由配置のための、追加のモック(回転・角の位置・ホイール・押している間のキー)
PRELUDE += r'''
HELD = {}
function IsControlPressed(_, key) return HELD[key] == true end
function IsDisabledControlJustPressed(_, key) if PRESSED[key] then PRESSED[key] = nil return true end return false end
function SetEntityRotation(e, x, y, z) OBJ[e].rot = { x = x, y = y, z = z } end
-- 物の角を、回転(オイラー角。ZXY の順 = まず y 軸 → x 軸 → z 軸)させて、世界の位置にする
function GetOffsetFromEntityInWorldCoords(e, x, y, z)
    local o = OBJ[e]
    local r = o.rot or { x = 0.0, y = 0.0, z = 0.0 }
    local cp, sp = math.cos(math.rad(r.x)), math.sin(math.rad(r.x))
    local cr, sr = math.cos(math.rad(r.y)), math.sin(math.rad(r.y))
    local cy, sy = math.cos(math.rad(r.z)), math.sin(math.rad(r.z))
    local x1, z1 = x * cr + z * sr, -x * sr + z * cr          -- y 軸まわり
    local y2, z2 = y * cp - z1 * sp, y * sp + z1 * cp          -- x 軸まわり
    local x3, y3 = x1 * cy - y2 * sy, x1 * sy + y2 * cy       -- z 軸まわり
    return { x = o.x + x3, y = o.y + y3, z = o.z + z2 }
end
'''

BOARD = "{ x = -1.08, y = -0.155, z = 0.0 }, { x = 1.08, y = 0.155, z = 2.13 }"
CARD = "{ x = -1.25, y = -0.78, z = -0.02 }, { x = 0.87, y = 0.92, z = 0.09 }"
FIXED = "Config.Build.Materials.board.variants = { { model = 'prop_fncwood_16a' } }; Config.Build.Materials.card.variants = { { model = 'prop_rub_cardpile_05', pitch = 90.0 } }; Config.Build.WallsNeedPillars = false"
PRE = f"MODEL_DIMS['prop_fncwood_16a'] = {{ {BOARD} }}; MODEL_DIMS['prop_rub_cardpile_05'] = {{ {CARD} }}"


def fresh(reply_list=None, pre=None, post=None):
    if post is None:
        post = FIXED               # 見た目を 1 つに固定する。複数の見た目は、post で自分で渡す試験で見る
    lua = LuaRuntime(unpack_returned_tuples=True, encoding='utf-8')
    g = lua.globals()
    g.LOCALE_EN = lua.table_from(LOCALE_EN)
    g.py_read = lambda rel: (ROOT / rel).read_text(encoding='utf-8')
    lua.execute(PRELUDE)

    if pre:
        lua.execute(pre)             # 模型の寸法など、起動の前に決めておきたいこと
    lua.execute("T.load('config.lua'); T.load('shared/key.lua'); T.load('shared/grid.lua')")
    lua.execute("Config.Build.DoorPush.Enabled = false")        # ふつうの試験では、自動の開け閉め・登り降りは切る(自動の試験は、別にある)

    if post:
        lua.execute(post)            # 設定を、読み込んだあとで、書き換えたいこと

    lua.execute("REPLIES['scrap_shelter:build:list'] = " + (reply_list or "{ pieces = {}, mine = nil }"))
    lua.execute("T.load('client/build.lua')"); lua.execute("T.load('client/free.lua')")
    lua.execute('T.step(2)')           # 起動の同期(Wait(1500) のあと)と、近くの部品を出す処理が走る
    return lua


def objs(lua):
    out = lua.eval('T.objects()')
    return [out[i] for i in range(1, len(out) + 1)]


def note(lua):
    n = int(lua.eval('#NOTIFIED'))
    return (lua.eval(f'NOTIFIED[{n}].description'), lua.eval(f'NOTIFIED[{n}].type')) if n else (None, None)


def calls(lua, name=None):
    out = []
    for i in range(1, int(lua.eval('#CALLS')) + 1):
        c = lua.eval(f'CALLS[{i}]')
        if name is None or c['name'] == name:
            out.append(c)
    return out


# 自分の家(1 マス = 床。x 0〜2 m・y 0〜2 m)と、自由に置いた物
LIST = """{ mine = 7, pieces = {
  { id = 1, base = 7, kind = 'floor', gx = 0, gy = 0, dir = 0, lvl = 0, state = 0, z0 = 0.0 },
  { id = 2, base = 8, kind = 'floor', gx = 200, gy = 200, dir = 0, lvl = 0, state = 0, z0 = 0.0 },
}, objects = {
  { id = 11, base = 7, kind = 'board', x = 1.0, y = 3.0, z = 0.0, rz = 45.0 },
  { id = 12, base = 7, kind = 'card', x = 0.5, y = -1.0, z = 0.78, rz = 90.0 },
  { id = 13, base = 8, kind = 'board', x = 400.0, y = 400.0, z = 0.0, rz = 0.0 },
} }"""
LIST_NOBASE = "{ mine = nil, pieces = {}, objects = {} }"


def NOTIFIED_ALL(lua):
    return [lua.eval(f'NOTIFIED[{i}]') for i in range(1, int(lua.eval('#NOTIFIED')) + 1)]


def models(lua):
    return sorted(o['model'] for o in objs(lua))


def ghosts(lua):
    return [o for o in objs(lua) if o['alpha'] is not None]


def rot_of(lua, oid):
    r = lua.eval(f'OBJ[{oid}].rot')
    return (r['x'], r['y'], r['z']) if r else None


def start(lua, kind='board', ray='x = 1.0, y = 1.0, z = 0.15', steps=4):
    lua.execute(f"RAY = {{ hit = true, {ray} }}; NET['scrap_shelter:client:free:start']('{kind}')")
    lua.execute(f'T.step({steps})')


def place_args(lua):
    pc = calls(lua, 'scrap_shelter:objects:place')
    if not pc:
        return None
    a = pc[-1]['args']
    return [a[i] for i in range(1, 7)]


# ---- 1. 起動の同期・近い物だけ出す -----------------------------------------------------------------------------------------
lua = fresh(LIST, PRE)
os_ = objs(lua)
free = [o for o in os_ if o['model'] in ('prop_fncwood_16a', 'prop_rub_cardpile_05')]
ok(len(free) == 2, f'近い物(板・段ボール)だけ出る。遠い物(約 400 m)は出ない: {models(lua)}')
board = [o for o in free if o['model'] == 'prop_fncwood_16a'][0]
card = [o for o in free if o['model'] == 'prop_rub_cardpile_05'][0]
ok((board['x'], board['y'], board['z']) == (1.0, 3.0, 0.0) and rot_of(lua, board['id']) == (0.0, 0.0, 45.0), f'板: 位置と向き(0, 0, 45): {rot_of(lua, board["id"])}')
ok((card['x'], card['y'], card['z']) == (0.5, -1.0, 0.78) and rot_of(lua, card['id']) == (90.0, 0.0, 90.0), f'段ボール: 立てる傾き(pitch 90)と向き 90: {rot_of(lua, card["id"])}')
ok(all(o['collision'] is True for o in free), '当たり判定あり')
tg = [t for t in (lua.eval(f'TARGETS_ADDED[{i}]') for i in range(1, int(lua.eval('#TARGETS_ADDED')) + 1)) if t['list'] in (board['id'], card['id'])]
ok(len(tg) == 2, 'ox_target の選択肢が付く(解体)')
ok(lua.eval('ScrapBuild.freeActive') is False, '最初は、置くモードではない')

lua.execute('POS[1] = { x = 400.0, y = 400.0, z = 1.0 }')
lua.execute('T.step(1)')
ok(len([o for o in objs(lua) if o['model'] == 'prop_fncwood_16a']) == 1, '遠くへ行って、近づくと、その物が出る(板 1)')
lua.execute('POS[1] = { x = 1.0, y = 1.0, z = 1.0 }')
lua.execute('T.step(1)')
ok(len([o for o in objs(lua) if o['model'] == 'prop_fncwood_16a']) == 1 and len([o for o in objs(lua) if o['model'] == 'prop_rub_cardpile_05']) == 1, '戻ると、元の物が出て、遠い物が消える')
ok(int(lua.eval('#TARGETS_REMOVED')) >= 1, '消すときは、ox_target の選択肢も外す')

# ---- 2. サーバーからの知らせ ------------------------------------------------------------------------------------------------
lua = fresh(LIST, PRE)
n0 = len(objs(lua))
lua.execute("NET['scrap_shelter:client:objects:add']({ id = 20, base = 7, kind = 'board', x = 1.5, y = 1.5, z = 0.0, rz = 10.0 })")
ok(len(objs(lua)) == n0 + 1, '増えたと知らされたら、近ければ、すぐ出す')
lua.execute("NET['scrap_shelter:client:objects:remove'](20)")
ok(len(objs(lua)) == n0, '外されたと知らされたら、その物を消す')
lua.execute("NET['scrap_shelter:client:objects:add']({ id = 21, base = 7, kind = 'board', x = 500.0, y = 500.0, z = 0.0, rz = 0.0 })")
ok(len(objs(lua)) == n0, '遠い物が増えても、出さない')
lua.execute("NET['scrap_shelter:client:objects:add']({ id = 22, base = 7, kind = 'nothing', x = 1.0, y = 1.0, z = 0.0, rz = 0.0 })")
ok(len(objs(lua)) == n0, '知らない種類は、出さない(エラーにもならない)')
lua.execute("NET['scrap_shelter:client:objects:add'](nil); NET['scrap_shelter:client:objects:remove'](999)")
ok(True, '変な知らせでも、止まらない')

# ---- 3. 置くモード: 狙う・半透明・緑 -------------------------------------------------------------------------------------------
lua = fresh(LIST, PRE)
n0 = len(objs(lua))
start(lua)
g = ghosts(lua)
ok(lua.eval('ScrapBuild.freeActive') is True and len(g) == 1 and g[0]['model'] == 'prop_fncwood_16a', f'置くモードに入る: 半透明の板が 1 つ: {len(g)}')
ok(g[0]['alpha'] == 150 and g[0]['collision'] is False, '半透明で、当たり判定は無い')
ok((g[0]['x'], g[0]['y']) == (1.0, 1.0) and abs(g[0]['z'] - 0.15) < 1e-9, f'狙った点(1, 1, 0.15)に、底がつく(板の原点は底): {(g[0]["x"], g[0]["y"], g[0]["z"])}')
ok(rot_of(lua, g[0]['id']) == (0.0, 0.0, 0.0), '向きは 0 度から')
box = lua.eval('BOXES[#BOXES]')
ok((box['r'], box['g'], box['b']) == (70, 200, 90), '置ける所は、緑の目印')
ok('Wall (boards)' in lua.eval('TEXTUI[#TEXTUI]') and 'snap' in lua.eval('TEXTUI[#TEXTUI]'), f'案内に、名前と操作: {lua.eval("TEXTUI[#TEXTUI]")!r}')
ok('on' in lua.eval('TEXTUI[#TEXTUI]'), '吸い付きは、最初は入')

# 置く
lua.execute("REPLIES['scrap_shelter:objects:place'] = { ok = true, object = { id = 30, base = 7, kind = 'board', x = 1.0, y = 1.0, z = 0.15, rz = 0.0 }, left = 5 }")
lua.execute('PRESSED[38] = true')
lua.execute('T.step(4)')
ok(place_args(lua) == ['board', 1000, 1000, 150, 0, 1], f'置く: サーバーに、種類・x・y・z(ミリメートルの整数)・向き(0.1 度)を送る: {place_args(lua)}')
ok(note(lua)[0] == LOCALE_EN['build_ok'] and lua.eval('ScrapBuild.freeActive') is True, '置けたら知らせて、まだ続く(残り 5)')

# ホイール: 向き
lua.execute('PRESSED[241] = true')
lua.execute('T.step(3)')
ok(rot_of(lua, ghosts(lua)[0]['id'])[2] == 5.0, 'ホイールで、向きが 5 度ずつ回る')
lua.execute('HELD[21] = true; PRESSED[241] = true')
lua.execute('T.step(3)')
lua.execute('HELD[21] = nil')
ok(rot_of(lua, ghosts(lua)[0]['id'])[2] == 6.0, 'Shift を押している間は、1 度ずつ')
lua.execute('PRESSED[242] = true')
lua.execute('T.step(3)')
ok(rot_of(lua, ghosts(lua)[0]['id'])[2] == 1.0, '逆に回すと、戻る')
for _ in range(3):
    lua.execute('PRESSED[242] = true')
    lua.execute('T.step(3)')
ok(rot_of(lua, ghosts(lua)[0]['id'])[2] == 346.0, '0 度より下は、360 度に回り込む(1 - 15 = 346)')
lua.execute('PRESSED[15] = true')
lua.execute('T.step(3)')
ok(rot_of(lua, ghosts(lua)[0]['id'])[2] == 351.0, '武器ホイールの操作(止めてある)も、ホイールとして読む')

# Ctrl + ホイール: 高さ
lua.execute('HELD[36] = true; PRESSED[241] = true')
lua.execute('T.step(3)')
ok(abs(ghosts(lua)[0]['z'] - 0.20) < 1e-9 and rot_of(lua, ghosts(lua)[0]['id'])[2] == 351.0, f'Ctrl + ホイールで、高さが 5 cm ずつ上がる(向きは変わらない): {ghosts(lua)[0]["z"]}')
for _ in range(80):
    lua.execute('PRESSED[241] = true')
    lua.execute('T.step(2)')
ok(abs(ghosts(lua)[0]['z'] - (0.15 + 2.4)) < 1e-9, f'高さは、上限(+2.4 m)で止まる: {ghosts(lua)[0]["z"]}')
for _ in range(100):
    lua.execute('PRESSED[242] = true')
    lua.execute('T.step(2)')
ok(abs(ghosts(lua)[0]['z'] - (0.15 - 0.5)) < 1e-9, f'下限(-0.5 m)で止まる: {ghosts(lua)[0]["z"]}')
lua.execute('HELD[36] = nil')
lua.execute('PRESSED[38] = true')
lua.execute('T.step(4)')
ok(place_args(lua) == ['board', 1000, 1000, -350, 3510, 1], f'向きと高さが、置くときの値に入る: {place_args(lua)}')

# G: 吸い付き
lua.execute("RAY = { hit = true, x = 0.2, y = 1.0, z = 0.15 }")
lua.execute('T.step(3)')
g = ghosts(lua)[0]
ok((g['x'], g['y']) == (0.0, 1.0) and rot_of(lua, g['id'])[2] == 90.0, f'ふち(x = 0 の線。0.2 m 以内)に吸い付く: 線の上・ふちに沿う向き(90 度): {(g["x"], g["y"], rot_of(lua, g["id"])[2])}')
lua.execute("RAY = { hit = true, x = 1.0, y = 0.3, z = 0.15 }")
lua.execute('T.step(3)')
g = ghosts(lua)[0]
ok((g['x'], g['y']) == (1.0, 0.0) and rot_of(lua, g['id'])[2] == 0.0, 'y = 0 の線には、向き 0 度で')
lua.execute("RAY = { hit = true, x = 1.0, y = 0.7, z = 0.15 }")
lua.execute('T.step(3)')
g = ghosts(lua)[0]
ok((g['x'], g['y']) == (1.0, 0.7), 'ふちから 0.6 m より遠ければ、吸い付かない')
lua.execute("PRESSED[47] = true; RAY = { hit = true, x = 0.2, y = 1.0, z = 0.15 }")
lua.execute('T.step(3)')
g = ghosts(lua)[0]
ok((g['x'], g['y']) == (0.2, 1.0) and rot_of(lua, g['id'])[2] == 351.0, 'G で吸い付きを切ると、狙った点・ホイールで決めた向きのまま')
ok('off' in lua.eval('TEXTUI[#TEXTUI]'), '案内に、吸い付きが「切」と出る')
lua.execute("PRESSED[47] = true")
lua.execute('T.step(3)')
ok('on' in lua.eval('TEXTUI[#TEXTUI]'), 'もう一度 G で、入')

# 範囲の外は赤
lua.execute("RAY = { hit = true, x = 6.0, y = 1.0, z = 0.15 }; HELD = {}")
lua.execute('T.step(3)')
box = lua.eval('BOXES[#BOXES]')
ok((box['r'], box['g'], box['b']) == (230, 60, 50) and LOCALE_EN['build_outside'] in lua.eval('TEXTUI[#TEXTUI]'), f'範囲の外(床から 4 m)は、赤で、理由が出る: {lua.eval("TEXTUI[#TEXTUI]")!r}')
lua.execute('PRESSED[38] = true')
n_calls = len(calls(lua, 'scrap_shelter:objects:place'))
lua.execute('T.step(4)')
ok(len(calls(lua, 'scrap_shelter:objects:place')) == n_calls, '赤のときは、E を押しても、送らない')
lua.execute("RAY = { hit = true, x = 1.0, y = 1.0, z = 0.15 }; POS[1] = { x = 40.0, y = 40.0, z = 1.0 }")
lua.execute('T.step(3)')
box = lua.eval('BOXES[#BOXES]')
ok((box['r'], box['g'], box['b']) == (230, 60, 50) and LOCALE_EN['build_far'] in lua.eval('TEXTUI[#TEXTUI]'), '自分から遠すぎる所も、赤')
lua.execute("POS[1] = { x = 1.0, y = 1.0, z = 1.0 }; RAY = { hit = true, x = 1.0, y = 1.0, z = 0.15 }")
lua.execute('T.step(3)')
lua.execute("RAY = { hit = false }")
lua.execute('T.step(3)')
ok(ghosts(lua)[0]['z'] < -40.0, '何も狙っていないときは、半透明の物を、下にしまう')

# やめる
lua.execute("PRESSED[177] = true")
lua.execute('T.step(4)')
ok(lua.eval('ScrapBuild.freeActive') is False and len(ghosts(lua)) == 0, 'Backspace でやめる: 半透明の物が消えて、モードが終わる')
ok(lua.eval('HIDE_COUNT') >= 1, '案内も消える')
ok(note(lua)[0] == LOCALE_EN['build_cancelled'], 'やめたことを知らせる')

# ---- 4. 段ボール(立てる・底の高さ)-----------------------------------------------------------------------------------------------
lua = fresh(LIST, PRE)
start(lua, 'card')
g = ghosts(lua)[0]
ok(g['model'] == 'prop_rub_cardpile_05' and rot_of(lua, g['id']) == (90.0, 0.0, 0.0), f'段ボール: pitch 90 で立てる: {rot_of(lua, g["id"])}')
ok(abs(g['z'] - (0.15 + 0.78)) < 1e-6, f'立てたあとの底(原点より 0.78 m 下)が、狙った高さにつく: z = {g["z"]}')
lua.execute("REPLIES['scrap_shelter:objects:place'] = { ok = true, object = { id = 31, base = 7, kind = 'card', x = 1.0, y = 1.0, z = 0.93, rz = 0.0 }, left = 0 }")
lua.execute('PRESSED[38] = true')
lua.execute('T.step(4)')
a = place_args(lua)
ok(a[0] == 'card' and a[3] == 930, f'段ボールの置く高さ(底が 0.15 m): z = {a}')
ok(lua.eval('ScrapBuild.freeActive') is False and len(ghosts(lua)) == 0, '残りが 0 になったら、置くモードを抜ける')

# ---- 5. 置けない・断られる ---------------------------------------------------------------------------------------------------
lua = fresh(LIST_NOBASE, PRE)
start(lua)
ok(lua.eval('ScrapBuild.freeActive') is False and len(ghosts(lua)) == 0, '家が無いと、置くモードに入らない')
ok(note(lua) == (LOCALE_EN['build_firstfloor'], 'error'), f'家が無い理由が出る: {note(lua)}')

lua = fresh(LIST, "MODEL_MISSING['prop_fncwood_16a'] = true")
start(lua)
ok(lua.eval('ScrapBuild.freeActive') is False and note(lua)[1] == 'error', '物がゲームに無いときは、入らない(エラーを知らせる)')

lua = fresh(LIST, PRE)
start(lua)
for reason, key in (('outside', 'build_outside'), ('foreign', 'build_foreign'), ('limit', 'build_limit'), ('gridwall', 'build_gridwall'), ('noitem', 'build_noitem')):
    lua.execute(f"REPLIES['scrap_shelter:objects:place'] = {{ ok = false, reason = '{reason}' }}; PRESSED[38] = true")
    lua.execute('T.step(4)')
    text = note(lua)[0]
    ok(text is not None and text.startswith(LOCALE_EN[key].split('%')[0]) and note(lua)[1] == 'error', f'サーバーの断り({reason})が、画面に出る: {text}')
    ok(lua.eval('ScrapBuild.freeActive') is True, f'断られても、モードは続く({reason})')
lua.execute("REPLIES['scrap_shelter:objects:place'] = nil; PRESSED[38] = true")
lua.execute('T.step(4)')
ok(note(lua)[1] == 'error', '返事が無いときも、エラー(止まらない)')

lua.execute('DEAD = true')
lua.execute('T.step(3)')
ok(lua.eval('ScrapBuild.freeActive') is False and len(ghosts(lua)) == 0, '死んだら、モードを抜ける')
lua.execute('DEAD = false')
start(lua)
lua.execute('IN_VEHICLE = true')
lua.execute('T.step(3)')
ok(lua.eval('ScrapBuild.freeActive') is False, '車に乗ったら、モードを抜ける')
lua.execute('IN_VEHICLE = false')

# ---- 5b. 別の建築アイテムへの切り替え -------------------------------------------------------------------------------------------
lua = fresh(LIST, PRE)
start(lua)
n_notes = int(lua.eval('#NOTIFIED'))
lua.execute("NET['scrap_shelter:client:build:start']('pillar')")
lua.execute('T.step(8)')
gh = ghosts(lua)
ok(lua.eval('ScrapBuild.freeActive') is False and len(gh) == 4 and all(o['model'] == 'prop_cons_plank' for o in gh), f'壁の置くモードの最中に、柱を使うと、柱の建築モードに切り替わる: {[o["model"] for o in gh]}')
ok(int(lua.eval('#NOTIFIED')) == n_notes, '切り替えのとき、「やめました」とは出さない')
ok(lua.eval('ScrapBuild.inBuild()') is True, '建築モード(格子)に入っている')
lua.execute("NET['scrap_shelter:client:free:start']('card')")
lua.execute('T.step(8)')
gh = ghosts(lua)
ok(lua.eval('ScrapBuild.freeActive') is True and lua.eval('ScrapBuild.inBuild()') is False and len(gh) == 1 and gh[0]['model'] == 'prop_rub_cardpile_05', f'柱の建築モードの最中に、壁のアイテムを使うと、自由配置(段ボール)に切り替わる: {[o["model"] for o in gh]}')
lua.execute("NET['scrap_shelter:client:free:start']('board')")
lua.execute('T.step(8)')
gh = ghosts(lua)
ok(lua.eval('ScrapBuild.freeActive') is True and len(gh) == 1 and gh[0]['model'] == 'prop_fncwood_16a', f'自由配置の最中に、別の壁(板)を使うと、板に切り替わる: {[o["model"] for o in gh]}')
# 切り替えたあとの操作が、2 重にならない(ホイール 1 目盛り = 5 度)
lua.execute("RAY = { hit = true, x = 1.0, y = 1.0, z = 0.15 }; PRESSED[241] = true")
lua.execute('T.step(4)')
ok(rot_of(lua, ghosts(lua)[0]['id'])[2] == 5.0, f'切り替えを重ねても、ホイールの 1 目盛りは 5 度のまま(古いループが残っていない): {rot_of(lua, ghosts(lua)[0]["id"])}')
lua.execute("PRESSED[177] = true")
lua.execute('T.step(6)')
ok(lua.eval('ScrapBuild.freeActive') is False and ghosts(lua) == [], 'Backspace でやめられる')

# 集める選択肢: 自分の物には出さない
lua = fresh(LIST, PRE)
start(lua)
ok(all(lua.eval(f'ScrapBuild.owned[{o["id"]}]') is True for o in objs(lua) if o['model'] in ('prop_fncwood_16a', 'prop_rub_cardpile_05')), '出した物(壁・半透明の物)は、owned に入る(集める選択肢を付けないため)')

# ---- 6. 解体 ---------------------------------------------------------------------------------------------------------------------
lua = fresh(LIST, PRE)
tg = [lua.eval(f'TARGETS_ADDED[{i}]') for i in range(1, int(lua.eval('#TARGETS_ADDED')) + 1)]
bid = [o for o in objs(lua) if o['model'] == 'prop_fncwood_16a'][0]['id']
t = [x for x in tg if x['list'] == bid][0]
opt = t['options'][1]
ok(opt['name'] == 'scrap_shelter_object_dismantle' and opt['label'] == LOCALE_EN['build_dismantle'], '選択肢: 解体する')
ok(opt['canInteract']() is True, '自分の物には、選択肢が出る')
start(lua)
ok(lua.eval('ScrapBuild.freeActive') is True and opt['canInteract']() is False, '置くモードの間は、出ない')
lua.execute("PRESSED[177] = true")
lua.execute('T.step(4)')
ok(opt['canInteract']() is True, 'モードを抜けると、また出る')
lua.execute("REPLIES['scrap_shelter:objects:remove'] = { ok = true }")
opt['onSelect']()
rc = calls(lua, 'scrap_shelter:objects:remove')
ok(len(rc) == 1 and rc[0]['args'][1] == 11, f'解体: サーバーに、物の番号を送る: {rc[0]["args"][1] if rc else None}')
ok(note(lua)[0] == LOCALE_EN['build_removed'], '解体できたら知らせる')
lua.execute("REPLIES['scrap_shelter:objects:remove'] = { ok = false, reason = 'full' }")
opt['onSelect']()
ok(note(lua) == (LOCALE_EN['build_full'], 'error'), f'断られたら、理由を出す: {note(lua)}')
lua.execute('PROGRESS_RESULT = false')
n = len(calls(lua, 'scrap_shelter:objects:remove'))
opt['onSelect']()
ok(len(calls(lua, 'scrap_shelter:objects:remove')) == n, '進行バーを途中でやめたら、送らない')
lua.execute('PROGRESS_RESULT = true')
lua = fresh(LIST.replace('mine = 7', 'mine = 99'), PRE)
tg = [lua.eval(f'TARGETS_ADDED[{i}]') for i in range(1, int(lua.eval('#TARGETS_ADDED')) + 1)]
bid = [o for o in objs(lua) if o['model'] == 'prop_fncwood_16a'][0]['id']
ok([x for x in tg if x['list'] == bid][0]['options'][1]['canInteract']() is False, 'ほかの人の物には、選択肢が出ない')

# ---- 7. 見た目(variant)・中心・立てる向き ------------------------------------------------------------------------------------------
def dims(name, mn, mx):
    return f"MODEL_DIMS['{name}'] = {{ {{ x = {mn[0]}, y = {mn[1]}, z = {mn[2]} }}, {{ x = {mx[0]}, y = {mx[1]}, z = {mx[2]} }} }}; "


D07A = dims('prop_fncwood_07a', (-0.01, -0.04, -0.01), (1.94, 0.06, 1.92))                   # 原点が左下の角(実機の測定)
DPL = dims('prop_metal_plates01', (-1.2, -0.6, 0.0), (1.2, 0.6, 0.2))                         # 平らな板(仮の寸法)
DTALL = dims('prop_rub_scrap_03', (-1.12, -0.15, 0.0), (1.12, 0.15, 2.73))                    # 立った板
DWIDEY = dims('prop_wide_y', (-0.05, -1.0, 0.0), (0.05, 1.0, 2.0))                            # 幅が y 方向の板
V2 = "Config.Build.Materials.board.variants = { { model = 'prop_fncwood_16a' }, { model = 'prop_fncwood_07a' }, { model = 'prop_rub_planks_03' } }; Config.Build.WallsNeedPillars = false"

# 原点が角にある物(07a)でも、箱の中心が、狙った点に来る
lua = fresh(LIST, PRE + '; ' + D07A, "Config.Build.Materials.board.variants = { { model = 'prop_fncwood_07a' } }; Config.Build.WallsNeedPillars = false")
start(lua, ray='x = 1.0, y = 1.0, z = 0.15')
g = ghosts(lua)[0]
cx, cy = (-0.01 + 1.94) / 2, (-0.04 + 0.06) / 2
a = math.radians(rot_of(lua, g['id'])[2])
ccx, ccy = g['x'] + cx * math.cos(a) - cy * math.sin(a), g['y'] + cx * math.sin(a) + cy * math.cos(a)
ok(abs(ccx - 1.0) < 1e-6 and abs(ccy - 1.0) < 1e-6, f'原点が角にある物(07a)も、箱の中心が、狙った点(1, 1)に来る: ({ccx:.3f}, {ccy:.3f}) 向き {math.degrees(a)}')
ok(abs(g['z'] - (0.15 + 0.01)) < 1e-6, f'底の高さも合う(底は原点の 0.01 m 下): z = {g["z"]}')
lua.execute("RAY = { hit = true, x = 1.0, y = 1.0, z = 0.15 }; PRESSED[241] = true")
lua.execute('T.step(4)')
g = ghosts(lua)[0]
a = math.radians(rot_of(lua, g['id'])[2])
ccx, ccy = g['x'] + cx * math.cos(a) - cy * math.sin(a), g['y'] + cx * math.sin(a) + cy * math.cos(a)
ok(abs(ccx - 1.0) < 1e-6 and abs(ccy - 1.0) < 1e-6, f'ホイールで回しても、箱の中心は、狙った点のまま: ({ccx:.3f}, {ccy:.3f}) 向き {math.degrees(a):.0f}')
lua.execute("REPLIES['scrap_shelter:objects:place'] = { ok = true, left = 4 }; PRESSED[38] = true")
lua.execute('T.step(4)')
pa = place_args(lua)
ok(pa[0] == 'board' and pa[5] == 1, f'置くときは、見た目の番号も送る: {pa}')

# 見た目: ひとりでには変わらない・R で切り替える・選んだ番号を覚える・番号を送る
lua = fresh(LIST, PRE + '; ' + D07A + dims('prop_rub_planks_03', (-0.48, -0.02, -1.24), (0.48, 0.02, 1.24)), V2)
start(lua)
g = ghosts(lua)[0]
ok(g['model'] == 'prop_fncwood_16a', f'はじめの見た目は、1 番(ランダムではない): {g["model"]}')
ok('[R]' in lua.eval('TEXTUI[#TEXTUI]') and '1/3' in lua.eval('TEXTUI[#TEXTUI]'), f'案内に、R と見た目の番号(1/3): {lua.eval("TEXTUI[#TEXTUI]")!r}')
lua.execute("RAY = { hit = true, x = 1.0, y = 1.0, z = 0.15 }; PRESSED[241] = true")
lua.execute('T.step(3)')
yaw0 = rot_of(lua, ghosts(lua)[0]['id'])[2]
lua.execute('PRESSED[45] = true')
lua.execute('T.step(4)')
gs = ghosts(lua)
ok(len(gs) == 1 and gs[0]['model'] == 'prop_fncwood_07a' and '2/3' in lua.eval('TEXTUI[#TEXTUI]'), f'R で、次の見た目(2/3)に切り替わる(半透明は 1 つのまま): {[o["model"] for o in gs]}')
ok(rot_of(lua, gs[0]['id'])[2] == yaw0, 'R で切り替えても、向きは変わらない')
lua.execute("REPLIES['scrap_shelter:objects:place'] = { ok = true, left = 4 }; PRESSED[38] = true")
lua.execute('T.step(4)')
pa = place_args(lua)
ok(pa[0] == 'board' and pa[5] == 2, f'2 番の見た目で置くと、番号 2 を送る: {pa}')
ok(ghosts(lua)[0]['model'] == 'prop_fncwood_07a' and '2/3' in lua.eval('TEXTUI[#TEXTUI]'), f'置いたあとも、見た目は変わらない(ランダムに変わらない): {ghosts(lua)[0]["model"]}')
for _ in range(5):
    lua.execute("PRESSED[38] = true")
    lua.execute('T.step(4)')
ok(ghosts(lua)[0]['model'] == 'prop_fncwood_07a', '何枚置いても、同じ見た目のまま')
lua.execute('PRESSED[45] = true')
lua.execute('T.step(4)')
lua.execute('PRESSED[45] = true')
lua.execute('T.step(4)')
ok(ghosts(lua)[0]['model'] == 'prop_fncwood_16a' and '1/3' in lua.eval('TEXTUI[#TEXTUI]'), 'R を続けると、最後の次は、1 番にもどる')
lua.execute('PRESSED[45] = true')
lua.execute('T.step(4)')
lua.execute("PRESSED[177] = true")
lua.execute('T.step(4)')
ok(int(lua.eval("KVP['scrap_shelter:look:board']")) == 2, '選んだ番号(2)を、種類ごとに、覚える(KVP。再接続しても)')
start(lua)
ok(ghosts(lua)[0]['model'] == 'prop_fncwood_07a' and '2/3' in lua.eval('TEXTUI[#TEXTUI]'), '次に、同じ種類を使うときも、覚えた見た目(2 番)から始める')
lua.execute("PRESSED[177] = true")
lua.execute('T.step(4)')
start(lua, 'card')
ok(ghosts(lua)[0]['model'] == 'prop_rub_cardpile_05' and '1/5' in lua.eval('TEXTUI[#TEXTUI]'), f'別の種類(段ボール)は、別に覚える(はじめは 1 番 = 1/5): {lua.eval("TEXTUI[#TEXTUI]")!r}')
lua.execute("PRESSED[177] = true")
lua.execute('T.step(4)')
# 覚えた番号が、いまの見た目の数より大きいとき(設定で見た目を減らしたあと)は、1 番にもどる
lua = fresh(LIST, PRE, "Config.Build.Materials.board.variants = { { model = 'prop_fncwood_16a' }, { model = 'prop_fncwood_07a' } }")
lua.execute("KVP['scrap_shelter:look:board'] = 9")
start(lua)
ok(ghosts(lua)[0]['model'] == 'prop_fncwood_16a' and '1/2' in lua.eval('TEXTUI[#TEXTUI]'), '覚えた番号が、見た目の数(2)より大きければ、1 番から始める')
lua.execute("PRESSED[177] = true")
lua.execute('T.step(4)')

# 立てる向き・面の向き(ゲームの寸法から自動で)
lua = fresh(LIST, PRE + '; ' + DPL, "Config.Build.Materials.board.variants = { { model = 'prop_metal_plates01', stand = true } }; Config.Build.WallsNeedPillars = false")
start(lua)
ok(rot_of(lua, ghosts(lua)[0]['id'])[0] == 90.0, f'平らな板(stand = true)は、90 度立てる: {rot_of(lua, ghosts(lua)[0]["id"])}')
ok(abs(ghosts(lua)[0]['z'] - (0.15 + 0.6)) < 1e-6, f'立てた底が、狙った高さにつく(y 幅 1.2 の半分): z = {ghosts(lua)[0]["z"]}')
lua = fresh(LIST, PRE + '; ' + DTALL, "Config.Build.Materials.board.variants = { { model = 'prop_rub_scrap_03', stand = true } }; Config.Build.WallsNeedPillars = false")
start(lua)
ok(rot_of(lua, ghosts(lua)[0]['id'])[0] == 0.0, '背の高い板は、stand = true でも、立てない')
lua = fresh(LIST, PRE + '; ' + DWIDEY, "Config.Build.Materials.board.variants = { { model = 'prop_wide_y' } }; Config.Build.WallsNeedPillars = false")
start(lua)
ok(rot_of(lua, ghosts(lua)[0]['id'])[2] == 270.0, f'面が y 方向に伸びる物は、はじめの向きを 270 度にして、x 方向に合わせる: {rot_of(lua, ghosts(lua)[0]["id"])}')
lua.execute("RAY = { hit = true, x = 0.2, y = 1.0, z = 0.15 }")
lua.execute('T.step(3)')
ok(rot_of(lua, ghosts(lua)[0]['id'])[2] == 0.0, '吸い付いたとき、面が y 方向の物は、y 方向のふち(x = 0 の線)に、向き 0 度で沿う')

# ---- 8. 柱の規則(見た目の確認)-------------------------------------------------------------------------------------------------------
PILL = "Config.Build.WallsNeedPillars = true"
lua = fresh(LIST, PRE, "Config.Build.Materials.board.variants = { { model = 'prop_fncwood_16a' } }; Config.Build.Materials.card.variants = { { model = 'prop_rub_cardpile_05', pitch = 90.0 } }; " + PILL)
start(lua, 'card')
ok(lua.eval('BOXES[#BOXES]')['g'] == 200, '1 マスの拠点: 段ボールの壁は、柱が無くても、緑')
start(lua, 'board')
box = lua.eval('BOXES[#BOXES]')
ok(box['g'] == 60 and LOCALE_EN['build_wallpillar'] in lua.eval('TEXTUI[#TEXTUI]'), f'木の壁は、柱が無いと、赤で、理由が出る: {lua.eval("TEXTUI[#TEXTUI]")!r}')
LISTP = LIST.replace("  { id = 2, base = 8,", "  { id = 40, base = 7, kind = 'pillar', gx = 0, gy = 0, dir = 0, lvl = 0, state = 0, z0 = 0.0 },\n  { id = 2, base = 8,")
lua = fresh(LISTP, PRE, "Config.Build.Materials.board.variants = { { model = 'prop_fncwood_16a' } }; " + PILL)
start(lua, 'board')
ok(lua.eval('BOXES[#BOXES]')['g'] == 200, '柱が近くにあれば、木の壁も、緑')
lua.execute("RAY = { hit = true, x = 2.3, y = 1.5, z = 0.15 }")
lua.execute('T.step(3)')
ok(lua.eval('BOXES[#BOXES]')['g'] == 60, '柱から 2.2 m より遠い所は、赤')
LIST2 = LIST.replace("  { id = 2, base = 8,", "  { id = 41, base = 7, kind = 'floor', gx = 1, gy = 0, dir = 0, lvl = 0, state = 0, z0 = 0.0 },\n  { id = 2, base = 8,")
lua = fresh(LIST2, PRE, "Config.Build.Materials.card.variants = { { model = 'prop_rub_cardpile_05', pitch = 90.0 } }; " + PILL)
start(lua, 'card', ray='x = 1.0, y = 1.0, z = 0.15')
box = lua.eval('BOXES[#BOXES]')
ok(box['g'] == 60 and LOCALE_EN['build_wallpillar'] in lua.eval('TEXTUI[#TEXTUI]'), '2 マスの拠点では、段ボールの壁も、柱が要る(赤)')

# ---- 9. 寝袋 -------------------------------------------------------------------------------------------------------------------------
BAGPRE = PRE + '; ' + dims('prop_rub_matress_02', (-1.05, -0.49, -0.115), (1.05, 0.49, 0.115))
BAGPOST = "Config.Bag.variants = { { model = 'prop_rub_matress_02' } }"
lua = fresh(LIST_NOBASE, BAGPRE, BAGPOST)
start(lua, 'bag', ray='x = 3.0, y = 3.0, z = 0.1')
gs = ghosts(lua)
ok(lua.eval('ScrapBuild.freeActive') is True and len(gs) == 1 and gs[0]['model'] == 'prop_rub_matress_02', '寝袋は、家が無くても、置くモードに入れる')
ok(lua.eval('BOXES[#BOXES]')['g'] == 200, '緑')
ok(abs(gs[0]['z'] - (0.1 + 0.115)) < 1e-6, f'マットレスの底(原点の 0.115 m 下)が、狙った高さにつく: z = {gs[0]["z"]}')
ok(LOCALE_EN['piece_bag'] in lua.eval('TEXTUI[#TEXTUI]'), '案内に、寝袋の名前')
lua.execute("REPLIES['scrap_shelter:bag:place'] = { ok = true, left = 0 }; PRESSED[38] = true")
lua.execute('T.step(4)')
bc = calls(lua, 'scrap_shelter:bag:place')
args = [bc[0]['args'][i] for i in range(1, 6)] if bc else None
ok(len(bc) == 1 and args[0] == 3000 and args[1] == 3000 and args[4] == 1 and not calls(lua, 'scrap_shelter:objects:place'), f'寝袋は、寝袋用の呼び出しで、(x, y, z, 向き, 見た目)を送る: {args}')
ok(lua.eval('ScrapBuild.freeActive') is False and note(lua)[0] == LOCALE_EN['bag_placed'], '残りが 0 なら、モードを抜けて、知らせる')

LISTF = "{ mine = 7, pieces = { { id = 1, base = 7, kind = 'floor', gx = 0, gy = 0, dir = 0, lvl = 0, state = 0, z0 = 0.0 }, { id = 2, base = 8, kind = 'floor', gx = 3, gy = 0, dir = 0, lvl = 0, state = 0, z0 = 0.0 } }, objects = {}, bags = {} }"
lua = fresh(LISTF, BAGPRE, BAGPOST)
start(lua, 'bag', ray='x = 5.5, y = 1.0, z = 0.1')
ok(lua.eval('BOXES[#BOXES]')['g'] == 60 and LOCALE_EN['build_foreign'] in lua.eval('TEXTUI[#TEXTUI]'), f'ほかの人の家の範囲の中は、赤: {lua.eval("TEXTUI[#TEXTUI]")!r}')
lua.execute("RAY = { hit = true, x = 1.0, y = 1.0, z = 0.1 }")
lua.execute('T.step(3)')
ok(lua.eval('BOXES[#BOXES]')['g'] == 200, '自分の家の中は、緑')
lua.execute("RAY = { hit = true, x = 40.0, y = 40.0, z = 0.1 }; POS[1] = { x = 40.0, y = 40.0, z = 1.0 }")
lua.execute('T.step(3)')
ok(lua.eval('BOXES[#BOXES]')['g'] == 200, '家から遠い所も、緑(寝袋は、どこでも置ける)')
lua.execute("PRESSED[177] = true")
lua.execute('T.step(4)')

# 寝袋の出し入れ・拾う
LISTB = "{ mine = 7, pieces = {}, objects = {}, bags = { { id = 1, kind = 'bag', x = 3.0, y = 3.0, z = 0.115, rz = 90.0, v = 1, mine = true }, { id = 2, kind = 'bag', x = 5.0, y = 3.0, z = 0.115, rz = 0.0, v = 1, mine = false }, { id = 3, kind = 'bag', x = 500.0, y = 500.0, z = 0.0, rz = 0.0, v = 1, mine = false } } }"
lua = fresh(LISTB, BAGPRE, BAGPOST)
mats = [o for o in objs(lua) if o['model'] == 'prop_rub_matress_02']
ok(len(mats) == 2, f'近い寝袋だけ出る(遠い物は出ない): {len(mats)}')
ok(lua.eval('ScrapBuild.hasBag()') is True, '自分の寝袋があると分かる(復活の案内の文のため)')
tg = {t['list']: t for t in (lua.eval(f'TARGETS_ADDED[{i}]') for i in range(1, int(lua.eval('#TARGETS_ADDED')) + 1))}
mine_obj = [o for o in mats if o['x'] == 3.0][0]
other_obj = [o for o in mats if o['x'] == 5.0][0]
sleep_opt, opt = tg[mine_obj['id']]['options'][1], tg[mine_obj['id']]['options'][2]
ok(sleep_opt['name'] == 'scrap_shelter_bag_sleep' and sleep_opt['canInteract']() is True, '自分の寝袋には、「寝る」が出る')
ok(opt['name'] == 'scrap_shelter_bag_pickup' and opt['canInteract']() is True, '自分の寝袋には、「拾う」も出る')
ok(tg[other_obj['id']]['options'][1]['canInteract']() is False and tg[other_obj['id']]['options'][2]['canInteract']() is False, 'ほかの人の寝袋には、どちらも出ない')
lua.execute("ScrapBuild.sleep = function(o) SLEPT = o.id end")
sleep_opt['onSelect']()
ok(lua.eval('SLEPT') == 1, '「寝る」を選ぶと、client/sleep.lua の ScrapBuild.sleep に、寝袋を渡す')
lua.execute("ScrapBuild.asleep = true")
ok(sleep_opt['canInteract']() is False and opt['canInteract']() is False, '寝ている間は、「寝る」も「拾う」も出ない')
lua.execute("ScrapBuild.asleep = false")
lua.execute("REPLIES['scrap_shelter:bag:pickup'] = { ok = true }")
opt['onSelect']()
pc = calls(lua, 'scrap_shelter:bag:pickup')
ok(len(pc) == 1 and pc[0]['args'][1] == 1 and note(lua)[0] == LOCALE_EN['bag_picked'], '拾う: 進行バーのあと、サーバーに番号を送って、知らせる')
lua.execute("NET['scrap_shelter:client:bag:remove'](1)")
ok(len([o for o in objs(lua) if o['model'] == 'prop_rub_matress_02']) == 1 and lua.eval('ScrapBuild.hasBag()') is False, '消えたと知らされたら、物を消す(自分の寝袋は、もう無い)')
lua.execute("NET['scrap_shelter:client:bag:add']({ id = 9, kind = 'bag', x = 2.0, y = 2.0, z = 0.115, rz = 10.0, v = 1, mine = true })")
ok(len([o for o in objs(lua) if o['model'] == 'prop_rub_matress_02']) == 2 and lua.eval('ScrapBuild.hasBag()') is True, '増えたと知らされたら、すぐ出す')
lua.execute("REPLIES['scrap_shelter:bag:pickup'] = { ok = false, reason = 'full' }")
tg = {t['list']: t for t in (lua.eval(f'TARGETS_ADDED[{i}]') for i in range(1, int(lua.eval('#TARGETS_ADDED')) + 1))}
new = [o for o in objs(lua) if o['model'] == 'prop_rub_matress_02' and o['x'] == 2.0][0]
tg[new['id']]['options'][2]['onSelect']()
ok(note(lua) == (LOCALE_EN['build_full'], 'error'), f'断られたら、理由を出す: {note(lua)}')

# 壁・寝袋の置くモードの切り替え
lua = fresh(LIST, BAGPRE + '; ' + PRE, BAGPOST + '; ' + FIXED.replace('Config.Build.WallsNeedPillars = false', 'Config.Build.WallsNeedPillars = false'))
start(lua, 'board')
lua.execute("NET['scrap_shelter:client:free:start']('bag')")
lua.execute('T.step(8)')
gs = ghosts(lua)
ok(lua.eval('ScrapBuild.freeActive') is True and len(gs) == 1 and gs[0]['model'] == 'prop_rub_matress_02', '壁の置くモードの最中に、寝袋を使うと、寝袋に切り替わる')

# ---- 10. 段ボールの床・天井(自由配置)---------------------------------------------------------------------------------------------
D06 = dims('prop_rub_cardpile_06', (-1.23, -0.77, -0.01), (1.12, 0.71, 0.05))
FLAT = "Config.Build.Materials.cardfloor.variants = { { model = 'prop_rub_cardpile_06' } }; Config.Build.Materials.cardroof.variants = { { model = 'prop_rub_cardpile_06' } }; Config.Build.WallsNeedPillars = true"
LIST_FLOORS = """{ mine = 7, pieces = {}, objects = {
  { id = 1, base = 7, kind = 'cardfloor', x = 1.0, y = 1.0, z = 0.04, rz = 0.0, v = 1, z0 = 0.0 },
} }"""

# 家が無いときは、段ボールの床だけ、置くモードに入れる(家を始める)
lua = fresh(LIST_NOBASE, PRE + '; ' + D06, FLAT)
start(lua, 'board')
ok(lua.eval('ScrapBuild.freeActive') is False, '家が無いと、板の壁は、置くモードに入れない')
start(lua, 'cardroof')
ok(lua.eval('ScrapBuild.freeActive') is False, '家が無いと、天井(屋根)も、入れない')
start(lua, 'cardfloor', ray='x = 3.0, y = 3.0, z = 0.0')
g = ghosts(lua)
ok(lua.eval('ScrapBuild.freeActive') is True and len(g) == 1 and g[0]['model'] == 'prop_rub_cardpile_06', '家が無くても、段ボールの床は、置くモードに入れる')
ok(rot_of(lua, g[0]['id'])[0] == 0.0 and abs(g[0]['z'] - (0.0 + 0.01)) < 1e-6, f'床は、寝かせたまま(傾けない)・底が、狙った高さにつく: z = {g[0]["z"]}')
ok('off' in lua.eval('TEXTUI[#TEXTUI]'), '床は、はじめ、格子への吸い付きが切(自由に置くため)')
ok(lua.eval('BOXES[#BOXES]')['g'] == 200, '緑(家が無いので、足場は要らない)')
lua.execute("REPLIES['scrap_shelter:objects:place'] = { ok = true, object = { id = 5, base = 9, kind = 'cardfloor', x = 3.0, y = 3.0, z = 0.01, rz = 0.0, v = 1, z0 = 0.0 }, left = 3 }; PRESSED[38] = true")
lua.execute('T.step(4)')
pc = calls(lua, 'scrap_shelter:objects:place')
a = [pc[0]['args'][i] for i in range(1, 8)] if pc else None
cxm, cym = (-1.23 + 1.12) / 2, (-0.77 + 0.71) / 2                                  # 箱の中心の、原点からのずれ
ok(a is not None and a[0] == 'cardfloor' and a[1] == round((3.0 - cxm) * 1000) and a[2] == round((3.0 - cym) * 1000) and a[3] == round(0.01 * 1000) and a[6] == 0.0, f'箱の中心が、狙った点 (3, 3) に来る原点の位置(mm)と、家を始めるときの、地面の高さ(7 番目 = 0.0)を送る: {a}')
ok(lua.eval('ScrapBuild.myBase()') == 9, '置けたら、自分の家の番号が分かる(以降、壁・天井が置ける)')
lua.execute('PRESSED[177] = true')
lua.execute('T.step(4)')

# 他人の家の範囲の中では、家を始められない
LIST_OTHER = "{ mine = nil, pieces = {}, objects = { { id = 1, base = 8, kind = 'cardfloor', x = 3.0, y = 3.0, z = 0.04, rz = 0.0, v = 1, z0 = 0.0 } } }"
lua = fresh(LIST_OTHER, PRE + '; ' + D06, FLAT)
start(lua, 'cardfloor', ray='x = 4.5, y = 3.0, z = 0.0')
ok(lua.eval('BOXES[#BOXES]')['g'] == 60 and LOCALE_EN['build_foreign'] in lua.eval('TEXTUI[#TEXTUI]'), '他人の段ボールの床(の足場)の 2.2 m 以内では、赤(家を始められない)')
lua.execute("RAY = { hit = true, x = 9.0, y = 3.0, z = 0.0 }; POS[1] = { x = 9.0, y = 3.0, z = 1.0 }")
lua.execute('T.step(3)')
ok(lua.eval('BOXES[#BOXES]')['g'] == 200, '離れれば、緑')

# 天井(屋根): はじめは壁の高さ・足場(段ボールの床)の上に
lua = fresh(LIST_FLOORS, PRE + '; ' + D06, FLAT)
start(lua, 'cardroof', ray='x = 1.0, y = 1.0, z = 0.0')
g = ghosts(lua)
ok(len(g) == 1 and abs(g[0]['z'] - (0.0 + 2.1 + 0.01)) < 1e-6, f'天井(屋根)は、はじめ、狙った点から 2.1 m 上(壁の高さ)に出る: z = {g[0]["z"]}')
ok(lua.eval('BOXES[#BOXES]')['g'] == 200, '床 1 枚の家(0.5 マス)の屋根は、柱が無くても緑')
ok('off' in lua.eval('TEXTUI[#TEXTUI]'), '天井も、吸い付きは切')
lua.execute("RAY = { hit = true, x = 8.0, y = 8.0, z = 0.0 }; POS[1] = { x = 8.0, y = 8.0, z = 1.0 }")
lua.execute('T.step(3)')
ok(lua.eval('BOXES[#BOXES]')['g'] == 60 and LOCALE_EN['build_outside'] in lua.eval('TEXTUI[#TEXTUI]'), '足場から遠い所は、赤(範囲の外)')
lua.execute('PRESSED[177] = true')
lua.execute('T.step(4)')

# 木の壁は、柱が要る(格子の柱が無い)。床が 3 枚(2 マス)になると、段ボールの壁も、柱が要る
LIST_3 = """{ mine = 7, pieces = {}, objects = {
  { id = 1, base = 7, kind = 'cardfloor', x = 1.0, y = 1.0, z = 0.04, rz = 0.0, v = 1, z0 = 0.0 },
  { id = 2, base = 7, kind = 'cardfloor', x = 2.0, y = 1.0, z = 0.04, rz = 0.0, v = 1, z0 = 0.0 },
  { id = 3, base = 7, kind = 'cardfloor', x = 3.0, y = 1.0, z = 0.04, rz = 0.0, v = 1, z0 = 0.0 },
} }"""
lua = fresh(LIST_FLOORS, PRE + '; ' + D06, FLAT)
start(lua, 'board', ray='x = 1.0, y = 1.0, z = 0.15')
ok(lua.eval('BOXES[#BOXES]')['g'] == 60 and LOCALE_EN['build_wallpillar'] in lua.eval('TEXTUI[#TEXTUI]'), '木の壁は、段ボールの床だけの家でも、柱が要る(赤)')
lua.execute('PRESSED[177] = true')
lua.execute('T.step(4)')
start(lua, 'card', ray='x = 1.0, y = 1.0, z = 0.15')
ok(lua.eval('BOXES[#BOXES]')['g'] == 200, '段ボールの壁は、1 マス以下の家なら、柱が要らない(緑)')
lua.execute('PRESSED[177] = true')
lua.execute('T.step(4)')
lua = fresh(LIST_3, PRE + '; ' + D06, FLAT)
start(lua, 'card', ray='x = 1.0, y = 1.0, z = 0.15')
ok(lua.eval('BOXES[#BOXES]')['g'] == 60 and LOCALE_EN['build_wallpillar'] in lua.eval('TEXTUI[#TEXTUI]'), '段ボールの床 3 枚(2 マスぶん)になると、段ボールの壁も、柱が要る(赤)')
lua.execute('PRESSED[177] = true')
lua.execute('T.step(4)')
start(lua, 'cardroof', ray='x = 1.0, y = 1.0, z = 0.0')
ok(lua.eval('BOXES[#BOXES]')['g'] == 60, '屋根も、同じ(赤)')
lua.execute('PRESSED[177] = true')
lua.execute('T.step(4)')
start(lua, 'cardfloor', ray='x = 1.0, y = 1.0, z = 0.0')
ok(lua.eval('BOXES[#BOXES]')['g'] == 200, '床は、足場なので、柱は要らない(緑)')

# ---- 11. 見えないマスに、柱を立てられる(段ボールの床だけの家)-------------------------------------------------------------------------
lua = fresh(LIST_FLOORS, PRE + '; ' + D06, FLAT)
lua.execute("RAY = { hit = true, x = 2.0, y = 2.0, z = 0.0 }; NET['scrap_shelter:client:build:start']('pillar')")
lua.execute('T.step(4)')
ok(lua.eval('ScrapBuild.inBuild()') is True, '段ボールの床だけの家でも、柱の建築モードに入れる(「最初の床から」と断られない)')
boxes = [lua.eval(f'BOXES[{i}]') for i in range(1, int(lua.eval('#BOXES')) + 1)]
ok(any(b['r'] == 220 and b['x1'] == 0.0 and b['x2'] == 2.0 and b['y1'] == 0.0 and b['y2'] == 2.0 for b in boxes), '見えないマス (0, 0) が、うすい白い枠で見える')
last = boxes[-1]
ok((last['r'], last['g'], last['b']) == (70, 200, 90), f'マスの角 (2, 2)(= 格子点 (1, 1))に、柱を置ける: 緑: {dict(last.items())}')
lua.execute("REPLIES['scrap_shelter:build:place'] = { ok = true, piece = { id = 60, base = 7, kind = 'pillar', gx = 1, gy = 1, dir = 0, lvl = 0, state = 0, z0 = 0.0 }, left = 4 }; PRESSED[38] = true")
lua.execute('T.step(4)')
pc = calls(lua, 'scrap_shelter:build:place')
ok(len(pc) == 1 and [pc[0]['args'][i] for i in range(1, 4)] == ['pillar', 1, 1], f'サーバーに、柱の位置を送る: {[pc[0]["args"][i] for i in range(1, 7)] if pc else None}')
lua.execute("RAY = { hit = true, x = 12.0, y = 12.0, z = 0.0 }; POS[1] = { x = 12.0, y = 12.0, z = 1.0 }")
lua.execute('T.step(3)')
ok(lua.eval('BOXES[#BOXES]')['g'] == 60, '見えないマスから離れた角は、赤')
lua.execute('PRESSED[177] = true')
lua.execute('T.step(4)')
lua = fresh(LIST_FLOORS, PRE + '; ' + D06, FLAT)
lua.execute("RAY = { hit = true, x = 1.0, y = 1.0, z = 0.0 }; NET['scrap_shelter:client:build:start']('floor')")
lua.execute('T.step(4)')
ok(lua.eval('BOXES[#BOXES]')['g'] == 200, '見えないマス自身にも、パレットの床を置ける(緑)')

# ---- 12. 段ボールの床だけの家で、ドア・天井・床も、置ける(見えないマス)------------------------------------------------------------
LIST_VD = """{ mine = 7, pieces = {
  { id = 4, base = 7, kind = 'pillar', gx = 0, gy = 0, dir = 0, lvl = 0, state = 0, z0 = 0.0 },
  { id = 5, base = 7, kind = 'pillar', gx = 1, gy = 0, dir = 0, lvl = 0, state = 0, z0 = 0.0 },
  { id = 6, base = 7, kind = 'ceiling', gx = 0, gy = 0, dir = 0, lvl = 0, state = 0, z0 = 0.0 },
}, objects = {
  { id = 1, base = 7, kind = 'cardfloor', x = 1.0, y = 1.0, z = 0.04, rz = 0.0, v = 1, z0 = 0.0 },
} }"""
for kind, ray, expect in (
    ('door', 'x = 1.0, y = 0.2, z = 0.0', 200),               # 南のふち(y = 0)
    ('door', 'x = 0.2, y = 1.0, z = 0.0', 200),               # 西のふち(x = 0)
    ('door', 'x = 9.0, y = 9.0, z = 0.0', 60),                # 離れたふち
    ('floor', 'x = 3.0, y = 1.0, z = 0.0', 200),              # となりのマス
    ('floor', 'x = 1.0, y = 1.0, z = 0.0', 200),              # 見えないマス自身
    ('floor', 'x = 9.0, y = 9.0, z = 0.0', 60),               # 離れたマス
    ('pillar', 'x = 2.0, y = 2.0, z = 0.0', 200),             # 角
    ('pillar', 'x = 9.0, y = 9.0, z = 0.0', 60),
    ('ceiling', 'x = 3.0, y = 1.0, z = 0.0', 60),             # となりのマスは、まだ床が無い
):
    lua = fresh(LIST_VD, PRE + '; ' + D06, FLAT)
    lua.execute(f"POS[1] = {{ x = 1.0, y = 1.0, z = 1.0 }}; RAY = {{ hit = true, {ray} }}")
    if 'x = 9.0' in ray:
        lua.execute("POS[1] = { x = 9.0, y = 9.0, z = 1.0 }")
    lua.execute(f"NET['scrap_shelter:client:build:start']('{kind}')")
    lua.execute('T.step(4)')
    boxes = [lua.eval(f'BOXES[{i}]') for i in range(1, int(lua.eval('#BOXES')) + 1)]
    ok(lua.eval('ScrapBuild.inBuild()') is True and boxes[-1]['g'] == expect, f'[{kind} / 狙い {ray}] 見えないマスだけの家: {"緑" if expect == 200 else "赤"}: {dict(boxes[-1].items()) if boxes else None}')
    lua.execute("PRESSED[177] = true")
    lua.execute('T.step(4)')

# ---- 13. 収納箱(アイテム用のスタッシュ)-----------------------------------------------------------------------------------
LIST_STASH = """{ mine = 7, pieces = {
  { id = 1, base = 7, kind = 'floor', gx = 0, gy = 0, dir = 0, lvl = 0, state = 0, z0 = 0.0 },
}, objects = {
  { id = 21, base = 7, kind = 'stash', x = 1.0, y = 1.0, z = 0.0, rz = 0.0, v = 1 },
  { id = 22, base = 8, kind = 'stash', x = 3.0, y = 1.0, z = 0.0, rz = 0.0, v = 1 },
  { id = 23, base = 7, kind = 'board', x = 1.0, y = 3.0, z = 0.0, rz = 45.0 },
} }"""
lua = fresh(LIST_STASH, PRE + "; MODEL_DIMS['prop_box_wood02a'] = { { x = -0.4, y = -0.3, z = 0.0 }, { x = 0.4, y = 0.3, z = 0.7 } }")
tgs = [lua.eval(f'TARGETS_ADDED[{i}]') for i in range(1, int(lua.eval('#TARGETS_ADDED')) + 1)]
by_model = {}
for tg_ in tgs:
    names_ = [tg_['options'][k]['name'] for k in range(1, int(len(tg_['options'])) + 1)]
    by_model[tg_['list']] = names_
stash_objs = [o for o in objs(lua) if o['model'] == 'prop_box_wood02a']
ok(len(stash_objs) == 2, f'収納箱が、物として出る: {len(stash_objs)}')
mine_ent = [o for o in stash_objs if o['x'] == 1.0][0]
other_ent = [o for o in stash_objs if o['x'] == 3.0][0]
ok(by_model[mine_ent['id']] == ['scrap_shelter_stash_open', 'scrap_shelter_object_dismantle'], f'収納箱には、「収納を開ける」と「解体」の選択肢が付く: {by_model[mine_ent["id"]]}')
board_ent = [o for o in objs(lua) if o['model'] == 'prop_fncwood_16a'][0]
ok(by_model[board_ent['id']] == ['scrap_shelter_object_dismantle'], '壁には、「収納を開ける」は付かない')
opt_of = lambda ent, name: [tg_['options'][k] for tg_ in tgs if tg_['list'] == ent['id'] for k in range(1, int(len(tg_['options'])) + 1) if tg_['options'][k]['name'] == name][0]
ok(opt_of(mine_ent, 'scrap_shelter_stash_open')['canInteract']() is True and opt_of(other_ent, 'scrap_shelter_stash_open')['canInteract']() is False, '自分の収納箱だけ、開ける選択肢が出る(ほかの人の箱には、出ない)')
lua.execute("REPLIES['scrap_shelter:objects:openStash'] = { ok = true }")
opt_of(mine_ent, 'scrap_shelter_stash_open')['onSelect']()
oc = calls(lua, 'scrap_shelter:objects:openStash')
ok(len(oc) == 1 and oc[0]['args'][1] == 21 and len(NOTIFIED_ALL(lua)) == 0, '選ぶと、サーバーに、箱の番号を送る(開くのは、サーバー。成功したら、通知は出さない)')
lua.execute("REPLIES['scrap_shelter:objects:openStash'] = { ok = false, reason = 'far' }")
opt_of(mine_ent, 'scrap_shelter_stash_open')['onSelect']()
ok(note(lua) == (LOCALE_EN['build_far'], 'error'), f'断られたら、理由を出す: {note(lua)}')
lua.execute("ScrapBuild.asleep = true")
ok(opt_of(mine_ent, 'scrap_shelter_stash_open')['canInteract']() is False, '寝ている間は、開けられない')
lua.execute("ScrapBuild.asleep = false")

# 置くモード: 吸い付かない(G で入れられる)・底が面に着く・柱は要らない(柱の規則の設定でも)
lua = fresh(LIST, PRE + "; MODEL_DIMS['prop_box_wood02a'] = { { x = -0.4, y = -0.3, z = 0.0 }, { x = 0.4, y = 0.3, z = 0.7 } }", FIXED + "; Config.Build.WallsNeedPillars = true; Config.Build.PillarlessCells = 0")
lua.execute("REPLIES['scrap_shelter:objects:place'] = { ok = true, object = { id = 31, base = 7, kind = 'stash', x = 1.0, y = 1.0, z = 0.0, rz = 0.0, v = 1 }, left = 3 }")
start(lua, 'stash', 'x = 1.0, y = 1.0, z = 0.15')
g = ghosts(lua)
ok(lua.eval('ScrapBuild.freeActive') is True and len(g) == 1 and g[0]['model'] == 'prop_box_wood02a', f'収納箱の置くモードに入る: {[o["model"] for o in g]}')
ok(abs(g[0]['z'] - 0.15) < 1e-9, f'箱の底が、狙った面(z 0.15)に着く: {g[0]["z"]}')
ok(LOCALE_EN['free_snap_off'] in lua.eval('TEXTUI[#TEXTUI]'), '収納箱は、はじめは、吸い付かない(G で入れられる)')
lua.execute('PRESSED[38] = true')
lua.execute('T.step(4)')
pa = place_args(lua)
ok(pa is not None and pa[0] == 'stash', f'柱が無くても(柱の規則が入っていても)、置ける: {pa}')
lua.execute("PRESSED[177] = true")
lua.execute('T.step(4)')

print(f'{COUNT[0] - len(FAILS)} OK / {len(FAILS)} NG')
sys.exit(1 if FAILS else 0)
