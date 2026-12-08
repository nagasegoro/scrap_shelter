"""scrap_shelter の火の見た目(client/fire.lua)を、ゲームの関数の偽物(モック)で、1 フレームずつ動かして確かめる。
確かめること: サーバーの知らせで火を出す・消す・近い火だけ出す・遠ざかると消す・上限・一覧(接続したとき)・止めたら全部消す。
火の見た目・燃え方は、ここでは確かめられない(実機で)。

使い方(lupa が入った Python で):
    python -X utf8 tools/test/test_client_fire.py <リソースのフォルダ>
"""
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


PRELUDE = r'''
T = {}
NET, HANDLERS = {}, {}
POS = { x = 0.0, y = 0.0, z = 0.0 }
STARTED, REMOVED, NEXT, GROUND = {}, {}, 0, true
cache = { ped = 1 }
function GetEntityCoords() return POS end
function GetCurrentResourceName() return 'scrap_shelter' end
function GetGroundZFor_3dCoord(x, y, z) if GROUND then return true, 0.05 end return false, 0.0 end
function StartScriptFire(x, y, z, children, gas) NEXT = NEXT + 1 STARTED[NEXT] = { x = x, y = y, z = z, children = children, gas = gas } return NEXT end
function RemoveScriptFire(h) REMOVED[#REMOVED + 1] = h end
function RegisterNetEvent(n, cb) NET[n] = cb end
function AddEventHandler(n, cb) HANDLERS[n] = cb end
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
function T.load(rel)
    local fn, err = load(py_read(rel), '@' .. rel)
    assert(fn, err)
    return fn()
end
PREVIOUS_SYNCED = 0
ScrapBuild = { onSync = function(res) PREVIOUS_SYNCED = PREVIOUS_SYNCED + 1 end }
'''


def fresh(post=''):
    lua = LuaRuntime(unpack_returned_tuples=True, encoding='utf-8')
    lua.globals().py_read = lambda rel: (ROOT / rel).read_text(encoding='utf-8')
    lua.execute(PRELUDE)
    lua.execute("T.load('config.lua')")

    if post:
        lua.execute(post)

    lua.execute("T.load('client/fire.lua')")
    lua.execute('T.step(1)')
    return lua


def started(lua):
    return int(lua.eval('NEXT'))


# ---- 1. サーバーの知らせ ---------------------------------------------------------------------------------------------------------
lua = fresh()
lua.execute("NET['scrap_shelter:client:fire:start']('o:5', 3.0, 4.0, 1.0)")
ok(started(lua) == 1, '近い火の知らせで、火を出す')
s = lua.eval('STARTED[1]')
ok((s['x'], s['y']) == (3.0, 4.0) and s['z'] == 0.05 and s['children'] == 6 and s['gas'] is False, f'位置は、地面の高さ(見つかれば)・火の大きさは設定(6)・ガスの火ではない: {dict(s.items())}')
lua.execute("NET['scrap_shelter:client:fire:start']('o:5', 3.0, 4.0, 1.0)")
ok(started(lua) == 2 and int(lua.eval('#REMOVED')) == 1, '同じ物の知らせが、また来たら、前の火を消して、出し直す(重ならない)')
lua.execute("NET['scrap_shelter:client:fire:stop']('o:5')")
ok(int(lua.eval('#REMOVED')) == 2 and lua.eval('REMOVED[2]') == 2, '消えた知らせで、その火を消す')
lua.execute("NET['scrap_shelter:client:fire:stop']('o:5'); NET['scrap_shelter:client:fire:stop']('nothing')")
ok(int(lua.eval('#REMOVED')) == 2, '無い物の知らせは、何もしない')
for bad in ("nil, 1, 2, 3", "'k', 'a', 2, 3", "'k', 1, nil, 3", "5, 1, 2, 3"):
    lua.execute(f"NET['scrap_shelter:client:fire:start']({bad})")
ok(started(lua) == 2, '変な知らせは、無視する(止まらない)')
lua = fresh()
lua.execute("GROUND = false; NET['scrap_shelter:client:fire:start']('p:1', 1.0, 2.0, 1.5)")
ok(lua.eval('STARTED[1].z') == 1.5, '地面の高さが分からないときは、知らせの高さ')

# ---- 2. 近い・遠い ---------------------------------------------------------------------------------------------------------------------
lua = fresh()
lua.execute("NET['scrap_shelter:client:fire:start']('o:1', 300.0, 0.0, 1.0)")
ok(started(lua) == 0, '遠い(120 m より先)火は、出さない')
lua.execute("POS.x = 250.0")
for _ in range(2):
    lua.execute('T.step(1)')
ok(started(lua) == 1, '近づいたら(50 m)、2 秒ごとの見回りで、出す')
lua.execute("POS.x = -100.0")
lua.execute('T.step(1)')
ok(int(lua.eval('#REMOVED')) == 1, '遠ざかったら、消す')
lua.execute("POS.x = 250.0")
lua.execute('T.step(1)')
ok(started(lua) == 2, 'また近づけば、出す')

# ---- 3. 上限 -------------------------------------------------------------------------------------------------------------------------------
lua = fresh('Config.Fire.MaxVisual = 3')
for i in range(5):
    lua.execute(f"NET['scrap_shelter:client:fire:start']('o:{i}', {i}.0, 0.0, 1.0)")
ok(started(lua) == 3, '出す火は、MaxVisual(3)まで(ゲームの火の上限を超えない)')
lua.execute("NET['scrap_shelter:client:fire:stop']('o:0')")
lua.execute('T.step(1)')
ok(started(lua) == 4, '1 つ消えたら、順番待ちの火を、見回りで出す')

# ---- 4. 一覧(接続・同期)-----------------------------------------------------------------------------------------------------------------
lua = fresh()
lua.execute("NET['scrap_shelter:client:fire:start']('o:9', 1.0, 1.0, 1.0)")
lua.execute("ScrapBuild.onSync({ fires = { { key = 'o:1', x = 2.0, y = 2.0, z = 1.0 }, { key = 'p:2', x = 3.0, y = 3.0, z = 1.0 } } })")
ok(lua.eval('PREVIOUS_SYNCED') == 1, '前からある onSync(壁・寝袋の一覧)も、そのまま呼ぶ')
ok(started(lua) == 3 and int(lua.eval('#REMOVED')) == 1, '一覧を受け取ったら、古い火を全部消して、一覧の火だけ出す')
lua.execute("ScrapBuild.onSync({})")
ok(int(lua.eval('#REMOVED')) == 3, '一覧に火が無ければ、全部消える(`fires` が無くても止まらない)')

# ---- 5. 止める ---------------------------------------------------------------------------------------------------------------------------------
lua = fresh()
lua.execute("NET['scrap_shelter:client:fire:start']('o:1', 1.0, 1.0, 1.0); NET['scrap_shelter:client:fire:start']('o:2', 2.0, 1.0, 1.0)")
lua.execute("HANDLERS['onResourceStop']('other_resource')")
ok(int(lua.eval('#REMOVED')) == 0, 'ほかのリソースが止まっても、何もしない')
lua.execute("HANDLERS['onResourceStop']('scrap_shelter')")
ok(int(lua.eval('#REMOVED')) == 2, 'このリソースが止まったら、出した火を全部消す')

print(f'{COUNT[0] - len(FAILS)} OK / {len(FAILS)} NG')
sys.exit(1 if FAILS else 0)
