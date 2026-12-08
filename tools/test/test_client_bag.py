"""scrap_shelter の寝袋からの復活のクライアント側(client/bag.lua)を、ゲームの関数・ox_lib の偽物(モック)で、1 フレームずつ動かして確かめる。
確かめること: 死んだら一定時間(Respawn.Delay)あとに案内が出る・E でサーバーに聞く・暗転 → 生き返る → 明転・断られたら続く・qbx_medical が動いていれば何もしない。
実際の復活の見え方(暗転の長さ・立つ場所の地面・体力)は、ここでは確かめられない(実機で)。

使い方(lupa が入った Python で):
    python -X utf8 tools/test/test_client_bag.py <リソースのフォルダ>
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
DEAD, PRESSED, REPLIES, CALLS, TEXTUI, HIDE, NOTES, EVENTS, FADES, PRINTED, RES = false, {}, {}, {}, {}, 0, {}, {}, {}, {}, {}
HAS_BAG = false
RESURRECT, HEALTH_SET = nil, nil

function print(...) local t = {} for i = 1, select('#', ...) do t[#t + 1] = tostring((select(i, ...))) end PRINTED[#PRINTED + 1] = table.concat(t, ' ') end
function locale(k, ...) local s = LOCALE_EN[k] if not s then return k end if select('#', ...) > 0 then return s:format(...) end return s end
function GetGameTimer() return NOW end
function GetResourceState(name) return RES[name] or 'missing' end
function PlayerPedId() return 1 end
function IsEntityDead() return DEAD end
function IsControlJustPressed(_, key) if PRESSED[key] then PRESSED[key] = nil return true end return false end
function DoScreenFadeOut() FADES[#FADES + 1] = 'out' end
function DoScreenFadeIn() FADES[#FADES + 1] = 'in' end
function IsScreenFadedOut() return true end
function IsScreenFadedIn() return true end
function RequestCollisionAtCoord() end
function NetworkResurrectLocalPlayer(x, y, z, h) RESURRECT = { x = x, y = y, z = z, h = h } DEAD = false end
function ClearPedTasksImmediately() end
function ClearPedBloodDamage() end
function GetEntityMaxHealth() return 200 end
function SetEntityHealth(_, hp) HEALTH_SET = hp end
function TriggerEvent(n) EVENTS[#EVENTS + 1] = n end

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
    callback = { await = function(name) CALLS[#CALLS + 1] = name local r = REPLIES[name] if type(r) == 'function' then return r() end return r end },
}

ScrapBuild = {
    hasBag = function() return HAS_BAG end,
    reasonText = function(reason) return 'REASON:' .. tostring(reason) end,
}

function T.load(rel)
    local fn, err = load(py_read(rel), '@' .. rel)
    assert(fn, err)
    return fn()
end
'''


def fresh(post='', resources=None):
    lua = LuaRuntime(unpack_returned_tuples=True, encoding='utf-8')
    g = lua.globals()
    g.LOCALE_EN = lua.table_from(LOCALE_EN)
    g.py_read = lambda rel: (ROOT / rel).read_text(encoding='utf-8')
    lua.execute(PRELUDE)
    lua.execute("T.load('config.lua')")

    for name, state in (resources or {}).items():
        lua.execute(f"RES['{name}'] = '{state}'")

    if post:
        lua.execute(post)

    lua.execute("T.load('client/bag.lua')")
    lua.execute('T.step(1)')
    return lua


def texts(lua):
    return [lua.eval(f'TEXTUI[{i}]') for i in range(1, int(lua.eval('#TEXTUI')) + 1)]


# ---- 1. 生きているとき・死んだとき ------------------------------------------------------------------------------------------------
lua = fresh()
lua.execute('T.step(30)')
ok(texts(lua) == [], '生きているときは、何も出ない')
lua.execute('DEAD = true')
lua.execute('T.step(10)')
ok(texts(lua) == [], '死んですぐは、案内が出ない(Delay の 4 秒を待つ)')
lua.execute('T.step(40)')
ok(texts(lua) == [LOCALE_EN['respawn_hint_default']], f'4 秒たつと、案内が 1 回出る(寝袋が無いので、既定の場所): {texts(lua)}')
lua.execute('T.step(20)')
ok(len(texts(lua)) == 1, '案内は、出しっぱなし(何度も出さない)')
lua.execute('PRESSED[38] = true')
lua.execute("REPLIES['scrap_shelter:bag:respawn'] = { ok = false, reason = 'cooldown' }")
lua.execute('T.step(3)')
ok(lua.eval('NOTES[#NOTES].description') == 'REASON:cooldown' and lua.eval('NOTES[#NOTES].type') == 'error' and lua.eval('DEAD') is True, 'サーバーに断られたら、理由を出して、死んだまま(もう一度押せる)')
lua.execute("REPLIES['scrap_shelter:bag:respawn'] = { ok = true, bag = false, x = 298.6, y = -584.4, z = 43.3, h = 70.0 }; PRESSED[38] = true")
lua.execute('T.step(6)')
r = lua.eval('RESURRECT')
ok(r is not None and (r['x'], r['y'], r['z'], r['h']) == (298.6, -584.4, 43.3, 70.0), f'サーバーが教えた場所で、生き返る: {dict(r.items()) if r else None}')
ok(lua.eval('HEALTH_SET') == 200, '体力を、最大にする')
ok([lua.eval(f'FADES[{i}]') for i in range(1, int(lua.eval('#FADES')) + 1)] == ['out', 'in'], '暗転 → 明転')
ok(lua.eval('HIDE') >= 1, '案内を消す')
ok(lua.eval('EVENTS[#EVENTS]') == 'scrap_shelter:client:respawned', '「復活した」を、ほかのリソースにも知らせる(イベント)')
n = len(texts(lua))
lua.execute('T.step(30)')
ok(len(texts(lua)) == n and lua.eval('#CALLS') == 2, '生き返ったあとは、また何も出ない')

# 2回目の死: もう一度、最初から
lua.execute('DEAD = true')
lua.execute('T.step(60)')
ok(len(texts(lua)) == n + 1, '次に死んだときも、また 4 秒あとに案内が出る')

# 寝袋があるときの文
lua = fresh()
lua.execute('HAS_BAG = true; DEAD = true')
lua.execute('T.step(50)')
ok(texts(lua) == [LOCALE_EN['respawn_hint']], f'寝袋があるときは、「寝袋で復活」の文: {texts(lua)}')

# ---- 2. 動かない場合 ------------------------------------------------------------------------------------------------------------
lua = fresh(resources={'qbx_medical': 'started'})
lua.execute('DEAD = true')
lua.execute('T.step(80)')
ok(texts(lua) == [] and any('qbx_medical' in p for p in (lua.eval(f'PRINTED[{i}]') for i in range(1, int(lua.eval('#PRINTED')) + 1))), 'qbx_medical が動いているときは、何もしない(お知らせを 1 行だけ出す)')
lua = fresh(post='Config.Bag.Respawn.Enabled = false')
lua.execute('DEAD = true')
lua.execute('T.step(80)')
ok(texts(lua) == [] and lua.eval('#PRINTED') == 0, 'Respawn.Enabled = false なら、何もしない(お知らせも出さない)')
lua = fresh(post='Config.Bag.Respawn.Delay = 1000')
lua.execute('DEAD = true')
lua.execute('T.step(15)')
ok(len(texts(lua)) == 1, '待ち時間は、設定(Respawn.Delay)')

print(f'{COUNT[0] - len(FAILS)} OK / {len(FAILS)} NG')
sys.exit(1 if FAILS else 0)
