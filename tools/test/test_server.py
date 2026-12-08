"""scrap_shelter のサーバー側(bridge・管理者コマンド・依存の確認)を、FiveM / Qbox / ox_lib / ox_inventory の偽物(モック)で動かして試験する。
FiveM のサーバー(ゲーム)は使わない。fxmanifest.lua の server_scripts の順に、ファイルを読み込む。

使い方(lupa が入った Python で):
    python -X utf8 tools/test/test_server.py <リソースのフォルダ>
"""
import json
import re
import sys
from pathlib import Path

from lupa import LuaRuntime

ROOT = Path(sys.argv[1]).resolve()
FAILS = []
COUNT = [0]


def pair(r):
    """Lua の戻り値(1 つなら値そのもの、2 つなら tuple)を (a, b) にそろえる"""
    return r if isinstance(r, tuple) else (r, None)


def ok(cond, msg):
    COUNT[0] += 1
    if not cond:
        FAILS.append(msg)
        print('NG:', msg)


manifest = (ROOT / 'fxmanifest.lua').read_text(encoding='utf-8')
LOCALE_EN = json.loads((ROOT / 'locales' / 'en.json').read_text(encoding='utf-8'))

# fxmanifest.lua の server_scripts / shared_scripts(@ で始まる外部のものは除く)を、書いてある順に
def block(name):
    m = re.search(r'^' + name + r'\s*\{(.*?)^\}', manifest, re.S | re.M)
    return [s for s in re.findall(r"'([^']+)'", re.sub(r'--.*', '', m.group(1))) if not s.startswith('@')] if m else []


SHARED, SERVER = block('shared_scripts'), block('server_scripts')
DB_FILES = {'server/db.lua', 'server/gather.lua', 'server/build.lua', 'server/objects.lua', 'server/bag.lua', 'server/damage.lua', 'server/fire.lua', 'server/boot.lua'}

PRELUDE = r'''
T = {}
PRINTED, EVENTS, CMDS, HANDLERS, NETHANDLERS = {}, {}, {}, {}, {}
RES, PLAYERS, ACES = {}, {}, {}
INV, ADDED, REMOVED, STASHES, ITEMS = {}, {}, {}, {}, {}
OPENED, CANCARRY, ADDOK = nil, true, true

function print(...)
    local t = {}
    for i = 1, select('#', ...) do t[#t + 1] = tostring((select(i, ...))) end
    PRINTED[#PRINTED + 1] = table.concat(t, '\t')
end

function locale(k, ...)
    local s = LOCALE_EN[k]
    if not s then return k end
    if select('#', ...) > 0 then return s:format(...) end
    return s
end

function GetResourceState(n) return RES[n] and RES[n].state or 'missing' end
function GetResourceMetadata(n, key) if key == 'version' then return RES[n] and RES[n].version end end
function GetCurrentResourceName() return 'scrap_shelter' end

lib = {}
function lib.addCommand(name, props, cb) CMDS[name] = { props = props, cb = cb } end
function lib.notify() end
function lib.requestModel() return true end
-- ox_lib の lib.checkDependency と同じ結果(現在の版が最低の版以上なら true。読めない版は false)
function lib.checkDependency(resource, minimumVersion)
    local cur = GetResourceMetadata(resource, 'version')
    cur = cur and cur:match('%d+%.%d+%.%d+')
    if not cur then return false, 'unknown' end
    local a, b = {}, {}
    for n in cur:gmatch('%d+') do a[#a + 1] = tonumber(n) end
    for n in minimumVersion:gmatch('%d+') do b[#b + 1] = tonumber(n) end
    for i = 1, 3 do
        if a[i] ~= b[i] then return a[i] > b[i], nil end
    end
    return true
end

function CreateThread(fn) fn() end
function Wait() end
function AddEventHandler(n, cb) HANDLERS[n] = cb end
function RegisterNetEvent(n, cb) NETHANDLERS[n] = cb end
function TriggerClientEvent(n, target, ...) EVENTS[#EVENTS + 1] = { n, target, ... } end
function IsPlayerAceAllowed(src, ace) return ACES[tostring(src) .. ':' .. ace] == true end
function GetPlayerName(src) return PLAYERS[src] and PLAYERS[src].name end
function GetPlayerIdentifierByType(src, t) return PLAYERS[src] and PLAYERS[src][t] end

exports = {}
exports.qbx_core = {
    GetPlayer = function(_, src)
        local p = PLAYERS[src]
        return p and p.qbx and { PlayerData = p.qbx } or nil
    end,
}
exports.ox_inventory = {
    Search = function(_, src, kind, item) return INV[src] and INV[src][item] or 0 end,
    CanCarryItem = function() return CANCARRY end,
    AddItem = function(_, src, item, count, md) ADDED[#ADDED + 1] = { src, item, count, md } return ADDOK end,
    RemoveItem = function(_, src, item, count) REMOVED[#REMOVED + 1] = { src, item, count } return true end,
    Items = function(_, item) return ITEMS[item] end,
    RegisterStash = function(_, id, label, slots, weight) STASHES[id] = { label, slots, weight } end,
    forceOpenInventory = function(_, src, kind, id) OPENED = { src, kind, id } return true end,
}

-- 実験的な bridge 用(QBCore / ESX の形の偽物)
exports['qb-core'] = {
    GetCoreObject = function()
        return { Functions = { GetPlayer = function(src)
            local p = PLAYERS[src]
            return p and p.qbcore and { PlayerData = p.qbcore } or nil
        end } }
    end,
}
exports['es_extended'] = {
    getSharedObject = function()
        return { GetPlayerFromId = function(src)
            local p = PLAYERS[src]
            if not p or not p.esx then return nil end
            return { getIdentifier = function() return p.esx.id end, getName = function() return p.esx.name end,
                     getJob = function() return p.esx.job end }
        end }
    end,
}

function T.load(rel)
    local src = py_read(rel)
    local fn, err = load(src, '@' .. rel)
    assert(fn, err)
    return fn()
end

function T.printed(pattern)
    for _, l in ipairs(PRINTED) do
        if l:find(pattern, 1, true) then return true end
    end
    return false
end
'''

