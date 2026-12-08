"""scrap_shelter の「建てる」のクライアント側(client/build.lua)を、ゲームの関数・ox_target・ox_lib の偽物(モック)で、1 フレームずつ動かして試験する。
確かめること: 部品の物の出し入れ(近づく・離れる)・サーバーからの知らせ・建築モード(狙い → 半透明 → 緑/赤 → 置く・やめる)・解体・ドア・後片付け。
ゲームでの見え方・操作感・当たり判定は、ここでは確かめられない(実機で)。

使い方(lupa が入った Python で):
    python -X utf8 tools/test/test_client_build.py <リソースのフォルダ>
"""
import json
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
GAME_TIME, T.dt = 0, 0                                                  -- 時計: step() 1 回で、T.dt ミリ秒進む(既定 0 = 時間は進まない)
function GetGameTimer() return GAME_TIME end
function T.step(n)
    for _ = 1, n or 1 do
        GAME_TIME = GAME_TIME + T.dt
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
PED_MOVES, PED_HEADING, PED_NOOFFSET = {}, nil, {}
function SetEntityHeading(e, h) if OBJ[e] then OBJ[e].h = h else PED_HEADING = h end end
function SetEntityCoords(e, x, y, z) PED_MOVES[#PED_MOVES + 1] = { x = x, y = y, z = z } end
PED_FROZEN = false
function FreezeEntityPosition(e, f) if OBJ[e] then OBJ[e].frozen = f else PED_FROZEN = f end end
function SetEntityCollision(e, a) OBJ[e].collision = a end
function SetEntityAlpha(e, a) OBJ[e].alpha = a end
function SetEntityCoordsNoOffset(e, x, y, z) if OBJ[e] then OBJ[e].x, OBJ[e].y, OBJ[e].z = x, y, z else PED_NOOFFSET[#PED_NOOFFSET + 1] = { x = x, y = y, z = z } end end
function DoesEntityExist(e) return OBJ[e] ~= nil end
function DeleteEntity(e) OBJ[e] = nil end
function GetEntityCoords(e) if e == 1 then return POS[1] end local o = OBJ[e] return { x = o.x, y = o.y, z = o.z } end
function IsEntityDead() return DEAD end
function GetGameplayCamRot() return { x = 0.0, y = 0.0, z = CAM_YAW } end
function IsPedInAnyVehicle() return IN_VEHICLE end
PED_SPEED, PED_HEAD = 0.0, 0.0
function GetEntitySpeed() return PED_SPEED end
function GetEntityHeading(e) if OBJ[e] then return OBJ[e].h end return PED_HEAD end
ANIM_PLAYED, ANIM_CLEARED, ANIM_DOES_PLAY = {}, 0, true
function TaskPlayAnim(ped, dict, clip) ANIM_PLAYED[#ANIM_PLAYED + 1] = { dict = dict, clip = clip } end
function IsEntityPlayingAnim() return ANIM_DOES_PLAY end
function ClearPedTasks() ANIM_CLEARED = ANIM_CLEARED + 1 end

function DrawBox(x1, y1, z1, x2, y2, z2, r, g, b, a) BOXES[#BOXES + 1] = { x1 = x1, y1 = y1, z1 = z1, x2 = x2, y2 = y2, z2 = z2, r = r, g = g, b = b } end
function DisableControlAction() DISABLED = DISABLED + 1 end
PRESSED_HELD = false
HELD, ANIM_SPEEDS = {}, {}
function IsDisabledControlPressed(_, key) return HELD[key] == true end
function IsDisabledControlJustPressed(_, key) if PRESSED[key] then PRESSED[key] = nil return true end return false end
function GetFrameTime() return 0.05 end
function SetEntityAnimSpeed(_, _, _, sp) ANIM_SPEEDS[#ANIM_SPEEDS + 1] = sp end
function IsControlJustPressed(_, key) if PRESSED[key] then PRESSED[key] = nil return true end return false end
function IsControlPressed(_, key) return PRESSED_HELD == true end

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


def fresh(reply_list=None, pre=None, post=None):
    lua = LuaRuntime(unpack_returned_tuples=True, encoding='utf-8')
    g = lua.globals()
    g.LOCALE_EN = lua.table_from(LOCALE_EN)
    g.py_read = lambda rel: (ROOT / rel).read_text(encoding='utf-8')
    lua.execute(PRELUDE)

    if pre:
        lua.execute(pre)             # 模型の寸法など、起動の前に決めておきたいこと
    lua.execute("T.load('config.lua'); T.load('shared/key.lua'); T.load('shared/grid.lua')")
    lua.execute("Config.Build.DoorPush.Enabled = false")        # ふつうの試験では、自動の開け閉め・登り降りは切る(自動の試験は、別にある)
    lua.execute("Config.Build.DoorSwingTime = 0")        # ふつうの試験では、ドアは、すぐ動く(ゆっくり動く試験は、別にある)

    lua.execute("Config.Build.Pieces.floor_card = { shape = 'floor', item = 'shelter_floor_card', label = 'piece_floor_card', parts = { { model = 'prop_rub_cardpile_06', x = 0.055, y = -0.23, z = 0.0 }, { model = 'prop_rub_cardpile_06', x = 0.055, y = 0.29, z = 0.025 } } }")      # 材質違いの床の仕組みの試験用(実際の段ボールの床は、自由に置く物)

    if post:
        lua.execute(post)            # 設定を、読み込んだあとで、書き換えたいこと

    lua.execute("REPLIES['scrap_shelter:build:list'] = " + (reply_list or "{ pieces = {}, mine = nil }"))
    lua.execute("T.load('client/build.lua')")
    lua.execute('T.step(2)')           # 起動の同期(Wait(1500) のあと)と、近くの部品を出す処理が走る
    return lua


def objs(lua):
    out = lua.eval('T.objects()')
    return [out[i] for i in range(1, len(out) + 1)]


def note(lua):
    n = int(lua.eval('#NOTIFIED'))
    return (lua.eval(f'NOTIFIED[{n}].description'), lua.eval(f'NOTIFIED[{n}].type')) if n else (None, None)


def NOTIFIED_ALL(lua):
    return [lua.eval(f'NOTIFIED[{i}]') for i in range(1, int(lua.eval('#NOTIFIED')) + 1)]


def calls(lua, name=None):
    out = []
    for i in range(1, int(lua.eval('#CALLS')) + 1):
        c = lua.eval(f'CALLS[{i}]')
        if name is None or c['name'] == name:
            out.append(c)
    return out


# 部品の一覧(サーバーの返事の形)
LIST = """{ mine = 7, pieces = {
  { id = 1, base = 7, kind = 'floor', gx = 0, gy = 0, dir = 0, state = 0, z0 = 0.0 },
  { id = 2, base = 7, kind = 'wall', gx = 0, gy = 0, dir = 0, state = 0, z0 = 0.0 },
  { id = 3, base = 7, kind = 'door', gx = 0, gy = 0, dir = 1, state = 0, z0 = 0.0 },
  { id = 4, base = 8, kind = 'floor', gx = 200, gy = 200, dir = 0, state = 0, z0 = 0.0 },
} }"""
LIST_P = LIST[:LIST.rindex('} }')] + (
    "  { id = 40, base = 7, kind = 'pillar', gx = 0, gy = 0, dir = 0, lvl = 0, state = 0, z0 = 0.0 },\n"
    "  { id = 41, base = 7, kind = 'pillar', gx = 1, gy = 1, dir = 0, lvl = 0, state = 0, z0 = 0.0 },\n"
    "} }")

# ---- 1. 起動の同期・近い部品だけ出す ------------------------------------------------------------------------------------
lua = fresh(LIST)
os_ = objs(lua)
ok(len(os_) == 2 + 1 + 2, f'近い部品の物だけ出る: 床 2 + 壁 1 + ドア(扉の板 2 枚)2 = 5 / 遠い部品(約 400 m)は出ない: {len(os_)}')
ok(all(o['collision'] is True for o in os_), '部品の物は、当たり判定あり')
ok(len(calls(lua, 'scrap_shelter:build:list')) == 1, '起動で、サーバーから一覧をもらう')
# 位置: Grid.partWorld と同じ
floor_cfg = lua.eval('Config.Build.Pieces.floor.parts')
x, y, z, h = lua.eval("Grid.partWorld({ kind = 'floor', gx = 0, gy = 0, dir = 0 }, Config.Build.Pieces.floor.parts[1], 0.0, 2.0, false)")
first = os_[0]
ok(first['model'] == 'prop_pallet_01a' and abs(first['x'] - x) < 1e-6 and abs(first['y'] - y) < 1e-6 and abs(first['z'] - z) < 1e-6, f'床の物の位置: ({first["x"]:.3f}, {first["y"]:.3f}, {first["z"]:.3f})')
wall = [o for o in os_ if o['model'] == 'prop_fncwood_16a'][0]
ok(abs(wall['y'] - 0.0) < 0.01 and abs(wall['x'] - 0.99) < 0.02 and abs(wall['h']) < 1e-9, f'壁(dir 0): ふち y = 0 の線、x = 1 の中心に立つ: ({wall["x"]:.2f}, {wall["y"]:.2f})')
leaf_objs = [o for o in os_ if o['model'] == 'prop_rub_planks_03']
ok(len(leaf_objs) == 2 and all(abs(o['h'] - 90.0) < 1e-9 for o in leaf_objs), 'ドア(dir 1): 扉の板 2 枚。閉じているときは、ふちの向き(90 度)')

# ox_target: 部品ごとに、物のリストと選択肢
added = lua.eval('TARGETS_ADDED')
ok(int(lua.eval('#TARGETS_ADDED')) == 3, f'部品ごと(床・壁・ドア)に、ox_target の選択肢を付ける: {lua.eval("#TARGETS_ADDED")}')
door_t = added[3]
names = sorted(door_t['options'][i]['name'] for i in range(1, 4))
ok(names == ['scrap_shelter_dismantle', 'scrap_shelter_door_close', 'scrap_shelter_door_open'], f'ドアの選択肢: {names}')
ok(len(list(door_t['list'].values())) == 2, 'ドアの選択肢は、扉の板 2 枚の両方に付く(どちらを狙っても使える)')

# ---- 2. 近づく・離れる ------------------------------------------------------------------------------------------------------
lua.execute("POS[1] = { x = 400.0, y = 400.0, z = 1.0 }")
lua.execute('T.step(1)')
ok(len([o for o in objs(lua)]) == 2, '遠くの部品に近づくと、その物が出る(床 2)')
lua.execute("POS[1] = { x = 1.0, y = 1.0, z = 1.0 }")
lua.execute('T.step(1)')
ok(len(objs(lua)) == 5, '戻ると、近くの部品がまた出て、遠くの物が消える')
ok(int(lua.eval('#TARGETS_REMOVED')) >= 2, '消すときは、ox_target の選択肢も外す')
# 出す距離(120 m)と、消す距離(150 m)の間は、そのまま(行ったり来たりでちらつかない)
lua.execute("POS[1] = { x = 135.0, y = 1.0, z = 1.0 }")
lua.execute('T.step(1)')
ok(len(objs(lua)) == 5, '120〜150 m の間は、出したまま(ちらつかない)')

# ---- 3. サーバーからの知らせ -------------------------------------------------------------------------------------------------
lua = fresh(LIST)
lua.execute("NET['scrap_shelter:client:build:add']({ id = 10, base = 7, kind = 'ceiling', gx = 0, gy = 0, dir = 0, state = 0, z0 = 0.0 })")
ok(len(objs(lua)) == 7, '部品が増えたと知らされたら、近ければ、すぐ出す(天井 = パレット 2 枚)')
lua.execute("NET['scrap_shelter:client:build:remove'](10)")
ok(len(objs(lua)) == 5, '部品が外されたと知らされたら、その物を消す')
lua.execute("NET['scrap_shelter:client:build:add']({ id = 11, base = 9, kind = 'floor', gx = 300, gy = 300, dir = 0, state = 0, z0 = 0.0 })")
ok(len(objs(lua)) == 5, '遠くの部品が増えても、出さない')
def leaves(lua):
    """扉の板 2 枚を、x 座標の小さい順(= 左の扉・右の扉。dir 1 のドアは、y 方向に並ぶので y の小さい順)に"""
    return sorted([o for o in objs(lua) if o['model'] == 'prop_rub_planks_03'], key=lambda o: (o['x'], o['y']))


before = [(o['x'], o['y'], o['h']) for o in leaves(lua)]
lua.execute("NET['scrap_shelter:client:build:door'](3, 1)")
after = leaves(lua)
ok(len(after) == 2, '扉の板は、開いても 2 枚')
ok(sorted(round(o['h'], 6) for o in after) == [0.0, 180.0], f'ドアが開いたと知らされたら、左は -90 度・右は +90 度 回る(閉じていた 90 度から): {[o["h"] for o in after]}')
moved = [(o['x'], o['y']) for o in after]
ok(all(abs(m[0] - b[0]) + abs(m[1] - b[1]) > 0.4 for m, b in zip(sorted(moved), sorted(before))), f'扉の板は、蝶番を軸に回るので、位置も動く: {sorted((round(b[0], 2), round(b[1], 2)) for b in before)} → {sorted((round(m[0], 2), round(m[1], 2)) for m in moved)}')
exp = []
for i in (1, 2):
    hx, hy, _, hh = lua.eval(f"Grid.partWorld({{ kind = 'door', gx = 0, gy = 0, dir = 1 }}, Config.Build.Pieces.door.parts[{i}], 0.0, 2.0, true)")
    exp.append((round(hx, 6), round(hy, 6), round(hh, 6)))
ok(sorted((round(o['x'], 6), round(o['y'], 6), round(o['h'], 6)) for o in after) == sorted(exp), '開いた位置・向きは、Grid.partWorld の計算と同じ')
lua.execute("NET['scrap_shelter:client:build:door'](3, 0)")
back = sorted((round(o['x'], 6), round(o['y'], 6), round(o['h'], 6)) for o in leaves(lua))
ok(back == sorted((round(b[0], 6), round(b[1], 6), round(b[2], 6)) for b in before), '閉じたと知らされたら、扉の板は、元の位置と向きに戻る')

# ふつうのドアのように、ゆっくり回る(0.7 秒)。途中で逆に動かしても、いまの角度から、なめらかに戻る
lua = fresh(LIST, post="Config.Build.DoorSwingTime = 700")
lua.execute('T.dt = 100')
closed = [(round(o['x'], 6), round(o['y'], 6), round(o['h'], 6)) for o in leaves(lua)]
lua.execute("NET['scrap_shelter:client:build:door'](3, 1)")
ok([(round(o['x'], 6), round(o['y'], 6), round(o['h'], 6)) for o in leaves(lua)] == closed, 'ゆっくり開くドアは、知らせを受けた瞬間には、まだ動いていない(次の 1 コマから)')
lua.execute('T.step(2)')                      # 1 コマ目は、動き出す時刻を決めるだけ
h1 = [o['h'] for o in leaves(lua)]
ok(all(0.0 < h < 180.0 and abs(h - 90.0) > 0.5 for h in h1), f'開き始め: 扉の向きは、閉じた角度と開いた角度の間: {h1}')
lua.execute('T.step(3)')
h2 = [o['h'] for o in leaves(lua)]
ok(all(abs(b - 90.0) > abs(a - 90.0) for a, b in zip(h1, h2)), f'時間がたつほど、大きく開く: {h1} → {h2}')
lua.execute("NET['scrap_shelter:client:build:door'](3, 0)")
lua.execute('T.step(2)')
h3 = [o['h'] for o in leaves(lua)]
ok(all(abs(c - 90.0) < abs(b - 90.0) for b, c in zip(h2, h3)), f'途中で閉じると、いまの角度から、閉じる方へ戻る: {h2} → {h3}')
lua.execute('T.step(12)')
ok(sorted((round(o['x'], 6), round(o['y'], 6), round(o['h'], 6)) for o in leaves(lua)) == sorted(closed), '閉じ終わると、元の位置と向きに、ぴったり戻る')
lua.execute("NET['scrap_shelter:client:build:door'](3, 1)")
lua.execute('T.step(12)')
ok(sorted((round(o['x'], 6), round(o['y'], 6), round(o['h'], 6)) for o in leaves(lua)) == sorted(exp), '開き終わると、Grid.partWorld の開いた位置・向きと、ぴったり同じ')
# 開いている途中で、遠くへ行って(物が消えて)戻ると、ドアの状態(開いている)から出し直す
lua.execute("NET['scrap_shelter:client:build:door'](3, 0)")
lua.execute('T.step(2)')
lua.execute("POS[1] = { x = 500.0, y = 1.0, z = 1.0 }")
lua.execute('T.step(3)')
ok(len(leaves(lua)) == 0, '遠くへ行くと、動いている途中のドアも消える(エラーにならない)')
lua.execute("POS[1] = { x = 1.0, y = 1.0, z = 1.0 }")
lua.execute('T.step(3)')
ok(sorted((round(o['x'], 6), round(o['y'], 6), round(o['h'], 6)) for o in leaves(lua)) == sorted(closed), '戻ると、ドアの状態(閉じている)から、出し直す')

# 押して開ける(ふつうの家のドアのように、ぶつかると開く)。人がいる側と反対へ開く = どちらからでも開く。近づくだけでは開かない。離れると閉まる
DOOR_PUSH = "Config.Build.DoorPush.Enabled = true"
lua = fresh(LIST, post=DOOR_PUSH)
ax, ay = lua.eval("Grid.anchor('door', 0, 0, 1, 2.0)")[:2]           # dir 1 = x = 0 の線(南北に延びる)。開く側(state 1)は、+x の側
tg = [lua.eval(f'TARGETS_ADDED[{i}]') for i in range(1, int(lua.eval('#TARGETS_ADDED')) + 1)]
names = [tg_['options'][k]['name'] for tg_ in tg for k in range(1, int(len(tg_['options'])) + 1)]
ok('scrap_shelter_door_open' not in names and 'scrap_shelter_door_close' not in names and 'scrap_shelter_dismantle' in names, '押して開けるときは、ドアの「開ける・閉める」の ALT の選択肢を出さない(解体は残る)')
lua.execute("REPLIES['scrap_shelter:build:door'] = function(id, want) return { ok = true, state = want } end; T.dt = 100")


def stand(x, y, z=1.0, heading=0.0, w=False):
    lua.execute(f"POS[1] = {{ x = {x}, y = {y}, z = {z} }}; PED_HEAD = {heading}; PRESSED_HELD = {'true' if w else 'false'}")


def door_calls():
    return [(c['args'][1], c['args'][2]) for c in calls(lua, 'scrap_shelter:build:door')]


# ドアの線は x = 0(dir 1)。+x 側が「開く側」(state 1 の扉が出ていく側)。ped の向き: 90 度 = -x を向く・270 度 = +x を向く(前 = (-sin h, cos h))
stand(ax + 0.5, ay, heading=90.0)
lua.execute('T.step(10)')
ok(door_calls() == [], '近づいて、前進キーを押さずに立っているだけでは、開かない(勝手には開かない)')
stand(ax + 0.5, ay, heading=90.0, w=True)
lua.execute('T.step(2)')
ok(door_calls() == [], '押し始めの一瞬では、まだ開かない(150 ミリ秒、押し続けて、ぶつかったとき)')
lua.execute('T.step(4)')
ok(door_calls() == [(3, 2)], f'+x 側から、ドアに向かって(-x へ)前進キーを押し続けると、反対(-x 側)へ開く(state 2): {door_calls()}')
ok(sorted(round(o['h'], 6) for o in leaves(lua)) != [90.0, 90.0], 'サーバーが許したら、ドアが開く')
exp2 = []
for i in (1, 2):
    hx, hy, _, hh = lua.eval(f"Grid.partWorld({{ kind = 'door', gx = 0, gy = 0, dir = 1 }}, Config.Build.Pieces.door.parts[{i}], 0.0, 2.0, -1.0)")
    exp2.append((round(hx, 6), round(hy, 6), round(hh, 6)))
ok(sorted((round(o['x'], 6), round(o['y'], 6), round(o['h'], 6)) for o in leaves(lua)) == sorted(exp2), '反対へ開いた位置は、Grid.partWorld(開き具合 -1)と同じ')
lua.execute('T.step(30)')
ok(len(door_calls()) == 1, '開いている間は、何度も頼まない')
stand(ax + 4.0, ay, heading=90.0)
lua.execute('T.step(20)')
ok(door_calls() == [(3, 2)] and sorted(round(o['h'], 6) for o in leaves(lua)) != [90.0, 90.0], '離れても、クライアントは閉めない(閉めるのは、サーバー。DoorCloseDelay)')
lua.execute("NET['scrap_shelter:client:build:door'](3, 0)")
ok(sorted(round(o['h'], 6) for o in leaves(lua)) == [90.0, 90.0], 'サーバーが「閉まった」と知らせると、ドアが閉まる')
# 反対側(-x 側)から押す → +x 側へ開く(state 1)
stand(ax - 0.5, ay, heading=270.0, w=True)
lua.execute('T.step(8)')
ok(door_calls() == [(3, 2), (3, 1)], f'-x 側から押すと、反対(+x 側)へ開く(state 1)= どちらからでも開く: {door_calls()}')
exp1 = []
for i in (1, 2):
    hx, hy, _, hh = lua.eval(f"Grid.partWorld({{ kind = 'door', gx = 0, gy = 0, dir = 1 }}, Config.Build.Pieces.door.parts[{i}], 0.0, 2.0, 1.0)")
    exp1.append((round(hx, 6), round(hy, 6), round(hh, 6)))
ok(sorted((round(o['x'], 6), round(o['y'], 6), round(o['h'], 6)) for o in leaves(lua)) == sorted(exp1), '+x 側へ開いた位置は、Grid.partWorld(開き具合 1)と同じ')
# 別の向き・側面からは、開かない
lua.execute("REPLIES['scrap_shelter:build:door'] = function(id, want) return { ok = true, state = want } end")
stand(ax + 4.0, ay)
lua.execute('T.step(10)')
n = len(door_calls())
stand(ax + 0.5, ay, heading=0.0, w=True)           # ドアの線に平行(+y を向く)に歩いて、すれ違うだけ
lua.execute('T.step(10)')
ok(len(door_calls()) == n, 'ドアの線に平行に歩く(すれ違う)だけでは、開かない')
stand(ax + 0.5, ay, heading=270.0, w=True)           # +x 側にいて、+x のほう(ドアから遠ざかる向き)へ前進
lua.execute('T.step(10)')
ok(len(door_calls()) == n, 'ドアから遠ざかる向きに進んでも、開かない')
stand(ax + 0.5, ay + 1.6, heading=90.0, w=True)       # ドアの幅(±1 m)の外
lua.execute('T.step(10)')
ok(len(door_calls()) == n, 'ドアの幅の外(横にそれた所)で押しても、開かない')
stand(ax + 0.5, ay, z=6.0, heading=90.0, w=True)      # 別の階
lua.execute('T.step(10)')
ok(len(door_calls()) == n, '別の階(足元の高さが違う)では、開かない')
# 断られても、通知は出さない。頼み直しは、間をあける
lua.execute("REPLIES['scrap_shelter:build:door'] = { ok = false, reason = 'busy' }")
lua.execute("POS[1] = { x = %f, y = %f, z = 1.0 }; PED_HEAD = 270.0" % (ax - 0.5, ay))
lua.execute('T.step(40)')
ok(len(door_calls()) - n <= 4 and len(NOTIFIED_ALL(lua)) == 0, f'断られても、通知は出さず、頼み直しは間をあける(1.2 秒に 1 回まで): {len(door_calls()) - n} 回')
# ほかの人のドア: 開けない・「持ち主だけ」と知らせる(5 秒に 1 回まで)
lua = fresh(LIST.replace('mine = 7', 'mine = 99'), post=DOOR_PUSH)
lua.execute("REPLIES['scrap_shelter:build:door'] = function(id, want) return { ok = true, state = want } end; T.dt = 100")
stand(ax + 0.5, ay, heading=90.0, w=True)
lua.execute('T.step(30)')
ok(door_calls() == [], 'ほかの人のドアは、押しても開けない(サーバーに頼まない)')
ok([n_['description'] for n_ in NOTIFIED_ALL(lua)] == [LOCALE_EN['door_locked']], f'「持ち主だけ」と知らせる(5 秒に 1 回): {[n_["description"] for n_ in NOTIFIED_ALL(lua)]}')
lua.execute('T.step(60)')
ok(len(NOTIFIED_ALL(lua)) == 2, '5 秒たてば、また知らせる')
# 設定で切ったとき
lua = fresh(LIST)
lua.execute("REPLIES['scrap_shelter:build:door'] = function(id, want) return { ok = true, state = want } end; T.dt = 100")
stand(ax + 0.5, ay, heading=90.0, w=True)
lua.execute('T.step(20)')
ok(door_calls() == [], '設定で DoorPush.Enabled = false なら、押しても開かない(ALT の選択に戻る)')
lua.execute("T.dt = 0")

# 材質の違い(段ボールの床・段ボールの壁)
lua = fresh(LIST)
n0 = len(objs(lua))
lua.execute("NET['scrap_shelter:client:build:add']({ id = 30, base = 7, kind = 'floor_card', gx = 1, gy = 0, dir = 0, state = 0, z0 = 0.0 })")
sheets = [o for o in objs(lua) if o['model'] == 'prop_rub_cardpile_06']
ok(len(objs(lua)) == n0 + 2 and len(sheets) == 2, '段ボールの床: 平らな段ボール 2 枚が出る')
lua.execute("NET['scrap_shelter:client:build:add']({ id = 31, base = 7, kind = 'wall_card', gx = 1, gy = 0, dir = 1, state = 0, z0 = 0.0 })")
boxes = [o for o in objs(lua) if o['model'] == 'prop_cardbordbox_04a']
ok(len(boxes) == 6 and sorted({round(b['z'], 1) for b in boxes}) == [0.0, 0.7, 1.4], f'段ボールの壁: 箱 6 つが、3 段に積まれて出る: {sorted({round(b["z"], 2) for b in boxes})}')
ok(all(abs(b['h'] - 90.0) < 1e-9 or abs(b['h'] - 270.0) < 1e-9 for b in boxes), '段ボールの壁(dir 1): 箱は、ふちの向き(90 度)に合わせる(段ごとに 180 度反転)')
lua.execute("NET['scrap_shelter:client:build:remove'](31)")
ok(len([o for o in objs(lua) if o['model'] == 'prop_cardbordbox_04a']) == 0, '段ボールの壁を外すと、箱が全部消える')

# 家が無くても、段ボールの床から始められる(形が床)。段ボールの壁は、家が無いと始められない
lua = fresh()
lua.execute("RAY = { hit = true, x = 3.0, y = 3.0, z = 0.0 }; REPLIES['scrap_shelter:build:place'] = { ok = true, piece = { id = 1, base = 5, kind = 'floor_card', gx = 1, gy = 1, dir = 0, state = 0, z0 = 0.0 }, left = 3 }")
lua.execute("NET['scrap_shelter:client:build:start']('floor_card')")
lua.execute('T.step(4)')
ok(len([o for o in objs(lua) if o['alpha'] is not None]) == 2, '段ボールの床: 家が無くても、建築モードに入れる(半透明の段ボールが 2 枚)')
ok(lua.eval('TEXTUI[#TEXTUI]') == 'Place Floor (cardboard)   [E] place / [Backspace] cancel', f'案内に、材質の名前が出る: {lua.eval("TEXTUI[#TEXTUI]")}')
lua.execute("PRESSED[38] = true")
lua.execute('T.step(4)')
pc = calls(lua, 'scrap_shelter:build:place')
ok(len(pc) == 1 and pc[0]['args'][1] == 'floor_card', f'置くときは、サーバーに、材質つきの種類を送る: {pc[0]["args"][1] if pc else None}')
lua.execute("PRESSED[177] = true")
lua.execute('T.step(4)')
lua = fresh()
lua.execute("NET['scrap_shelter:client:build:start']('wall_card')")
lua.execute('T.step(3)')
ok(note(lua) == ('Start with a floor', 'error'), '段ボールの壁は、床が無いと、使えない')

# ---- 4. 解体・ドアの選択肢 ----------------------------------------------------------------------------------------------------
lua = fresh(LIST)
added = lua.eval('TARGETS_ADDED')


def option(idx, name):
    opts = added[idx]['options']
    for i in range(1, len(opts) + 1):
        if opts[i]['name'] == name:
            return opts[i]


dis = option(2, 'scrap_shelter_dismantle')
ok(dis['canInteract']() is True, '自分の部品には、「解体する」が出る')
lua.execute("REPLIES['scrap_shelter:build:remove'] = { ok = true }")
dis['onSelect']()
ok(len(calls(lua, 'progress')) == 1 and calls(lua, 'progress')[0]['args'][1]['duration'] == 2500, '解体: 進行バー(2.5 秒)')
ok(calls(lua, 'scrap_shelter:build:remove')[0]['args'][1] == 2, '解体: 進行バーのあと、サーバーに、その部品の番号を送る')
ok(note(lua) == ('Taken down (the piece is destroyed)', 'success'), f'解体: 壊れたことを知らせる(アイテムは戻らない): {note(lua)}')

lua.execute("CALLS = {}; PROGRESS_RESULT = false")
dis['onSelect']()
ok(len(calls(lua, 'scrap_shelter:build:remove')) == 0, '進行バーを途中でやめたら、サーバーには送らない')
lua.execute("PROGRESS_RESULT = true; REPLIES['scrap_shelter:build:remove'] = { ok = false, reason = 'supports' }")
dis['onSelect']()
ok(note(lua) == ('Take down the pieces on top of it (walls, doors, ceiling) first', 'error'), f'断られたら、理由を知らせる: {note(lua)}')
lua.execute("REPLIES['scrap_shelter:build:remove'] = { ok = false, reason = 'full' }")
dis['onSelect']()
ok(note(lua) == ('Your inventory is full', 'error'), '持ち物がいっぱいのときの断り')
lua.execute("REPLIES['scrap_shelter:build:remove'] = nil")
dis['onSelect']()
ok(note(lua) == ('You cannot place it here', 'error'), '返事が無くても、落ちずに知らせる')

# ほかの人の部品には、選択肢が出ない
other = fresh(LIST.replace('mine = 7', 'mine = 99'))
added_o = other.eval('TARGETS_ADDED')
ok(added_o[2]['options'][1]['canInteract']() is False, '自分の家でない部品には、「解体する」が出ない')
none_mine = fresh(LIST.replace('mine = 7', 'mine = nil'))
ok(none_mine.eval('TARGETS_ADDED')[2]['options'][1]['canInteract']() is False, '家が無い人にも、出ない')

# ドア
lua = fresh(LIST)
added = lua.eval('TARGETS_ADDED')
op, cl = option(3, 'scrap_shelter_door_open'), option(3, 'scrap_shelter_door_close')
ok(op['canInteract']() is True and cl['canInteract']() is False, '閉じているドア: 「開ける」だけ出る')
lua.execute("REPLIES['scrap_shelter:build:door'] = { ok = true, state = 1 }")
op['onSelect']()
ok(calls(lua, 'scrap_shelter:build:door')[0]['args'][1] == 3, 'ドア: サーバーに、番号を送る')
ok(sorted(round(o['h'], 6) for o in objs(lua) if o['model'] == 'prop_rub_planks_03') == [0.0, 180.0], '返事が来たら、すぐ開く(知らせを待たない)')
ok(op['canInteract']() is False and cl['canInteract']() is True, '開いたドア: 「閉める」だけ出る')
lua.execute("REPLIES['scrap_shelter:build:door'] = { ok = false, reason = 'far' }")
cl['onSelect']()
ok(note(lua) == ('Too far. Get closer', 'error'), '遠いときの断り')

# ---- 5. 建築モード(最初の床)-----------------------------------------------------------------------------------------------
lua = fresh()
lua.execute("RAY = { hit = true, x = 3.0, y = 3.0, z = 0.0 }; REPLIES['scrap_shelter:build:place'] = { ok = true, piece = { id = 1, base = 5, kind = 'floor', gx = 1, gy = 1, dir = 0, state = 0, z0 = 0.0 }, left = 3 }")
lua.execute("NET['scrap_shelter:client:build:start']('floor')")
lua.execute('T.step(4)')
ghosts = [o for o in objs(lua) if o['alpha'] is not None]
ok(len(ghosts) == 2 and all(g['alpha'] == 150 and g['collision'] is False for g in ghosts), f'半透明の部品が出る(床 = 物 2 つ。当たり判定なし): {len(ghosts)}')
x, y, z, h = lua.eval("Grid.partWorld({ kind = 'floor', gx = 1, gy = 1, dir = 0 }, Config.Build.Pieces.floor.parts[1], 0.0, 2.0, false)")
ok(abs(ghosts[0]['x'] - x) < 1e-6 and abs(ghosts[0]['y'] - y) < 1e-6, f'狙った点(3, 3)のマス (1, 1) に、半透明の部品が動く: ({ghosts[0]["x"]:.2f}, {ghosts[0]["y"]:.2f})')
box = lua.eval('BOXES[#BOXES]')
ok((box['r'], box['g'], box['b']) == (70, 200, 90) and box['x1'] == 2.0 and box['x2'] == 4.0, '置けるときは、緑の枠(マス (1, 1) = x 2..4)')
ok(lua.eval('TEXTUI[#TEXTUI]') == 'Place Floor (pallets)   [E] place / [Backspace] cancel', f'操作の案内: {lua.eval("TEXTUI[#TEXTUI]")}')
ok(lua.eval('DISABLED') > 0, '建築モードの間、撃つ・殴るを止める')
ok(len(calls(lua, 'scrap_shelter:build:place')) == 0, '押すまでは、置かない')

lua.execute("PRESSED[38] = true")
lua.execute('T.step(4)')
pc = calls(lua, 'scrap_shelter:build:place')
ok(len(pc) == 1 and [pc[0]['args'][i] for i in range(1, 6)] == ['floor', 1, 1, 0, 0.0], f'E で、サーバーに、種類・マス・向き・地面の高さを送る: {[pc[0]["args"][i] for i in range(1, 6)] if pc else None}')
ok(note(lua) == ('Placed', 'success'), '置けたことを知らせる')
lua.execute("NET['scrap_shelter:client:build:add']({ id = 1, base = 5, kind = 'floor', gx = 1, gy = 1, dir = 0, state = 0, z0 = 0.0 })")
real = [o for o in objs(lua) if o['alpha'] is None]
ok(len(real) == 2, 'サーバーの知らせで、本物の部品が出る')

# 続けて、隣に置く(家ができたので、z0 は家の値。狙った高さは使わない)
lua.execute("RAY = { hit = true, x = 5.0, y = 3.0, z = 7.0 }; PRESSED[38] = true")
lua.execute('T.step(4)')
pc = calls(lua, 'scrap_shelter:build:place')
ok(len(pc) == 2 and [pc[1]['args'][i] for i in range(1, 6)] == ['floor', 2, 1, 0, 0.0], f'2 つ目は、家の地面の高さ(0.0)で送る(狙った点の高さ 7.0 は使わない): {[pc[1]["args"][i] for i in range(1, 6)] if len(pc) > 1 else None}')

# 置けない所は、赤で、押しても送らない
lua.execute("RAY = { hit = true, x = 21.0, y = 21.0, z = 0.0 }; PRESSED[38] = true")
lua.execute('T.step(4)')
box = lua.eval('BOXES[#BOXES]')
ok((box['r'], box['g'], box['b']) == (230, 60, 50), '置けない所(つながっていない・遠い)は、赤い枠')
ok(len(calls(lua, 'scrap_shelter:build:place')) == 2, '置けない所で E を押しても、送らない')
ok('\n' in lua.eval('TEXTUI[#TEXTUI]') and ('Too far' in lua.eval('TEXTUI[#TEXTUI]') or 'Build it onto' in lua.eval('TEXTUI[#TEXTUI]')), f'理由を案内に出す: {lua.eval("TEXTUI[#TEXTUI]")!r}')

# 狙いが外れたら、半透明の部品を隠す
lua.execute("RAY = { hit = false }")
lua.execute('T.step(3)')
ghosts = [o for o in objs(lua) if o['alpha'] is not None]
ok(all(g['z'] < -40 for g in ghosts), '何にも当たらない向きなら、半透明の部品を、足元の下に隠す')

# やめる
lua.execute("PRESSED[177] = true")
lua.execute('T.step(4)')
ok([o for o in objs(lua) if o['alpha'] is not None] == [], 'Backspace でやめたら、半透明の部品が消える')
ok(lua.eval('HIDE_COUNT') >= 1 and note(lua) == ('Cancelled', 'inform'), '案内が消え、やめたことを知らせる')
ok(lua.eval('DISABLED') > 0, '(確認)')

# ---- 6. 建築モード(壁・天井・ドア)-----------------------------------------------------------------------------------------
lua = fresh(LIST)
lua.execute("REPLIES['scrap_shelter:build:place'] = { ok = true, piece = { id = 20, base = 7, kind = 'wall', gx = 1, gy = 0, dir = 1, state = 0, z0 = 0.0 }, left = 5 }")
lua.execute("RAY = { hit = true, x = 2.2, y = 1.0, z = 0.0 }")           # x = 2 の線のそば(縦のふち)・y 方向のマス 0
lua.execute("NET['scrap_shelter:client:build:start']('wall')")
lua.execute('T.step(4)')
box = lua.eval('BOXES[#BOXES]')
ghosts = [o for o in objs(lua) if o['alpha'] is not None]
ok(len(ghosts) == 1 and abs(ghosts[0]['h'] - 90.0) < 1e-9, '壁: 縦のふち(dir 1)を狙うと、90 度回って出る')
ok((box['r'], box['g'], box['b']) == (230, 60, 50) or (box['r'], box['g'], box['b']) == (70, 200, 90), '(枠が出ている)')
# ふち (1, 0, dir 1) は、マス (1, 0) と (0, 0) の間。床 (0, 0) があるので、置ける
ok((box['r'], box['g'], box['b']) == (70, 200, 90), '床のふちは、置ける(緑)')
lua.execute("PRESSED[38] = true")
lua.execute('T.step(4)')
pc = calls(lua, 'scrap_shelter:build:place')
ok([pc[0]['args'][i] for i in range(1, 6)] == ['wall', 1, 0, 1, 0.0], f'壁: 種類・ふちの位置・向き: {[pc[0]["args"][i] for i in range(1, 6)]}')
lua.execute("RAY = { hit = true, x = 30.0, y = 30.0, z = 0.0 }; PRESSED[38] = true")
lua.execute('T.step(4)')
ok(len(calls(lua, 'scrap_shelter:build:place')) == 1, '壁: 床のないふちは、押しても送らない')
lua.execute("PRESSED[177] = true")
lua.execute('T.step(4)')
lua.execute("REPLIES['scrap_shelter:build:place'] = { ok = true, piece = { id = 21, base = 7, kind = 'ceiling', gx = 0, gy = 0, dir = 0, state = 0, z0 = 0.0 }, left = 0 }")
lua.execute("RAY = { hit = true, x = 1.0, y = 1.0, z = 0.0 }; NET['scrap_shelter:client:build:start']('ceiling')")
lua.execute('T.step(4)')
box = lua.eval('BOXES[#BOXES]')
ok((box['r'], box['g'], box['b']) == (230, 60, 50) and 'at least 2 pillars' in lua.eval('TEXTUI[#TEXTUI]'), f'天井: 角に柱が無ければ、赤い枠と理由(柱が 2 本以上要る): {lua.eval("TEXTUI[#TEXTUI]")!r}')
lua = fresh(LIST_P)         # 柱 2 本を足した一覧
lua.execute("REPLIES['scrap_shelter:build:place'] = { ok = true, piece = { id = 21, base = 7, kind = 'ceiling', gx = 0, gy = 0, dir = 0, lvl = 0, state = 0, z0 = 0.0 }, left = 0 }")
lua.execute("RAY = { hit = true, x = 1.0, y = 1.0, z = 0.0 }; NET['scrap_shelter:client:build:start']('ceiling')")
lua.execute('T.step(4)')
ghosts = [o for o in objs(lua) if o['alpha'] is not None]
ok(len(ghosts) == 2, '天井: 半透明のパレットが 2 枚出る')
box = lua.eval('BOXES[#BOXES]')
ok(abs(box['z1'] - 2.1) < 1e-9 and (box['r'], box['g'], box['b']) == (70, 200, 90), f'天井の枠は、壁の高さ(2.1 m)に出る・床の上は緑: z {box["z1"]}')
lua.execute("PRESSED[38] = true")
lua.execute('T.step(4)')
ok([o for o in objs(lua) if o['alpha'] is not None] == [], '部品を使い切ったら(残り 0)、建築モードを抜ける')

# 家が無いのに、壁を使おうとした
lua = fresh()
lua.execute("NET['scrap_shelter:client:build:start']('wall')")
lua.execute('T.step(3)')
ok(note(lua) == ('Start with a floor', 'error') and [o for o in objs(lua) if o['alpha'] is not None] == [], '家が無いうちに壁を使うと、「最初は床から」と知らせる(建築モードに入らない)')

# 建築モードの最中の 2 重起動・死亡・乗り物
lua = fresh(LIST)
lua.execute("RAY = { hit = true, x = 1.0, y = 1.0, z = 0.0 }; NET['scrap_shelter:client:build:start']('floor')")
lua.execute('T.step(3)')
n = len(objs(lua))
note0 = int(lua.eval('#NOTIFIED'))
lua.execute("NET['scrap_shelter:client:build:start']('pillar')")
lua.execute('T.step(6)')
gh = [o for o in objs(lua) if o['alpha'] is not None]
ok(len(gh) == 4 and all(o['model'] == 'prop_cons_plank' for o in gh), f'建築モードの最中に、別の部品(柱)を使うと、そちらに切り替わる(半透明は柱の 4 枚だけ): {[o["model"] for o in gh]}')
ok(int(lua.eval('#NOTIFIED')) == note0, '切り替えのとき、「やめました」とは出さない')
lua.execute("REPLIES['scrap_shelter:build:place'] = { ok = true, piece = { id = 50, base = 7, kind = 'pillar', gx = 1, gy = 1, dir = 0, lvl = 0, state = 0, z0 = 0.0 }, left = 3 }; RAY = { hit = true, x = 2.0, y = 2.0, z = 0.0 }; PRESSED[38] = true")
lua.execute('T.step(6)')
pc = calls(lua, 'scrap_shelter:build:place')
ok(len(pc) == 1 and pc[0]['args'][1] == 'pillar', f'切り替えたあとは、柱として置ける: {[c["args"][1] for c in pc]}')
lua.execute("PRESSED[177] = true")
lua.execute('T.step(6)')
ok([o for o in objs(lua) if o['alpha'] is not None] == [], 'Backspace で、モードを抜ける')
lua = fresh(LIST)
lua.execute("RAY = { hit = true, x = 1.0, y = 1.0, z = 0.0 }; NET['scrap_shelter:client:build:start']('floor')")
lua.execute('T.step(3)')
n = len(objs(lua))
lua.execute("IN_VEHICLE = true")
lua.execute('T.step(4)')
ok([o for o in objs(lua) if o['alpha'] is not None] == [], '乗り物に乗ったら、建築モードを抜ける')

# 後片付け
lua = fresh(LIST)
lua.execute("NET['scrap_shelter:client:build:start']('floor')")
lua.execute('T.step(3)')
lua.execute("HANDLERS['onResourceStop']('other')")
ok(len(objs(lua)) > 0, '他のリソースの停止では、何もしない')
lua.execute("HANDLERS['onResourceStop']('scrap_shelter')")
ok(objs(lua) == [], 'このリソースの停止で、部品も半透明の部品も、全部消える(本物のゲームでは、リソースと一緒にループも止まる)')

# ---- 7. 柱・階 ----------------------------------------------------------------------------------------------------
# 柱: 格子点(マスの角)に、狙った点にいちばん近い角
lua = fresh(LIST)
lua.execute("REPLIES['scrap_shelter:build:place'] = { ok = true, piece = { id = 50, base = 7, kind = 'pillar', gx = 1, gy = 0, dir = 0, lvl = 0, state = 0, z0 = 0.0 }, left = 5 }")
lua.execute("RAY = { hit = true, x = 2.1, y = 0.2, z = 0.15 }; NET['scrap_shelter:client:build:start']('pillar')")
lua.execute('T.step(4)')
box = lua.eval('BOXES[#BOXES]')
ok((box['r'], box['g'], box['b']) == (70, 200, 90) and abs(box['x1'] - 1.85) < 1e-9 and abs(box['x2'] - 2.15) < 1e-9 and abs(box['y1'] + 0.15) < 1e-9, f'柱: 狙った点 (2.1, 0.2) にいちばん近い角 (2, 0) に、細い緑の枠: x {box["x1"]}..{box["x2"]}')
ghosts = [o for o in objs(lua) if o['alpha'] is not None]
ok(len(ghosts) == 4 and all(o['model'] == 'prop_cons_plank' for o in ghosts), '柱: 半透明の細い板が 4 枚出る')
ok(lua.eval('RAY_FLAGS') == 17, f'家があるときの狙いは、地面だけでなく、自分の物(上の階の床)にも当てる(flags 17): {lua.eval("RAY_FLAGS")}')
lua.execute("PRESSED[38] = true")
lua.execute('T.step(4)')
pc = calls(lua, 'scrap_shelter:build:place')
ok(len(pc) == 1 and [pc[0]['args'][i] for i in range(1, 7)] == ['pillar', 1, 0, 0, 0.0, 0], f'柱: サーバーに、種類・角・向き・地面の高さ・階を送る: {[pc[0]["args"][i] for i in range(1, 7)] if pc else None}')
lua.execute("PRESSED[177] = true")
lua.execute('T.step(4)')
lua.execute("RAY = { hit = true, x = 21.0, y = 21.0, z = 0.15 }")

# 最初の床の狙いは、地面だけ(flags 1)
lua = fresh()
lua.execute("RAY = { hit = true, x = 3.0, y = 3.0, z = 0.0 }; NET['scrap_shelter:client:build:start']('floor')")
lua.execute('T.step(4)')
ok(lua.eval('RAY_FLAGS') == 1, '家が無いときの狙い(最初の床)は、地面だけ(flags 1。物の上に、地面の高さを決めない)')

# 上の階: 下の階の天井(2 階の床)の上面を狙うと、1 階上の部品になる
UP = """{ mine = 7, pieces = {
  { id = 1, base = 7, kind = 'floor', gx = 0, gy = 0, dir = 0, lvl = 0, state = 0, z0 = 0.0 },
  { id = 2, base = 7, kind = 'pillar', gx = 0, gy = 0, dir = 0, lvl = 0, state = 0, z0 = 0.0 },
  { id = 3, base = 7, kind = 'pillar', gx = 1, gy = 1, dir = 0, lvl = 0, state = 0, z0 = 0.0 },
  { id = 4, base = 7, kind = 'ceiling', gx = 0, gy = 0, dir = 0, lvl = 0, state = 0, z0 = 0.0 },
} }"""
lua = fresh(UP)
ok(len(objs(lua)) == 2 + 4 + 4 + 2, f'上の階のある家: 床 2 + 柱 4 + 4 + 天井 2 = 12 個の物: {len(objs(lua))}')
lua.execute("REPLIES['scrap_shelter:build:place'] = { ok = true, piece = { id = 60, base = 7, kind = 'wall', gx = 0, gy = 0, dir = 0, lvl = 1, state = 0, z0 = 0.0 }, left = 5 }")
lua.execute("RAY = { hit = true, x = 1.0, y = 0.1, z = 2.4 }; NET['scrap_shelter:client:build:start']('wall')")      # 天井の上面(2.4 m)の、手前のふち
lua.execute('T.step(4)')
box = lua.eval('BOXES[#BOXES]')
ok((box['r'], box['g'], box['b']) == (70, 200, 90) and abs(box['z1'] - 2.4) < 1e-9 and abs(box['z2'] - 4.5) < 1e-9, f'上の階の壁: 2 階の床(2.4 m)に立つ緑の枠: z {box["z1"]}..{box["z2"]}')
ghosts = [o for o in objs(lua) if o['alpha'] is not None]
ok(len(ghosts) == 1 and abs(ghosts[0]['z'] - (2.4 + 0.05)) < 1e-9, f'半透明の壁は、2 階の床の高さ: z {ghosts[0]["z"]}')
lua.execute("PRESSED[38] = true")
lua.execute('T.step(4)')
pc = calls(lua, 'scrap_shelter:build:place')
ok(len(pc) == 1 and [pc[0]['args'][i] for i in range(1, 7)] == ['wall', 0, 0, 0, 0.0, 1], f'上の階の壁: 階 1 を送る: {[pc[0]["args"][i] for i in range(1, 7)] if pc else None}')
lua.execute("PRESSED[177] = true")
lua.execute('T.step(4)')
# 同じ場所でも、1 階の高さを狙えば 1 階(2.4 m の床がある所を、足元の高さで狙う)
lua.execute("CALLS = {}; RAY = { hit = true, x = 1.0, y = 0.1, z = 0.15 }; NET['scrap_shelter:client:build:start']('wall')")
lua.execute('T.step(4)')
box = lua.eval('BOXES[#BOXES]')
ok(abs(box['z1'] - 0.0) < 1e-9, f'1 階の高さを狙えば、1 階の壁: z {box["z1"]}')
lua.execute("PRESSED[177] = true")
lua.execute('T.step(4)')

# ---- 8. 家のドア(扉の模型の寸法を読んで、観音開きに組む) ---------------------------------------------------------------------
import math

DOOR_MODEL = 'v_ilev_fa_frontdoor'
FIT_POST = "Config.Build.Pieces.door.fit = { model = 'v_ilev_fa_frontdoor', span = 1.92, bottom = 0.0 }"


def piece_frame(lua, dir_):
    ax, ay, ah = lua.eval(f"Grid.anchor('door', 0, 0, {dir_}, 2.0)")
    return ax, ay, math.radians(ah)


def leaf_extent(o, mn, mx, frame):
    """扉 1 枚の箱の、部品の枠(蝶番の線が x 軸)から見た範囲 (x の最小・最大, y の最小・最大)"""
    ax, ay, ar = frame
    hr = math.radians(o['h'])
    xs, ys = [], []
    for cx in (mn[0], mx[0]):
        for cy in (mn[1], mx[1]):
            wx = o['x'] + cx * math.cos(hr) - cy * math.sin(hr)
            wy = o['y'] + cx * math.sin(hr) + cy * math.cos(hr)
            dx, dy = wx - ax, wy - ay
            xs.append(dx * math.cos(ar) + dy * math.sin(ar))
            ys.append(-dx * math.sin(ar) + dy * math.cos(ar))
    return min(xs), max(xs), min(ys), max(ys)


def door_leaves(lua):
    return [o for o in objs(lua) if o['model'] == DOOR_MODEL]


for label, mn, mx in (
    ('原点が蝶番・幅は x 軸', (0.0, -0.04, 0.0), (1.0, 0.04, 2.1)),
    ('幅が y 軸の向き(90 度回す)', (-0.04, 0.0, 0.0), (0.04, 1.0, 2.1)),
    ('原点が扉の中心・下が 0.3 m 上', (-0.5, -0.04, 0.3), (0.5, 0.04, 2.4)),
):
    pre = f"MODEL_DIMS['{DOOR_MODEL}'] = {{ {{ x = {mn[0]}, y = {mn[1]}, z = {mn[2]} }}, {{ x = {mx[0]}, y = {mx[1]}, z = {mx[2]} }} }}"
    lua = fresh(LIST, pre, FIT_POST)
    ls = door_leaves(lua)
    ok(len(ls) == 2 and not [o for o in objs(lua) if o['model'] == 'prop_rub_planks_03'], f'[{label}] 本物の扉の模型が 2 枚(板のドアは出ない): {len(ls)}')
    frame = piece_frame(lua, 1)
    ext = sorted(leaf_extent(o, mn, mx, frame) for o in ls)
    ok(len(ext) == 2 and abs(ext[0][0] + 0.96) < 0.02 and abs(ext[1][1] - 0.96) < 0.02, f'[{label}] 閉じた扉は、ふちの両端(±0.96 m)まで届く: {[tuple(round(v, 2) for v in e) for e in ext]}')
    ok(len(ext) == 2 and ext[0][1] >= ext[1][0] - 0.02, f'[{label}] 2 枚の間に、すきまが無い')
    ok(len(ext) == 2 and all(e[3] - e[2] < 0.1 and abs(e[2] + e[3]) / 2 < 0.05 for e in ext), f'[{label}] 扉の厚さの中心は、ふちの線の上: {[(round(e[2], 2), round(e[3], 2)) for e in ext]}')
    bottoms = sorted(round(o['z'] + mn[2], 3) for o in ls)
    ok(bottoms == [0.0, 0.0], f'[{label}] 扉の下の端は、壁と同じ高さ(0 m): {bottoms}')
    lua.execute("NET['scrap_shelter:client:build:door'](3, 1)")
    ext = sorted(leaf_extent(o, mn, mx, frame) for o in door_leaves(lua))
    # 開くと、左は左端(-0.96)・右は右端(+0.96)の蝶番で回り、どちらも、ふちの線に直角(同じ側、-y)に立つ
    ok(len(ext) == 2 and all(e[3] - e[2] > 0.9 and e[1] - e[0] < 0.1 for e in ext), f'[{label}] 開くと、扉は、ふちの線に直角に立つ: {[tuple(round(v, 2) for v in e) for e in ext]}')
    ok(len(ext) == 2 and abs(ext[0][0] + 0.96) < 0.06 and abs(ext[1][1] - 0.96) < 0.06 and all(e[3] < 0.06 for e in ext), f'[{label}] 開いた扉は、蝶番のある両端から、同じ側へ出る')
    lua.execute("NET['scrap_shelter:client:build:door'](3, 0)")
    ext2 = sorted(leaf_extent(o, mn, mx, frame) for o in door_leaves(lua))
    ok(len(ext2) == 2 and abs(ext2[0][0] + 0.96) < 0.02 and abs(ext2[1][1] - 0.96) < 0.02, f'[{label}] 閉じると、元にもどる')

# 扉が 1 枚だけで、ふちの半分より広いとき(1.5 m): 左の端が蝶番の 1 枚
lua = fresh(LIST, f"MODEL_DIMS['{DOOR_MODEL}'] = {{ {{ x = 0.0, y = -0.04, z = 0.0 }}, {{ x = 1.5, y = 0.04, z = 2.1 }} }}", FIT_POST)
ls = door_leaves(lua)
ok(len(ls) == 1, f'広い扉(1.5 m)は、1 枚: {len(ls)}')
ext = [leaf_extent(o, (0.0, -0.04, 0.0), (1.5, 0.04, 2.1), piece_frame(lua, 1)) for o in ls]
ok(len(ext) == 1 and abs(ext[0][0] + 0.96) < 0.02, f'1 枚の扉は、左端から始まる: {[tuple(round(v, 2) for v in e) for e in ext]}')

# 模型が無い・寸法が変なときは、板のドアにもどる
for label, pre in (
    ('模型がゲームに無い', f"MODEL_MISSING['{DOOR_MODEL}'] = true"),
    ('寸法が変(幅 3 m)', f"MODEL_DIMS['{DOOR_MODEL}'] = {{ {{ x = 0.0, y = 0.0, z = 0.0 }}, {{ x = 3.0, y = 0.05, z = 2.1 }} }}"),
    ('寸法が分からない(大きさ 0)', ''),
):
    lua = fresh(LIST, pre, FIT_POST)
    ok(len(door_leaves(lua)) == 0 and len([o for o in objs(lua) if o['model'] == 'prop_rub_planks_03']) == 2, f'[{label}] 板のドア(扉の板 2 枚)にもどる')
    lua.execute("NET['scrap_shelter:client:build:door'](3, 1)")
    ok(sorted(round(o['h'], 6) for o in objs(lua) if o['model'] == 'prop_rub_planks_03') == [0.0, 180.0], f'[{label}] もどった板のドアも、開閉できる')

# 建築モードの半透明の扉も、本物の扉の模型
lua = fresh(LIST, f"MODEL_DIMS['{DOOR_MODEL}'] = {{ {{ x = 0.0, y = -0.04, z = 0.0 }}, {{ x = 1.0, y = 0.04, z = 2.1 }} }}", FIT_POST)
lua.execute("RAY = { hit = true, x = 1.0, y = 0.0, z = 0.0 }; NET['scrap_shelter:client:build:start']('door')")
lua.execute('T.step(4)')
ghosts = [o for o in objs(lua) if o['alpha'] is not None]
ok(len(ghosts) == 2 and all(o['model'] == DOOR_MODEL for o in ghosts), f'建築モードの半透明の扉も、本物の扉の模型(2 枚): {[o["model"] for o in ghosts]}')
lua.execute("PRESSED[177] = true")
lua.execute('T.step(4)')

# ---- 9. /scrap_doormodel(管理者。置いたドアの模型を、その場で差し替える)------------------------------------------------------------
DIMS_OK = f"MODEL_DIMS['{DOOR_MODEL}'] = {{ {{ x = 0.0, y = -0.04, z = 0.0 }}, {{ x = 1.0, y = 0.04, z = 2.1 }} }}"
lua = fresh(LIST, DIMS_OK)
planks = lambda: [o for o in objs(lua) if o['model'] == 'prop_rub_planks_03']
ok(len(planks()) == 2 and not door_leaves(lua), '既定(fit = nil)は、板のドア')
lua.execute(f"NET['scrap_shelter:client:doormodel']('{DOOR_MODEL}')")
ok(len(door_leaves(lua)) == 2 and not planks(), 'モデル名を渡すと、置いたドアが、その模型(観音開き 2 枚)に変わる')
ok(note(lua) == (LOCALE_EN['door_model_ok'] % DOOR_MODEL, 'success'), f'知らせる: {note(lua)}')
ev = [lua.eval(f'SERVER_EVENTS[{i}]') for i in range(1, int(lua.eval('#SERVER_EVENTS')) + 1)]
lines = [e['args'][1][1] for e in ev if e['n'] == 'scrap_shelter:server:modelReport']
lines = [l for l in lines if DOOR_MODEL in l]
ok(len(lines) == 1 and lines[0].startswith(f'[door:{DOOR_MODEL}] 1.00 x 0.08 x 2.10') and lines[0].endswith('OK'), f'寸法を、サーバーのログに送る(admin のみ受け取る): {lines}')
lua.execute("NET['scrap_shelter:client:doormodel']()")
ok(DOOR_MODEL in note(lua)[0], f'名前なしは、いまの状態を知らせる: {note(lua)}')
lua.execute("NET['scrap_shelter:client:doormodel']('off')")
ok(len(planks()) == 2 and not door_leaves(lua) and note(lua)[0] == LOCALE_EN['door_model_off'], 'off で、板のドアにもどる')

lua = fresh(LIST)            # 寸法が分からない(大きさ 0)模型
lua.execute("NET['scrap_shelter:client:doormodel']('prop_nothing_door')")
ok(len(planks()) == 2 and note(lua)[1] == 'error' and 'prop_nothing_door' in note(lua)[0], f'使えない模型は、板のドアのまま・エラーを知らせる: {note(lua)}')
ev = [lua.eval(f'SERVER_EVENTS[{i}]') for i in range(1, int(lua.eval('#SERVER_EVENTS')) + 1)]
lines = [e['args'][1][1] for e in ev if e['n'] == 'scrap_shelter:server:modelReport']
ok(lines and lines[-1].endswith('size not usable'), f'使えなかった理由も、ログに送る: {lines}')

lua = fresh(LIST, f"MODEL_MISSING['{DOOR_MODEL}'] = true")
lua.execute(f"NET['scrap_shelter:client:doormodel']('{DOOR_MODEL}')")
ok(len(planks()) == 2 and note(lua)[1] == 'error', 'ゲームに無い模型も、板のドアのまま')
ev = [lua.eval(f'SERVER_EVENTS[{i}]') for i in range(1, int(lua.eval('#SERVER_EVENTS')) + 1)]
ok(any(LOCALE_EN['model_missing'] in e['args'][1][1] for e in ev if e['n'] == 'scrap_shelter:server:modelReport'), '「ゲームに無い」と、ログに送る')

lua = fresh(LIST, DIMS_OK)
lua.execute(f"NET['scrap_shelter:client:doormodel']('{DOOR_MODEL}')")
lua.execute("RAY = { hit = true, x = 1.0, y = 0.0, z = 0.0 }; NET['scrap_shelter:client:build:start']('door')")
lua.execute('T.step(4)')
gh = [o for o in objs(lua) if o['alpha'] is not None]
ok(len(gh) == 2 and all(o['model'] == DOOR_MODEL for o in gh), '差し替えたあとの建築モードの半透明の扉も、その模型')

print(f'{COUNT[0] - len(FAILS)} OK / {len(FAILS)} NG')
sys.exit(1 if FAILS else 0)
