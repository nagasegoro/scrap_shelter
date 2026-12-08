-- scrap_shelter / bridge / select.lua
-- 使うフレームワーク・インベントリを選び、bridge/init.lua の共通の入口(Bridge.playerKey など)が使う実装(Bridge.fw / Bridge.inv)を決める。
--   Config.Framework = 'auto' | 'qbox' | 'qbcore' | 'esx' | 'standalone'
--   Config.Inventory = 'auto' | 'ox_inventory'
-- 'auto' は、起動している順(下の ORDER)に探す。見つからなければ、フレームワークは standalone、インベントリは「無し」(その場合は、はっきり知らせる)。
-- 起動の順番が前後しても動くように、選ぶのは、起動の直後から、見つかるまで(最大 WAIT_SECONDS 秒)待ってから。

local FRAMEWORK_ORDER = { 'qbox', 'qbcore', 'esx' }          -- qbx_core は qb-core 互換も提供するので、Qbox を先に調べる
local INVENTORY_ORDER = { 'ox_inventory' }

Bridge.fw, Bridge.inv = nil, nil            -- 選ばれた実装
Bridge.fwName, Bridge.invName = nil, nil

local function started(impl)
    return impl.resource == nil or GetResourceState(impl.resource) == 'started'
end

local function choose(registry, order, wanted)
    if wanted and wanted ~= 'auto' then
        local impl = registry[wanted]
        return impl and started(impl) and wanted or nil
    end

    for _, name in ipairs(order) do
        local impl = registry[name]

        if impl and started(impl) then
            return name
        end
    end

    return nil
end

-- 選ぶ。選べたら true。last = true(最後の試し)のとき、フレームワークが 'auto' で見つからなければ standalone にする
function Bridge.select(last)
    local fwWanted = Config.Framework or 'auto'

    local fw = choose(Bridge.frameworks, FRAMEWORK_ORDER, fwWanted)
    local inv = choose(Bridge.inventories, INVENTORY_ORDER, Config.Inventory or 'auto')

    if not fw and last and fwWanted == 'auto' then
        fw = 'standalone'
    end

    Bridge.fwName, Bridge.invName = fw, inv
    Bridge.fw = fw and Bridge.frameworks[fw] or nil
    Bridge.inv = inv and Bridge.inventories[inv] or nil
    return Bridge.fw ~= nil and Bridge.inv ~= nil
end

-- 起動時に選び(最大 WAIT_SECONDS 秒待つ)、結果をコンソールに出す
CreateThread(function()
    for _ = 1, Bridge.WAIT_SECONDS do
        if Bridge.select() then
            break
        end

        Wait(1000)
    end

    if not Bridge.fw then
        Bridge.select(true)

        if Bridge.fwName == 'standalone' then
            print(locale('bridge_standalone'))
        end
    end

    if not Bridge.fw then
        print(('^1%s^0'):format(locale('bridge_framework_bad', tostring(Config.Framework))))
    end

    if not Bridge.inv then
        print(('^1%s^0'):format(locale('bridge_inventory_missing', table.concat(INVENTORY_ORDER, ' / '))))
    else
        print(locale('bridge_selected', tostring(Bridge.fwName), tostring(Bridge.invName)))
    end
end)
