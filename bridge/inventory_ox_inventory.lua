-- scrap_shelter / bridge / inventory_ox_inventory.lua
-- ox_inventory(Qbox の標準のインベントリ)。使っている API は、導入済みの ox_inventory 2.48.1 のソースと、retro_console の実機の動作で確認したもの:
--   Search(src, 'count', item) / CanCarryItem(src, item, count) / AddItem(src, item, count, metadata) / RemoveItem(src, item, count) / Items(item)
--   RegisterStash(id, label, slots, weight) / forceOpenInventory(src, 'stash', id) / GetInventoryItems(id) / ClearInventory(id)
--   サーバーのイベント 'ox_inventory:usedItem'(使った人, アイテム名, スロット, metadata)
-- 「アイテムを使う」: Qbox の CreateUseableItem は、ox_inventory が、consume を持たないアイテムのときだけ呼ぶ(ox_inventory/server.lua の分岐と modules/bridge/qbx/server.lua)。
--   ここで作るアイテムは consume = 0 にするので、すべてのフレームワークで同じに動く 'ox_inventory:usedItem' を使う(retro_console の実機で確認済み)。

Bridge.inventories.ox_inventory = {
    resource = 'ox_inventory',

    -- アイテムの個数
    itemCount = function(src, item)
        local ok, n = pcall(function() return exports.ox_inventory:Search(src, 'count', item) end)
        return ok and tonumber(n) or 0
    end,

    -- count 個、持てるか
    canCarry = function(src, item, count)
        local ok, can = pcall(function() return exports.ox_inventory:CanCarryItem(src, item, count) end)
        return ok and can and true or false
    end,

    -- アイテムを count 個渡す。成功したら true。失敗したら false と、理由('full' = 持ちきれない / 'failed')
    giveItem = function(src, item, count, metadata)
        local okCarry, can = pcall(function() return exports.ox_inventory:CanCarryItem(src, item, count) end)

        if okCarry and not can then
            return false, 'full'
        end

        local ok, done = pcall(function() return exports.ox_inventory:AddItem(src, item, count, metadata) end)
        return (ok and done) and true or false, (not (ok and done)) and 'failed' or nil
    end,

    -- アイテムを count 個消す。消せたら true
    removeItem = function(src, item, count)
        local ok, done = pcall(function() return exports.ox_inventory:RemoveItem(src, item, count) end)
        return ok and done and true or false
    end,

    -- アイテムの表示名(無ければ nil)
    itemLabel = function(item)
        local ok, def = pcall(function() return exports.ox_inventory:Items(item) end)
        return ok and type(def) == 'table' and def.label or nil
    end,

    -- 収納(stash)を登録する(起動のたびに、登録し直す)
    registerStash = function(id, label, slots, weight)
        exports.ox_inventory:RegisterStash(id, label, slots, weight)
    end,

    -- 収納が空か(ox_inventory の GetInventoryItems。確かめられないときは false = 空でない)
    stashEmpty = function(id)
        local ok, items = pcall(function() return exports.ox_inventory:GetInventoryItems(id) end)

        if not ok then
            return false
        end

        return type(items) ~= 'table' or next(items) == nil
    end,

    -- 収納の中身を、全部消す
    clearStash = function(id)
        pcall(function() exports.ox_inventory:ClearInventory(id) end)
    end,

    -- その人の画面に、収納を開く(サーバーが、その家の持ち主か仲間かを確かめたあとに呼ぶ)
    openStash = function(src, id)
        local ok = pcall(function() return exports.ox_inventory:forceOpenInventory(src, 'stash', id) end)
        return ok
    end,

    -- 「アイテムを使う」を受け取る。handler(使った人, アイテム名, スロット, metadata)
    onItemUse = function(handler)
        AddEventHandler('ox_inventory:usedItem', function(src, name, slot, metadata)
            handler(src, name, slot, metadata)
        end)
    end,
}
