"""scrap_shelter の「集める」のクライアント側(client/gather.lua)を、ox_target / ox_lib / ゲームの関数の偽物(モック)で試験する。
確かめること: ALT の選択肢の登録・調べる流れ(開始 → 進行バー → 終わり → 通知)・やめたとき・サーバーの断りの文・調べ終わった物を隠す・二重操作の防止・リソース停止での後片付け。
ゲームでの見え方・進行バーの動きは、ここでは確かめられない(実機で)。

使い方(lupa が入った Python で):
    python -X utf8 tools/test/test_client_gather.py <リソースのフォルダ>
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
NOTIFIED, CALLS, PROGRESS, ADDED, REMOVED, HANDLERS = {}, {}, {}, {}, {}, {}
MS = 100000
REPLIES = {}                 -- コールバックの返事(名前 → 表)。関数でもよい
PROGRESS_RESULT = true
ON_PROGRESS = nil

function locale(k, ...) local s = LOCALE_EN[k] if not s then return k end if select('#', ...) > 0 then return s:format(...) end return s end
function GetGameTimer() return MS end
function GetCurrentResourceName() return 'scrap_shelter' end
function AddEventHandler(n, cb) HANDLERS[n] = cb end

-- 物: id → { model, x, y, z }
ENT = {
    [10] = { model = 1111, x = 105.0, y = 200.0, z = 30.0 },
    [11] = { model = 1111, x = 120.0, y = 200.0, z = 30.0 },
}
function GetEntityModel(e) return ENT[e].model end
function GetEntityCoords(e) return { x = ENT[e].x, y = ENT[e].y, z = ENT[e].z } end

lib = {
    notify = function(d) NOTIFIED[#NOTIFIED + 1] = d end,
    callback = {
        await = function(name, delay, ...)
            CALLS[#CALLS + 1] = { name = name, args = { ... } }
            local r = REPLIES[name]
            if type(r) == 'function' then return r(...) end
            return r
        end,
    },
    progressCircle = function(d)
        PROGRESS[#PROGRESS + 1] = d
        if ON_PROGRESS then ON_PROGRESS() end
        return PROGRESS_RESULT
    end,
}

exports = {
    ox_target = {
        addModel = function(_, models, options) ADDED[#ADDED + 1] = { models = models, options = options } end,
        removeModel = function(_, models, name) REMOVED[#REMOVED + 1] = { models = models, name = name } end,
    },
}

function T.load(rel)
    local fn, err = load(py_read(rel), '@' .. rel)
    assert(fn, err)
    return fn()
end
'''


def fresh():
    lua = LuaRuntime(unpack_returned_tuples=True, encoding='utf-8')
    g = lua.globals()
    g.LOCALE_EN = lua.table_from(LOCALE_EN)
    g.py_read = lambda rel: (ROOT / rel).read_text(encoding='utf-8')
    lua.execute(PRELUDE)
    lua.execute("T.load('config.lua'); T.load('shared/key.lua'); T.load('client/gather.lua')")
    return lua


def last_note(lua):
    n = int(lua.eval('#NOTIFIED'))
    return (lua.eval(f'NOTIFIED[{n}].description'), lua.eval(f'NOTIFIED[{n}].type')) if n else (None, None)


# ---- 登録 --------------------------------------------------------------------------------------------------------
lua = fresh()
cfg = lua.eval('Config.Gather.Sources')
ok(int(lua.eval('#ADDED')) == 3, f'種類ごとに、ox_target に登録する: {lua.eval("#ADDED")}')
names = sorted(lua.eval(f'ADDED[{i}].options[1].name') for i in range(1, 4))
ok(names == ['scrap_shelter_gather_cardboard', 'scrap_shelter_gather_trash', 'scrap_shelter_gather_wood'], f'選択肢の名前: {names}')
labels = {lua.eval(f'ADDED[{i}].options[1].name'): lua.eval(f'ADDED[{i}].options[1].label') for i in range(1, 4)}
ok(labels['scrap_shelter_gather_cardboard'] == 'Search cardboard' and labels['scrap_shelter_gather_trash'] == 'Look for scrap in the trash', f'ラベルは言語ファイルから: {labels}')
ok(all(lua.eval(f'ADDED[{i}].options[1].distance') == 2.0 for i in range(1, 4)), '調べられる距離は、設定どおり')
ok(lua.eval('ADDED[1].models') is not None and len(list(lua.eval('ADDED[1].models').values())) >= 5, 'モデルの一覧を渡す')

# 選択肢を取り出す(wood)
def option(lua, kind):
    for i in range(1, 4):
        if lua.eval(f'ADDED[{i}].options[1].name') == f'scrap_shelter_gather_{kind}':
            return lua.eval(f'ADDED[{i}].options[1]')


# ---- 成功の流れ ---------------------------------------------------------------------------------------------------
lua = fresh()
wood = option(lua, 'wood')
lua.execute("""
REPLIES['scrap_shelter:gather:start'] = { ok = true, duration = 4500 }
REPLIES['scrap_shelter:gather:finish'] = { ok = true, items = { { label = 'Scrap wood', count = 3 }, { label = 'Duct tape', count = 1 } } }
""")
ok(wood.canInteract(10) is True, '最初は、選択肢が出る')
wood.onSelect(lua.eval("{ entity = 10 }"))
calls = [(lua.eval(f'CALLS[{i}].name')) for i in range(1, int(lua.eval('#CALLS')) + 1)]
ok(calls == ['scrap_shelter:gather:start', 'scrap_shelter:gather:finish'], f'呼び出しの順: {calls}')
args = [lua.eval(f'CALLS[1].args[{i}]') for i in range(1, 6)]
ok(args == ['wood', 1111, 105.0, 200.0, 30.0], f'start に、種類・モデル・座標を送る: {args}')
ok(lua.eval('PROGRESS[1].duration') == 4500 and lua.eval('PROGRESS[1].label') == 'Searching...' and lua.eval('PROGRESS[1].canCancel') is True, '進行バー: サーバーが言った時間・やめられる')
ok(lua.eval('PROGRESS[1].disable.move') is True and lua.eval('PROGRESS[1].anim.clip') == 'player_search', '調べている間は動けない・動きがつく(設定どおり)')
text, kind = last_note(lua)
ok(text == 'You found: Scrap wood x3, Duct tape x1' and kind == 'success', f'見つけた物を知らせる: {text}')
ok(wood.canInteract(10) is False, '調べ終わった物は、選択肢を隠す')
ok(wood.canInteract(11) is True, '別の物は、そのまま出る')
lua.execute(f'MS = MS + {1800 * 1000 + 1}')
ok(wood.canInteract(10) is True, '時間が経てば、また出る')

# ---- 何も見つからなかった --------------------------------------------------------------------------------------------------
lua = fresh()
wood = option(lua, 'wood')
lua.execute("""
REPLIES['scrap_shelter:gather:start'] = { ok = true, duration = 3000 }
REPLIES['scrap_shelter:gather:finish'] = { ok = true, items = {} }
""")
wood.onSelect(lua.eval("{ entity = 10 }"))
text, kind = last_note(lua)
ok(text == 'You found nothing' and kind == 'inform', f'何も出なかったとき: {text}')

# ---- やめた -------------------------------------------------------------------------------------------------------
lua = fresh()
wood = option(lua, 'wood')
lua.execute("""
REPLIES['scrap_shelter:gather:start'] = { ok = true, duration = 4500 }
REPLIES['scrap_shelter:gather:cancel'] = true
PROGRESS_RESULT = false
""")
wood.onSelect(lua.eval("{ entity = 10 }"))
calls = [(lua.eval(f'CALLS[{i}].name')) for i in range(1, int(lua.eval('#CALLS')) + 1)]
ok(calls == ['scrap_shelter:gather:start', 'scrap_shelter:gather:cancel'], f'やめたら、サーバーに知らせて、終わりは呼ばない: {calls}')
ok(last_note(lua)[0] == 'Cancelled', 'やめたことを知らせる')
lua.execute("PROGRESS_RESULT = true; CALLS = {}; REPLIES['scrap_shelter:gather:finish'] = { ok = true, items = {} }")
wood.onSelect(lua.eval("{ entity = 10 }"))
ok(int(lua.eval('#CALLS')) == 2, 'やめたあとは、また調べられる(操作中のまま固まらない)')

# ---- サーバーの断り -------------------------------------------------------------------------------------------------------
expected = {
    'far': 'Too far. Get closer', 'limit': 'You are searching too much. Take a break', 'nochar': 'Choose a character first',
    'invalid': 'You cannot search this', 'unavailable': 'Not ready yet. Please wait a moment', 'busy': 'You are already searching',
    'disabled': 'Searching is turned off right now', 'full': 'Your inventory is full',
}
for reason, message in expected.items():
    lua = fresh()
    wood = option(lua, 'wood')
    lua.execute(f"REPLIES['scrap_shelter:gather:start'] = {{ ok = false, reason = '{reason}' }}")
    wood.onSelect(lua.eval("{ entity = 10 }"))
    text, kind = last_note(lua)
    ok(text == message and kind == 'error' and int(lua.eval('#PROGRESS')) == 0, f'断り「{reason}」: {text}')

lua = fresh()
wood = option(lua, 'wood')
lua.execute("REPLIES['scrap_shelter:gather:start'] = { ok = false, reason = 'cooldown', remaining = 125 }")
wood.onSelect(lua.eval("{ entity = 10 }"))
ok(last_note(lua)[0] == 'Already searched (about 3 min left)', f'「もう調べた」: あと何分: {last_note(lua)[0]}')
ok(wood.canInteract(10) is False, '「もう調べた」と言われた物は、選択肢を隠す')

lua = fresh()
wood = option(lua, 'wood')
lua.execute("REPLIES['scrap_shelter:gather:start'] = nil")
wood.onSelect(lua.eval("{ entity = 10 }"))
ok(last_note(lua)[0] == 'You cannot search this', '返事が無い(サーバーが落ちている等)ときも、落ちずに知らせる')
lua.execute("REPLIES['scrap_shelter:gather:start'] = { ok = true, duration = 1000 }; REPLIES['scrap_shelter:gather:finish'] = { ok = false, reason = 'full' }")
wood.onSelect(lua.eval("{ entity = 10 }"))
ok(last_note(lua)[0] == 'Your inventory is full', '終わりのときの断り(持ち物がいっぱい)も知らせる')

# ---- 二重操作 -------------------------------------------------------------------------------------------------------
lua = fresh()
wood = option(lua, 'wood')
lua.execute("""
REPLIES['scrap_shelter:gather:start'] = { ok = true, duration = 4500 }
REPLIES['scrap_shelter:gather:finish'] = { ok = true, items = {} }
""")
lua.execute("ON_PROGRESS = function() AGAIN() end")
inner = {}
lua.globals().AGAIN = lambda: (inner.__setitem__('canInteract', wood.canInteract(11)), wood.onSelect(lua.eval("{ entity = 11 }")))
wood.onSelect(lua.eval("{ entity = 10 }"))
starts = [i for i in range(1, int(lua.eval('#CALLS')) + 1) if lua.eval(f'CALLS[{i}].name') == 'scrap_shelter:gather:start']
ok(len(starts) == 1, f'調べている最中の、もう一度の操作は無視する: start {len(starts)} 回')
ok(inner['canInteract'] is False, '調べている最中は、ほかの選択肢も隠す')

# ---- 停止 -------------------------------------------------------------------------------------------------------
lua = fresh()
lua.execute("HANDLERS['onResourceStop']('other_resource')")
ok(int(lua.eval('#REMOVED')) == 0, '他のリソースの停止では、何もしない')
lua.execute("HANDLERS['onResourceStop']('scrap_shelter')")
ok(int(lua.eval('#REMOVED')) == 3, 'このリソースの停止で、ox_target の選択肢を全部外す')

# ---- 設定で無効 ---------------------------------------------------------------------------------------------------
lua = LuaRuntime(unpack_returned_tuples=True, encoding='utf-8')
g = lua.globals()
g.LOCALE_EN = lua.table_from(LOCALE_EN)
g.py_read = lambda rel: (ROOT / rel).read_text(encoding='utf-8')
lua.execute(PRELUDE)
lua.execute("T.load('config.lua'); Config.Gather.Enabled = false; T.load('shared/key.lua'); T.load('client/gather.lua')")
ok(int(lua.eval('#ADDED')) == 0, 'Config.Gather.Enabled = false なら、選択肢を登録しない')

print(f'{COUNT[0] - len(FAILS)} OK / {len(FAILS)} NG')
sys.exit(1 if FAILS else 0)