TESTED = {'ox_lib': '3.43.0', 'ox_inventory': '2.48.1', 'oxmysql': '2.14.4', 'ox_target': '1.18.1', 'qbx_core': '1.24.1'}


def fresh(setup='', started=('qbx_core', 'ox_inventory', 'ox_lib', 'oxmysql', 'ox_target'), versions=None, config_override='', load_server_main=True):
    """新しい Lua を作り、モックを用意して、fxmanifest の順に読み込む。setup は、読み込みの前に実行する Lua"""
    lua = LuaRuntime(unpack_returned_tuples=True, encoding='utf-8')
    g = lua.globals()
    g.py_read = lambda rel: (ROOT / rel).read_text(encoding='utf-8')
    g.LOCALE_EN = lua.table_from(LOCALE_EN)
    lua.execute(PRELUDE)

    ver = dict(TESTED)
    ver.update(versions or {})

    for name in started:
        lua.execute(f"RES['{name}'] = {{ state = 'started', version = '{ver.get(name, '1.0.0')}' }}")

    # このリソース自身の版は、fxmanifest.lua から(本物の GetResourceMetadata と同じ)
    own = re.search(r"^version\s+'([^']+)'", manifest, re.M).group(1)
    lua.execute(f"RES['scrap_shelter'] = {{ state = 'started', version = '{own}' }}")

    lua.execute("""
        PLAYERS[1] = { name = 'tarou', license = 'license:abc123', qbx = { citizenid = 'AB12CD34', charinfo = { firstname = 'Taro', lastname = 'Yamada' }, job = { name = 'police', grade = { level = 2 } } } }
        PLAYERS[2] = { name = 'hanako', license = 'license:def456' }
        PLAYERS[3] = { name = '^1Bad~r~Name', license = 'license:ghi789', qbx = { citizenid = 'a-b c', charinfo = { firstname = '^1Bad', lastname = '~r~Name' } } }
        INV[1] = { cardboard = 5 }
        ITEMS.cardboard = { label = 'Cardboard' }
    """)
    lua.execute(setup)

    for rel in SHARED:
        lua.execute(f"T.load('{rel}')")

    if config_override:
        lua.execute(config_override)

    for rel in SERVER:
        if rel == 'server/main.lua' and not load_server_main:
            continue

        if rel in DB_FILES:         # データベースを使うファイルは、test_gather.py(本物の MariaDB)で試す
            continue
        lua.execute(f"T.load('{rel}')")

    return lua


