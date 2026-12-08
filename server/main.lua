-- scrap_shelter / server / main.lua
-- 立ち上げの段階(v0.0.x)。いまあるのは、起動の知らせ・依存の確認・管理者の道具(/scrap_modelcheck)だけ。
-- 標準を使う: コマンドと権限 = ox_lib の lib.addCommand(restricted の ACE を、起動時に ox_lib が自動で足す)/ 言語 = ox_lib の locale / 人・持ち物 = bridge/。

local RESOURCE = GetCurrentResourceName()
local VERSION = GetResourceMetadata(RESOURCE, 'version', 0) or '?'

-- 動作を確かめた版(この PC のサーバー)。これより古いものは、動かない所があるかもしれない(確かめていない)ので、知らせる(止めはしない)。
-- { 名前, 確かめた版, 必須か }
local TESTED_WITH = {
    { 'ox_lib', '3.43.0', true },
    { 'ox_inventory', '2.48.1', true },
    { 'oxmysql', '2.14.4', true },
    { 'ox_target', '1.18.1', true },
    { 'qbx_core', '1.24.1', false },       -- Qbox を使うときだけ
}

local function checkDependencies()
    for _, dep in ipairs(TESTED_WITH) do
        local name, tested, required = dep[1], dep[2], dep[3]
        local state = GetResourceState(name)

        if state == 'missing' or state == 'unknown' then
            if required then
                print(('^1%s^0'):format(locale('dep_missing', name)))
            end
        else
            local current = GetResourceMetadata(name, 'version', 0) or '?'
            local ok = lib.checkDependency(name, tested)

            if not ok then
                print(('^3%s^0'):format(locale('dep_old', name, current, tested)))
            end
        end
    end
end

CreateThread(function()
    print(locale('started', VERSION))
    checkDependencies()
end)

-- ---- 管理者の道具(開発用): モデルの確認・展示場 -----------------------------------------------------------------------------
-- /scrap_modelcheck: 管理者のクライアントが、候補のモデルがゲームにあるかと寸法を調べ、結果を、サーバーのログに送ってくる。
-- /scrap_show [pieces|gather]: 部品に使えそうな物・集める物を、自分の前に並べて、見て・歩いて確かめる(寸法と、原点からの箱の位置も、ログに送る)。
-- 権限は、ox_lib が付ける ACE「command.<コマンド名>」(Config.AdminPrincipal = 既定 group.admin に与えられる)。サーバーでも、報告を受け取るときに、同じ ACE を確かめる。

local COMMAND = 'scrap_modelcheck'
local SHOW_COMMAND = 'scrap_show'
local BENCH_COMMAND = 'scrap_benchpos'
local ADMIN = Config.AdminPrincipal or 'group.admin'
local MAX_LINES, MAX_WIDTH = 300, 160

local function isAdmin(src)
    return IsPlayerAceAllowed(src, 'command.' .. COMMAND) or IsPlayerAceAllowed(src, 'command.' .. SHOW_COMMAND) or IsPlayerAceAllowed(src, 'command.' .. BENCH_COMMAND)
end

lib.addCommand(COMMAND, {
    help = locale('cmd_modelcheck_help'),
    restricted = ADMIN,
}, function(source)
    if source == 0 then
        return print(locale('cmd_ingame_only'))
    end

    TriggerClientEvent('scrap_shelter:client:modelcheck', source)
end)

lib.addCommand(SHOW_COMMAND, {
    help = locale('cmd_show_help'),
    params = { { name = 'set', type = 'string', optional = true, help = 'pieces | doors | gates | cardboard | misc | gather' } },
    restricted = ADMIN,
}, function(source, args)
    if source == 0 then
        return print(locale('cmd_ingame_only'))
    end

    TriggerClientEvent('scrap_shelter:client:show', source, args and args.set or nil)
end)

-- 試験用: このリソースのアイテム(素材と部品)だけを、渡せる。素材は Config.Gather の loot、部品は Config.Build.Pieces から読む
local function giveableItems()
    local set = {}

    for _, source in pairs((Config.Gather or {}).Sources or {}) do
        for _, e in ipairs(source.loot or {}) do
            set[e.item] = true
        end
    end

    for _, def in pairs((Config.Build or {}).Pieces or {}) do
        set[def.item] = true
    end

    for _, def in pairs((Config.Build or {}).Materials or {}) do
        set[def.item] = true
    end

    if (Config.Bag or {}).item then
        set[Config.Bag.item] = true
    end

    local list = {}

    for name in pairs(set) do
        list[#list + 1] = name
    end

    table.sort(list)
    return set, list
end

lib.addCommand('scrap_give', {
    help = locale('cmd_give_help'),
    params = {
        { name = 'item', type = 'string', help = 'item name' },
        { name = 'count', type = 'number', optional = true, help = '1-100' },
        { name = 'target', type = 'playerId', optional = true, help = 'player id' },
    },
    restricted = ADMIN,
}, function(source, args)
    local target = args.target or source

    if not target or target == 0 then
        return print(locale('cmd_ingame_only'))
    end

    local set, list = giveableItems()
    local reply = function(text, kind)
        if source == 0 then
            print(text)
        else
            Bridge.notify(source, text, kind)
        end
    end

    if not set[args.item] then
        return reply(locale('give_unknown', tostring(args.item), table.concat(list, ', ')), 'error')
    end

    local count = math.max(1, math.min(100, math.floor(tonumber(args.count) or 1)))
    local ok = Bridge.giveItem(target, args.item, count)

    if ok then
        reply(locale('give_done', target, args.item, count), 'success')
    else
        reply(locale('give_failed'), 'error')
    end
end)

-- 管理者: 置いたドアの模型を、差し替えて試す(あなたのクライアントだけ。保存しない)
lib.addCommand('scrap_doormodel', {
    help = locale('cmd_doormodel_help'),
    params = { { name = 'model', type = 'string', optional = true, help = 'model name | off' } },
    restricted = ADMIN,
}, function(source, args)
    if source == 0 then
        return print(locale('cmd_ingame_only'))
    end

    local name = args and args.model

    if name ~= nil and not tostring(name):match('^[%w_]+$') then
        return
    end

    TriggerClientEvent('scrap_shelter:client:doormodel', source, name)
end)

lib.addCommand(BENCH_COMMAND, {
    help = locale('cmd_benchpos_help'),
    restricted = ADMIN,
}, function(source)
    if source == 0 then
        return print(locale('cmd_ingame_only'))
    end

    TriggerClientEvent('scrap_shelter:client:benchpos', source)
end)

RegisterNetEvent('scrap_shelter:server:modelReport', function(lines)
    local src = source

    if not isAdmin(src) or type(lines) ~= 'table' or #lines > MAX_LINES then
        return
    end

    print(('[scrap_shelter] %s'):format(locale('modelcheck_report', src)))

    for _, l in ipairs(lines) do
        if type(l) == 'string' then
            print(l:sub(1, MAX_WIDTH))
        end
    end
end)
