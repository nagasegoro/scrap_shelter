"""scrap_shelter の寝袋で寝る処理のクライアント側(client/sleep.lua)を、ゲームの関数・ox_lib の偽物(モック)で、1 フレームずつ動かして確かめる。
確かめること: 寝る前にサーバーに聞く・断られたら寝ない・暗転 → 横になる(固定・アニメーション)・体力が少しずつ回復する(上限まで)・
E / ダメージ / 死 / 寝袋が無くなる / 満タン(設定)で起きる・寝ている間は ox_target と建築を止める・アニメーションが流れなければ標準の「寝そべる」・/scrap_sleeptune。
実際の寝姿(高さ・向き・アニメーションの名前)は、ここでは確かめられない(実機で)。

使い方(lupa が入った Python で):
    python -X utf8 tools/test/test_client_sleep.py <リソースのフォルダ>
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
NOW, STEP_MS = 1000, 100
DEAD, VEHICLE, PRESSED, REPLIES, CALLS, TEXTUI, HIDE, NOTES, EVENTS, FADES = false, false, {}, {}, {}, {}, 0, {}, {}, {}
HP, MAXHP, FROZEN, TARGETING = 150, 200, false, {}
COORDS, STAND, HEADING, ANIMS, SCEN, CLEARED, BLOOD, COMMANDS, HANDLERS, WEAPON = {}, {}, {}, {}, {}, 0, 0, {}, {}, nil
ANIM_PLAYS, DICT_OK = true, true
DIMS = { mn = { x = -0.49, y = -1.05, z = -0.1 }, mx = { x = 0.49, y = 1.05, z = 0.1 } }
BAG_ITEMS = {}

function locale(k, ...) local s = LOCALE_EN[k] if not s then return k end if select('#', ...) > 0 then return s:format(...) end return s end
function joaat(s) return s end
function GetCurrentResourceName() return 'scrap_shelter' end
function GetGameTimer() return NOW end
function PlayerPedId() return 1 end
function IsEntityDead() return DEAD end
function IsPedInAnyVehicle() return VEHICLE end
function IsPedSwimming() return false end
function IsPedFalling() return false end
function IsPedRagdoll() return false end
function IsControlJustPressed(_, key) if PRESSED[key] then PRESSED[key] = nil return true end return false end
function DoScreenFadeOut() FADES[#FADES + 1] = 'out' end
function DoScreenFadeIn() FADES[#FADES + 1] = 'in' end
function IsScreenFadedOut() return true end
function IsScreenFadedIn() return true end
function FreezeEntityPosition(_, f) FROZEN = f end
PED_POS, BONE_OFF = { x = 0.0, y = 0.0, z = 0.0 }, { x = 0.3, y = -0.2, z = -0.8 }      -- 寝る動きの骨は、人の原点から、これだけずれている(報告に出す)
function SetEntityCoordsNoOffset(_, x, y, z) PED_POS = { x = x, y = y, z = z } COORDS[#COORDS + 1] = { x = x, y = y, z = z } end
function GetEntityCoords() return { x = PED_POS.x, y = PED_POS.y, z = PED_POS.z } end
function GetPedBoneCoords() return { x = PED_POS.x + BONE_OFF.x, y = PED_POS.y + BONE_OFF.y, z = PED_POS.z + BONE_OFF.z } end
REPORTS, VISIBLE_SET = {}, 0
function TriggerServerEvent(n, ...) REPORTS[#REPORTS + 1] = { n = n, args = { ... } } end
function SetEntityVisible() VISIBLE_SET = VISIBLE_SET + 1 end
function ResetEntityAlpha() end
function IsEntityVisible() return true end
function GetEntityAlpha() return 255 end
function SetEntityCoords(_, x, y, z) STAND[#STAND + 1] = { x = x, y = y, z = z } end
function SetEntityHeading(_, h) HEADING[#HEADING + 1] = h end
function SetCurrentPedWeapon(_, w) WEAPON = w end
function TaskPlayAnim(_, dict, clip) ANIMS[#ANIMS + 1] = { dict = dict, clip = clip } end
function IsEntityPlayingAnim() return ANIM_PLAYS end
function TaskStartScenarioInPlace(_, name) SCEN[#SCEN + 1] = name end
function ClearPedTasks() CLEARED = CLEARED + 1 end
function ClearPedBloodDamage() BLOOD = BLOOD + 1 end
function GetEntityHealth() return HP end
function GetEntityMaxHealth() return MAXHP end
function SetEntityHealth(_, hp) HP = hp end
function DoesEntityExist(e) return e ~= nil and e ~= 0 end
function GetEntityHeading() return 90.0 end
function GetEntityModel() return 'model' end
function GetModelDimensions() return DIMS.mn, DIMS.mx end
function DoesAnimDictExist() return DICT_OK end
function RegisterCommand(name, fn) COMMANDS[name] = fn end
function AddEventHandler(n, cb) HANDLERS[n] = cb end
function TriggerEvent(n, ...) EVENTS[#EVENTS + 1] = { n = n, args = { ... } } end

THREADS = {}
function CreateThread(fn) THREADS[#THREADS + 1] = coroutine.create(fn) end
function Wait() coroutine.yield() end
function T.step(n)
    for _ = 1, n or 1 do
        NOW = NOW + STEP_MS
        for _, co in ipairs(THREADS) do
            if coroutine.status(co) == 'suspended' then
                local ok, err = coroutine.resume(co)
                if not ok then error(err) end
            end
        end
    end
end

lib = {
    showTextUI = function(t) TEXTUI[#TEXTUI + 1] = t end,
    hideTextUI = function() HIDE = HIDE + 1 end,
    notify = function(d) NOTES[#NOTES + 1] = d end,
    requestAnimDict = function(d) if not DICT_OK then error('timeout') end return d end,
    callback = { await = function(name, _, ...) CALLS[#CALLS + 1] = { name = name, args = { ... } } local r = REPLIES[name] if type(r) == 'function' then return r(...) end return r end },
}

exports = { ox_target = { disableTargeting = function(_, state) TARGETING[#TARGETING + 1] = state end } }

ScrapBuild = {
    reasonText = function(reason) return 'REASON:' .. tostring(reason) end,
    bagItem = function(id) return BAG_ITEMS[id] end,
}

function T.load(rel)
    local fn, err = load(py_read(rel), '@' .. rel)
    assert(fn, err)
    return fn()
end
'''

ITEM = "{ id = 5, ent = 77, x = 10.0, y = 20.0, z = 30.0, rz = 90.0, mine = true }"
REPLY = "{ ok = true, x = 10.0, y = 20.0, z = 30.0, h = 90.0 }"


def fresh(post=''):
    lua = LuaRuntime(unpack_returned_tuples=True, encoding='utf-8')
    g = lua.globals()
    g.LOCALE_EN = lua.table_from(LOCALE_EN)
    g.py_read = lambda rel: (ROOT / rel).read_text(encoding='utf-8')
    lua.execute(PRELUDE)
    lua.execute("T.load('config.lua')")

    if post:
        lua.execute(post)

    lua.execute("T.load('client/sleep.lua')")
    lua.execute(f"REPLIES['scrap_shelter:bag:sleep'] = {REPLY}; BAG_ITEMS[5] = {ITEM}")
    return lua


def lie(lua, steps=4):
    lua.execute(f"CreateThread(function() ScrapBuild.sleep({ITEM}) end)")
    lua.execute(f'T.step({steps})')


def notes(lua):
    return [(lua.eval(f'NOTES[{i}].description'), lua.eval(f'NOTES[{i}].type')) for i in range(1, int(lua.eval('#NOTES')) + 1)]


def woke(lua):
    return [lua.eval(f'EVENTS[{i}].args[1]') for i in range(1, int(lua.eval('#EVENTS')) + 1) if lua.eval(f'EVENTS[{i}].n') == 'scrap_shelter:client:woke']


# ---- 1. 寝る ---------------------------------------------------------------------------------------------------------------------
lua = fresh()
lie(lua)
calls = lua.eval('CALLS')
ok(int(lua.eval('#CALLS')) == 1 and calls[1]['name'] == 'scrap_shelter:bag:sleep' and calls[1]['args'][1] == 5, '寝る前に、サーバーに(寝袋の番号つきで)聞く')
ok(lua.eval('ScrapBuild.asleep') is True and lua.eval('FROZEN') is True, '寝ている間は、人を固定して、「寝ている」と覚える')
ok([lua.eval(f'FADES[{i}]') for i in range(1, int(lua.eval('#FADES')) + 1)] == ['out', 'in'], '寝るとき、暗転 → 明転(移るのを隠す)')
c = lua.eval('COORDS[1]')
ok(abs(c['x'] - 10.0) < 1e-9 and abs(c['y'] - 20.0) < 1e-9 and abs(c['z'] - 31.1) < 1e-9, f'寝袋の位置が基準: 寝袋の中心(10, 20)・寝袋の面(30.1)の 1.0 m 上(人の原点。立ったときの高さ = 体が面に横たわる)に置く: {dict(c.items())}')
ok(int(lua.eval('#COORDS')) == 1 and int(lua.eval('VISIBLE_SET')) >= 1, '位置は 1 回だけ(あとから動かさない)。見えるようにする(SetEntityVisible)')
ok(abs(lua.eval('HEADING[1]') - 90.0) < 1e-9, f'寝袋の長い辺(模型の y 軸)に沿う: 寝袋 90 度 → {lua.eval("HEADING[1]")}')
a = lua.eval('ANIMS[1]')
ok(a['dict'] == 'amb@world_human_sunbathe@male@back@base' and a['clip'] == 'base', '寝るアニメーションが流れる')
ok(int(lua.eval('#SCEN')) == 0, 'アニメーションが流れていれば、標準の「寝そべる」は使わない')
ok([lua.eval(f'TARGETING[{i}]') for i in range(1, int(lua.eval('#TARGETING')) + 1)] == [True], '寝ている間は、ox_target を止める')
ok(lua.eval('TEXTUI[#TEXTUI]') == LOCALE_EN['sleep_hint'], '「E で起きる」の案内が出る')
ok(lua.eval('WEAPON') == 'WEAPON_UNARMED', '武器をしまう')

# ---- 2. 回復 ----------------------------------------------------------------------------------------------------------------------
hp0 = lua.eval('HP')
lua.execute('T.step(7)')
ok(lua.eval('HP') == hp0, '1 秒たつまでは、回復しない')
lua.execute('T.step(2)')
ok(lua.eval('HP') == hp0 + 2, f'1 秒ごとに、HealPerSecond(2)ずつ回復する: {hp0} → {lua.eval("HP")}')
lua.execute('T.step(100)')
ok(lua.eval('HP') == hp0 + 2 * 11 and lua.eval('ScrapBuild.asleep') is True, f'1 秒ごとに 2 ずつ(11 回で 22): {lua.eval("HP")}')
lua.execute('HP = 199; T.step(20)')
ok(lua.eval('HP') == 200, '上限(満タン)で止まる(超えない)')
lua.execute('T.step(50)')
ok(lua.eval('HP') == 200 and lua.eval('ScrapBuild.asleep') is True and woke(lua) == [], '満タンでも、WakeWhenFull = false なら、寝続ける')

# 動きが途切れたら、流し直す(固定しているので、途切れると「大の字」になる)
n0 = int(lua.eval('#ANIMS'))
lua.execute('ANIM_PLAYS = false; T.step(8)')
ok(int(lua.eval('#ANIMS')) > n0 and int(lua.eval('#SCEN')) == 0, '寝ているアニメーションが途切れたら、流し直す')
lua.execute('ANIM_PLAYS = true')

# ---- 3. E で起きる ------------------------------------------------------------------------------------------------------------------
lua.execute('PRESSED[38] = true; T.step(8)')
ok(lua.eval('ScrapBuild.asleep') is False and lua.eval('FROZEN') is False and int(lua.eval('CLEARED')) >= 1, 'E で起きる: アニメーションを止めて、固定をはずす')
ok(woke(lua) == ['user'], '「起きた」を、ほかのリソースにも知らせる')
s = lua.eval('STAND[#STAND]')
ok(abs(s['x'] - 10.0) < 1e-9 and abs(s['y'] - 20.0) < 1e-9 and abs(s['z'] - 31.1) < 1e-9, f'寝袋の面(30.1)の上に立つ(1 m 上から): {dict(s.items())}')
ok(lua.eval('TARGETING[#TARGETING]') is False and lua.eval('HIDE') >= 1, 'ox_target をもどす・案内を消す')
ok(int(lua.eval('BLOOD')) >= 1, '起きるとき、血のあとを消す')
fades = [lua.eval(f'FADES[{i}]') for i in range(1, int(lua.eval('#FADES')) + 1)]
ok(fades == ['out', 'in', 'out', 'in'], f'起きるときも、暗転 → 明転: {fades}')
n = int(lua.eval('#COORDS'))
lua.execute('T.step(30)')
ok(int(lua.eval('#COORDS')) == n, '起きたあとは、何もしない')

# ---- 4. ダメージ・死・寝袋が無くなる ---------------------------------------------------------------------------------------------
lua = fresh()
lie(lua)
lua.execute('T.step(15)')
lua.execute('HP = HP - 10; T.step(8)')
ok(lua.eval('ScrapBuild.asleep') is False and woke(lua) == ['hurt'] and notes(lua)[-1] == (LOCALE_EN['sleep_hurt'], 'error'), 'ダメージを受けたら、目が覚める(知らせる)')

lua = fresh()
lie(lua)
lua.execute('DEAD = true; T.step(6)')
ok(lua.eval('ScrapBuild.asleep') is False and woke(lua) == ['dead'] and int(lua.eval('#STAND')) == 0 and lua.eval('FROZEN') is False, '寝ている間に死んだら、起きる(立たせて移したりしない・固定ははずす)')

lua = fresh()
lie(lua)
lua.execute('BAG_ITEMS[5] = nil; T.step(6)')
ok(lua.eval('ScrapBuild.asleep') is False and woke(lua) == ['gone'], '寝袋が無くなったら(拾われた・消えた)、起きる')

lua = fresh("Config.Bag.Sleep.WakeWhenFull = true")
lie(lua)
lua.execute('HP = 199; T.step(20)')
ok(lua.eval('ScrapBuild.asleep') is False and woke(lua) == ['full'] and notes(lua)[-1] == (LOCALE_EN['sleep_rested'], 'success'), 'WakeWhenFull = true なら、満タンで自然に起きる(知らせる)')

# ---- 5. 寝られないとき -----------------------------------------------------------------------------------------------------------
lua = fresh()
lua.execute("REPLIES['scrap_shelter:bag:sleep'] = { ok = false, reason = 'notmine' }")
lie(lua)
ok(lua.eval('ScrapBuild.asleep') in (None, False) and notes(lua)[-1] == ('REASON:notmine', 'error') and lua.eval('FROZEN') is False and int(lua.eval('#ANIMS')) == 0, 'サーバーに断られたら、理由を出して、寝ない')
lua = fresh()
lua.execute("VEHICLE = true")
lie(lua)
ok(int(lua.eval('#CALLS')) == 0 and notes(lua)[-1] == (LOCALE_EN['sleep_cant'], 'error'), '乗り物の中では、サーバーに聞かずに、断る')
lua = fresh()
lua.execute("DEAD = true")
lie(lua)
ok(int(lua.eval('#CALLS')) == 0 and lua.eval('ScrapBuild.asleep') in (None, False), '死んでいるときは、寝ない')
lua = fresh("Config.Bag.Sleep.Enabled = false")
lie(lua)
ok(int(lua.eval('#CALLS')) == 0 and lua.eval('ScrapBuild.asleep') in (None, False), '設定で切ってあれば、寝ない')
lua = fresh()
lua.execute(f"CreateThread(function() ScrapBuild.sleep({ITEM}) end)")
lua.execute('T.step(1)')
lua.execute(f"CreateThread(function() ScrapBuild.sleep({ITEM}) end)")
lua.execute('T.step(4)')
ok(int(lua.eval('#CALLS')) == 1 and int(lua.eval('#ANIMS')) == 1, '寝ている間に、もう一度「寝る」を選んでも、二重に寝ない')

# ---- 6. アニメーションが使えないとき・向き・試す道具 ----------------------------------------------------------------------------------
lua = fresh("ANIM_PLAYS = false")
lie(lua)
ok(lua.eval('SCEN[1]') == 'WORLD_HUMAN_SUNBATHE_BACK' and lua.eval('ScrapBuild.asleep') is True, 'アニメーションが流れなかったら、標準の「寝そべる」の動きにする(寝る処理は、そのまま)')
lua = fresh("DICT_OK = false")
lie(lua)
ok(int(lua.eval('#ANIMS')) == 0 and lua.eval('SCEN[1]') == 'WORLD_HUMAN_SUNBATHE_BACK', 'アニメーションの辞書が読めなくても、寝られる(標準の動き)')
lua = fresh("DIMS = { mn = { x = -1.05, y = -0.49, z = -0.1 }, mx = { x = 1.05, y = 0.49, z = 0.1 } }")
lie(lua)
ok(abs(lua.eval('HEADING[1]') - 0.0) < 1e-9, f'模型の長い辺が x 軸のときは、-90 度の向きに(寝袋 90 度 → 0 度): {lua.eval("HEADING[1]")}')
lua = fresh("Config.Bag.Sleep.HeadingOffset = 15.0; Config.Bag.Sleep.ZOffset = 0.5")
lie(lua)
ok(abs(lua.eval('HEADING[1]') - 105.0) < 1e-9 and abs(lua.eval('COORDS[1].z') - 30.6) < 1e-9, '設定の向きの補正(+15 度)・高さ(ZOffset 0.5 → 面の 0.5 m 上)が効く')
lua.execute("COMMANDS['scrap_sleeptune']('x', { '0.9', '30' })")
ok(abs(lua.eval('COORDS[#COORDS].z') - 31.0) < 1e-9 and abs(lua.eval('HEADING[#HEADING]') - 120.0) < 1e-9, '/scrap_sleeptune: 寝ている最中でも、高さ(面の 0.9 m 上)・向きがすぐ変わる')
ok(notes(lua)[-1][0] == LOCALE_EN['sleep_tune'] % (0.9, 30.0), f'/scrap_sleeptune: いまの値を知らせる: {notes(lua)[-1][0]}')
lua.execute("COMMANDS['scrap_sleeptune']('x', {})")
ok(abs(lua.eval('COORDS[#COORDS].z') - 30.6) < 1e-9, '/scrap_sleeptune(引数なし): 設定の値にもどる')
lua = fresh()
lie(lua)
lua.execute('T.step(12)')
rp = lua.eval('REPORTS')
ok(int(len(rp)) == 1 and rp[1]['n'] == 'scrap_shelter:server:modelReport' and '[sleep] bag(10.00, 20.00, 30.00) top 30.10' in rp[1]['args'][1][1] and any('pelvis offset' in rp[1]['args'][1][i] for i in range(1, int(len(rp[1]['args'][1])) + 1)), '寝たあと、体の位置・骨の位置・見えているかを、サーバーのログに残す(調べる用)')
lua = fresh("Config.Bag.Sleep.Report = false")
lie(lua)
lua.execute('T.step(15)')
ok(int(len(lua.eval('REPORTS'))) == 0, 'Report = false なら、ログに残さない')

# ---- 7. リソースを止めたとき -----------------------------------------------------------------------------------------------------
lua = fresh()
lie(lua)
lua.execute("HANDLERS['onResourceStop']('scrap_shelter')")
ok(lua.eval('ScrapBuild.asleep') is False and lua.eval('FROZEN') is False and lua.eval('TARGETING[#TARGETING]') is False, 'リソースを止めたら、固定・ox_target を、もとにもどす')
lua.execute("HANDLERS['onResourceStop']('other')")

print(f'{COUNT[0] - len(FAILS)} OK / {len(FAILS)} NG')
sys.exit(1 if FAILS else 0)