# ---- 0. 準備(fxmanifest の確認) ----------------------------------------------------------------------------------
ok(SHARED == ['config.lua', 'shared/key.lua', 'shared/grid.lua'], f'shared_scripts: {SHARED}')
ok(SERVER[0] == 'bridge/init.lua' and SERVER[-1] == 'server/main.lua', f'server_scripts の順: {SERVER}')
ok(all((ROOT / f).exists() for f in SHARED + SERVER), '書いてあるファイルが全部ある')
ok("ox_lib 'locale'" in manifest, "fxmanifest に ox_lib 'locale'")

# ---- 1. Qbox + ox_inventory(自動) -------------------------------------------------------------------------------
lua = fresh()
B = lua.eval('Bridge')
ok(B.fwName == 'qbox' and B.invName == 'ox_inventory', f'自動で qbox / ox_inventory: {B.fwName} / {B.invName}')
ok(lua.eval("T.printed('Framework: qbox / Inventory: ox_inventory')"), '選んだ結果を出す')
ok(B.playerKey(1) == 'AB12CD34', f'playerKey(Qbox) = citizenid: {B.playerKey(1)}')
ok(B.playerKey(2) is None, 'キャラクターを選んでいない人は nil')
ok(B.playerKey(3) == 'a_b_c', f'英数字以外は _ にする: {B.playerKey(3)}')
ok(B.playerName(1) == 'Taro Yamada', f'playerName: {B.playerName(1)}')
ok('^' not in B.playerName(3) and '~' not in B.playerName(3), f'表示名から、色の記号(^ ~)を取る: {B.playerName(3)}')
ok(B.playerName(2) == 'hanako', 'キャラクター無しは GetPlayerName')
job = B.job(1)
ok(job is not None and job.name == 'police' and job.grade == 2, 'job')
ok(B.job(2) is None, '職業なしは nil')

# 持ち物
ok(B.itemCount(1, 'cardboard') == 5, 'itemCount')
ok(B.itemCount(1, 'nothing') == 0, 'itemCount 無し = 0')
ok(B.canCarry(1, 'cardboard', 3) is True, 'canCarry')
good, why = pair(B.giveItem(1, 'cardboard', 3, lua.eval("{ a = 1 }")))
added = lua.eval('ADDED')
ok(good is True and why is None and added[1][2] == 'cardboard' and added[1][3] == 3, 'giveItem 成功')
lua.execute('CANCARRY = false')
good, why = pair(B.giveItem(1, 'cardboard', 3))
ok(good is False and why == LOCALE_EN['item_full'], f'持ちきれない: {why}')
lua.execute('CANCARRY = true; ADDOK = false')
good, why = pair(B.giveItem(1, 'cardboard', 1))
ok(good is False and why == LOCALE_EN['item_failed'], f'追加に失敗: {why}')
lua.execute('ADDOK = true')
ok(B.removeItem(1, 'cardboard', 2) is True and lua.eval('REMOVED')[1][3] == 2, 'removeItem')
ok(B.itemLabel('cardboard') == 'Cardboard' and B.itemLabel('zzz') == 'zzz', 'itemLabel(無ければ名前)')
B.registerStash('shelter_1', 'Shelter', 20, 50000)
st = lua.eval("STASHES['shelter_1']")
ok(st is not None and st[2] == 20 and st[3] == 50000, 'registerStash')
ok(B.openStash(1, 'shelter_1') is True and lua.eval('OPENED')[3] == 'shelter_1', 'openStash')

# アイテムを使う(ox_inventory の標準のイベント)
lua.execute("USED = nil; Bridge.onItemUse(function(src, name, slot, md) USED = { src, name, slot } end)")
lua.execute("HANDLERS['ox_inventory:usedItem'](1, 'shelter_floor', 4, nil)")
used = lua.eval('USED')
ok(used is not None and used[1] == 1 and used[2] == 'shelter_floor' and used[3] == 4, 'onItemUse')

# 通知(ox_lib の標準)
B.notify(1, 'hello', 'success')
ev = lua.eval('EVENTS[#EVENTS]')
ok(ev[1] == 'ox_lib:notify' and ev[2] == 1 and ev[3].description == 'hello' and ev[3].type == 'success' and ev[3].title == LOCALE_EN['title'], '通知は ox_lib:notify')

# ---- 2. フレームワーク無し → standalone -----------------------------------------------------------------------------
lua = fresh(started=('ox_inventory', 'ox_lib', 'oxmysql', 'ox_target'))
B = lua.eval('Bridge')
ok(B.fwName == 'standalone', f'フレームワーク無しは standalone: {B.fwName}')
ok(lua.eval("T.printed('running standalone')"), 'standalone を知らせる')
ok(B.playerKey(2) == 'license_def456', f'license で区別: {B.playerKey(2)}')
ok(B.job(2) is None, 'standalone に職業は無い')

# ---- 3. 指定のフレームワークが起動していない -------------------------------------------------------------------------
lua = fresh(setup="", started=('ox_inventory', 'ox_lib', 'oxmysql', 'ox_target'), config_override="Config.Framework = 'esx'")
# config を読んだあとで書き換えたので、選び直す
lua.execute("Bridge.select(true)")
ok(lua.eval('Bridge.fw') is None, '指定した esx が起動していなければ選ばない')

# ---- 4. インベントリ無し -------------------------------------------------------------------------------------------
lua = fresh(started=('qbx_core', 'ox_lib', 'oxmysql', 'ox_target'))
B = lua.eval('Bridge')
ok(B.invName is None, 'ox_inventory が無ければ inv は無し')
ok(lua.eval("T.printed('No inventory')"), 'インベントリが無いことをはっきり知らせる')
good, why = pair(B.giveItem(1, 'cardboard', 1))
ok(good is False and why == LOCALE_EN['item_failed'], 'インベントリ無しで giveItem は失敗')
ok(B.itemCount(1, 'cardboard') == 0 and B.canCarry(1, 'cardboard') is False, 'インベントリ無しでも落ちない')

# ---- 5. 実験的な bridge(QBCore / ESX。モックでの形の確認だけ。実機は未検証) --------------------------------------------
setup = """
PLAYERS[1].qbcore = { citizenid = 'QB777', charinfo = { firstname = 'Q', lastname = 'B' }, job = { name = 'mech', grade = { level = 3 } } }
PLAYERS[1].esx = { id = 'char1:abcdef', name = 'Es Ex', job = { name = 'taxi', grade = '4' } }
"""
lua = fresh(setup=setup, started=('qb-core', 'ox_inventory', 'ox_lib', 'oxmysql', 'ox_target'))
B = lua.eval('Bridge')
ok(B.fwName == 'qbcore' and B.playerKey(1) == 'QB777' and B.job(1).grade == 3 and B.playerName(1) == 'Q B', 'qbcore(実験的・モック)')
lua = fresh(setup=setup, started=('es_extended', 'ox_inventory', 'ox_lib', 'oxmysql', 'ox_target'))
B = lua.eval('Bridge')
ok(B.fwName == 'esx' and B.playerKey(1) == 'char1_abcdef' and B.job(1).grade == 4 and B.playerName(1) == 'Es Ex', 'esx(実験的・モック)')
lua = fresh(setup=setup, started=('qb-core', 'qbx_core', 'ox_inventory', 'ox_lib', 'oxmysql', 'ox_target'))
ok(lua.eval('Bridge.fwName') == 'qbox', 'qbx_core と qb-core の両方があれば Qbox を先に選ぶ')

# ---- 6. 管理者コマンドと、結果の受け取り ----------------------------------------------------------------------------------
lua = fresh()
cmd = lua.eval("CMDS['scrap_modelcheck']")
ok(cmd is not None, 'コマンドを登録する')
ok(cmd.props.restricted == 'group.admin', f'権限は標準の group.admin(ox_lib が ACE を足す): {cmd.props.restricted}')
ok(cmd.props.help == LOCALE_EN['cmd_modelcheck_help'], 'help は言語ファイルから')

lua.execute("CMDS['scrap_modelcheck'].cb(0, {}, '')")
ok(lua.eval("T.printed('for use in game')") and lua.eval('#EVENTS') == 0, 'コンソールからは、ゲームの中で使うよう知らせるだけ')
lua.execute("CMDS['scrap_modelcheck'].cb(5, {}, '')")
ev = lua.eval('EVENTS[#EVENTS]')
ok(ev[1] == 'scrap_shelter:client:modelcheck' and ev[2] == 5, '管理者のクライアントに調べさせる')

lua.execute("PRINTED = {}")
lua.execute("source = 9; NETHANDLERS['scrap_shelter:server:modelReport']({ 'x' })")
ok(lua.eval('#PRINTED') == 0, '権限の無い人の報告は無視する')
lua.execute("ACES['5:command.scrap_modelcheck'] = true")
lua.execute("source = 5; NETHANDLERS['scrap_shelter:server:modelReport']({ 'line one', 12345, string.rep('x', 500) })")
printed = [lua.eval(f'PRINTED[{i}]') for i in range(1, int(lua.eval('#PRINTED')) + 1)]
ok(len(printed) == 3 and 'Model check result (player 5)' in printed[0] and printed[1] == 'line one' and len(printed[2]) == 160, f'管理者の報告は、文字列だけ・160 字までで、ログに出す: {printed!r}')
lua.execute("PRINTED = {}")
lua.execute("local t = {}; for i = 1, 301 do t[i] = 'a' end; source = 5; NETHANDLERS['scrap_shelter:server:modelReport'](t)")
ok(lua.eval('#PRINTED') == 0, '301 行以上は受け付けない')
lua.execute("source = 5; NETHANDLERS['scrap_shelter:server:modelReport']('not a table')")
ok(lua.eval('#PRINTED') == 0, '表以外は受け付けない')

# 展示場(/scrap_show)
lua = fresh()
show = lua.eval("CMDS['scrap_show']")
ok(show is not None and show.props.restricted == 'group.admin', '/scrap_show も、標準の group.admin')
ok(show.props.params[1].name == 'set' and show.props.params[1].optional is True, '/scrap_show の引数 set は、省略できる')
lua.execute("EVENTS = {}; CMDS['scrap_show'].cb(5, { set = 'gather' }, '')")
ev = lua.eval('EVENTS[#EVENTS]')
ok(ev[1] == 'scrap_shelter:client:show' and ev[2] == 5 and ev[3] == 'gather', '/scrap_show gather: クライアントに set を渡す')
lua.execute("EVENTS = {}; CMDS['scrap_show'].cb(5, {}, '')")
ev = lua.eval('EVENTS[#EVENTS]')
ok(ev[1] == 'scrap_shelter:client:show' and ev[3] is None, '/scrap_show(引数なし): set は nil(クライアントが pieces にする)')
lua.execute("EVENTS = {}; PRINTED = {}; CMDS['scrap_show'].cb(0, {}, '')")
ok(lua.eval('#EVENTS') == 0 and lua.eval("T.printed('for use in game')"), 'コンソールからは使えない')
# show だけの権限でも、報告は受け取る(modelcheck の権限が無くても)
lua.execute("PRINTED = {}; ACES['7:command.scrap_show'] = true; source = 7; NETHANDLERS['scrap_shelter:server:modelReport']({ 'x' })")
ok(lua.eval('#PRINTED') == 2, '/scrap_show の権限だけでも、報告を受け取る')

# 試験用の /scrap_give(このリソースのアイテムだけ渡せる)
lua = fresh()
give = lua.eval("CMDS['scrap_give']")
ok(give is not None and give.props.restricted == 'group.admin', '/scrap_give も、標準の group.admin')
ok([give.props.params[i].name for i in (1, 2, 3)] == ['item', 'count', 'target'] and give.props.params[2].optional is True and give.props.params[3].optional is True, '/scrap_give の引数: item / count(省略可)/ target(省略可)')


def last_note():
    n = lua.eval('#EVENTS')
    e = lua.eval(f'EVENTS[{n}]')
    return (e[3].description, e[3].type) if e and e[1] == 'ox_lib:notify' else (None, None)


lua.execute("ADDED = {}; EVENTS = {}; CMDS['scrap_give'].cb(1, { item = 'shelter_floor', count = 3 }, '')")
added = lua.eval('ADDED')
ok(len(added) == 1 and added[1][1] == 1 and added[1][2] == 'shelter_floor' and added[1][3] == 3, f'自分に、部品を渡せる: {[added[1][i] for i in (1, 2, 3)] if len(added) else None}')
ok(last_note() == ('Gave player 1 shelter_floor x3', 'success'), f'渡したことを知らせる: {last_note()}')
for raw, expect in ((1000, 100), (0, 1), (-5, 1), (2.7, 2), (None, 1)):
    lua.execute("ADDED = {}")
    lua.execute(f"CMDS['scrap_give'].cb(1, {{ item = 'cardboard', count = {'nil' if raw is None else raw} }}, '')")
    ok(lua.eval('ADDED')[1][3] == expect, f'個数 {raw} → {expect} 個(1〜100 に収める): {lua.eval("ADDED")[1][3]}')
lua.execute("ADDED = {}; EVENTS = {}; CMDS['scrap_give'].cb(1, { item = 'prop_dumpster_01a', count = 1 }, '')")
ok(len(lua.eval('ADDED')) == 0 and last_note()[1] == 'error' and 'shelter_floor' in last_note()[0] and 'cardboard' in last_note()[0], f'このリソースのアイテム以外は、渡さない(渡せる物を案内する): {last_note()}')
lua.execute("ADDED = {}; CMDS['scrap_give'].cb(1, { item = 'WEAPON_PISTOL', count = 1 }, '')")
ok(len(lua.eval('ADDED')) == 0, '武器など、ほかのアイテムは渡せない')
lua.execute("ADDED = {}; CMDS['scrap_give'].cb(1, { item = 'scrapmetal', count = 2, target = 2 }, '')")
ok(lua.eval('ADDED')[1][1] == 2 and lua.eval('ADDED')[1][2] == 'scrapmetal', '別の人に渡せる(標準の scrapmetal も、素材なので渡せる)')
lua.execute("ADDED = {}; PRINTED = {}; CMDS['scrap_give'].cb(0, { item = 'duct_tape' }, '')")
ok(len(lua.eval('ADDED')) == 0 and lua.eval("T.printed('for use in game')"), 'コンソールから、対象なしでは渡さない')
lua.execute("ADDED = {}; PRINTED = {}; CMDS['scrap_give'].cb(0, { item = 'duct_tape', count = 4, target = 2 }, '')")
ok(lua.eval('ADDED')[1][1] == 2 and lua.eval("T.printed('Gave player 2 duct_tape x4')"), 'コンソールからは、対象を指定すれば渡せる(結果は、コンソールに出す)')
lua.execute("ADDED = {}; EVENTS = {}; CANCARRY = false; CMDS['scrap_give'].cb(1, { item = 'cardboard', count = 1 }, '')")
ok(last_note() == ('Could not give it (inventory full, or the item is missing in ox_inventory)', 'error'), f'持ち物がいっぱいなら、そう知らせる: {last_note()}')

# 権限の変更(Config.AdminPrincipal)
lua = fresh(config_override="Config.AdminPrincipal = 'group.moderator'")
ok(lua.eval("CMDS['scrap_modelcheck'].props.restricted") == 'group.moderator', 'Config.AdminPrincipal で権限を変えられる')
ok(lua.eval("CMDS['scrap_show'].props.restricted") == 'group.moderator', '/scrap_show も、Config.AdminPrincipal に従う')

# ---- 7. 依存の確認 ---------------------------------------------------------------------------------------------------
lua = fresh()
ok(not lua.eval("T.printed('tested with')") and not lua.eval("T.printed('missing')"), '確かめた版どおりなら、何も言わない')
own_version = re.search(r"^version\s+'([^']+)'", manifest, re.M).group(1)
ok(lua.eval(f"T.printed('v{own_version} started')"), f'起動の知らせ(版 {own_version})')
lua = fresh(versions={'ox_lib': '3.20.1'})
ok(lua.eval("T.printed('ox_lib is 3.20.1 (tested with 3.43.0)')"), '古い版を知らせる')
lua = fresh(versions={'ox_lib': '3.50.0'})
ok(not lua.eval("T.printed('tested with')"), '新しい版は、何も言わない')
lua = fresh(started=('qbx_core', 'ox_lib', 'oxmysql'))
ok(lua.eval("T.printed(\"Required resource 'ox_target' is missing\")") and lua.eval("T.printed(\"Required resource 'ox_inventory' is missing\")"), '必須のリソースが無ければ知らせる')
lua = fresh(started=('ox_inventory', 'ox_lib', 'oxmysql', 'ox_target'))
ok(not lua.eval("T.printed(\"'qbx_core' is missing\")"), 'qbx_core は、任意(無くても何も言わない)')

print(f'{COUNT[0] - len(FAILS)} OK / {len(FAILS)} NG')
sys.exit(1 if FAILS else 0)
