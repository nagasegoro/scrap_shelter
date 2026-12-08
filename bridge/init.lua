-- scrap_shelter / bridge / init.lua
-- フレームワーク(キャラクター・職業)と、持ち物(インベントリ)に依存する部分は、bridge/ に集める。
-- ほかのファイルは、ここの Bridge.*(bridge/select.lua が作る共通の入口)だけを通して、フレームワークに触れる。
--
--   bridge/framework_<名前>.lua   Bridge.frameworks.<名前> = { resource, playerKey(src), playerName(src), job(src) }
--   bridge/inventory_<名前>.lua   Bridge.inventories.<名前> = { resource, itemCount, canCarry, giveItem, removeItem, itemLabel, registerStash, openStash, stashEmpty, clearStash, onItemUse }
--   bridge/select.lua             Config.Framework / Config.Inventory(既定 'auto')に従って、起動しているものを選ぶ
--
-- 新しいフレームワーク・インベントリに対応するには、framework_<名前>.lua / inventory_<名前>.lua を足し、
-- fxmanifest.lua の server_scripts に加え、select.lua の FRAMEWORK_ORDER / INVENTORY_ORDER に名前を足す。
--
-- 標準で足りるもの(通知・コマンド・進行バー・言語)は、ox_lib をそのまま使う(フレームワークの違いが無いので、bridge には入れない)。

Bridge = { frameworks = {}, inventories = {}, WAIT_SECONDS = 30 }

-- ---- 人(フレームワーク) ------------------------------------------------------------------------------------------

-- キャラクターを表す文字列(識別子)。英数字と _ だけ・64 文字まで。キャラクターを選んでいない(まだ入っていない)ときは nil。
-- サーバーの中だけで使う(画面・クライアントには出さない)。家の持ち主・仲間は、これで覚える。
function Bridge.playerKey(src)
    local key = Bridge.fw and Bridge.fw.playerKey(src)

    if not key or key == '' then
        return nil
    end

    return (tostring(key):gsub('[^%w]', '_'):sub(1, 64))
end

-- 表示名(仲間の一覧などに使う)
function Bridge.playerName(src)
    local name = Bridge.fw and Bridge.fw.playerName(src) or GetPlayerName(src) or ''
    name = tostring(name):gsub('[%c~^]', ''):sub(1, 60)
    return name ~= '' and name or 'Player'
end

-- 職業 { name, grade }。職業の無い環境や、無職のときは nil(会社・職業が家を持つ機能を足すときに使う。いまは使っていない)
function Bridge.job(src)
    return Bridge.fw and Bridge.fw.job(src) or nil
end

-- ---- 持ち物(インベントリ) ------------------------------------------------------------------------------------------

function Bridge.itemCount(src, item)
    return Bridge.inv and Bridge.inv.itemCount(src, item) or 0
end

function Bridge.canCarry(src, item, count)
    return Bridge.inv ~= nil and Bridge.inv.canCarry(src, item, count or 1)
end

-- アイテムを count 個渡す。成功したら true。失敗したら false と、理由の文(表示用)
function Bridge.giveItem(src, item, count, metadata)
    if not Bridge.inv then
        return false, locale('item_failed')
    end

    local ok, why = Bridge.inv.giveItem(src, item, count or 1, metadata)

    if ok then
        return true
    end

    return false, why == 'full' and locale('item_full') or locale('item_failed')
end

-- アイテムを count 個消す。消せたら true
function Bridge.removeItem(src, item, count)
    return Bridge.inv ~= nil and Bridge.inv.removeItem(src, item, count or 1)
end

-- アイテムの表示名(無ければ、アイテム名)
function Bridge.itemLabel(item)
    return Bridge.inv and Bridge.inv.itemLabel(item) or item
end

-- 収納(stash)。家の中の荷物置き場に使う
function Bridge.stashSupported()
    return Bridge.inv ~= nil and Bridge.inv.registerStash ~= nil
end

function Bridge.registerStash(id, label, slots, weight)
    if Bridge.stashSupported() then
        Bridge.inv.registerStash(id, label, slots, weight)
    end
end

-- 収納が空か(確かめられないときは、空でないものとして扱う = 中身を失わない)
function Bridge.stashEmpty(id)
    if not Bridge.stashSupported() or not Bridge.inv.stashEmpty then
        return true
    end

    return Bridge.inv.stashEmpty(id)
end

-- 収納の中身を、全部消す(収納の箱が、火などで壊れたとき)
function Bridge.clearStash(id)
    if Bridge.stashSupported() and Bridge.inv.clearStash then
        Bridge.inv.clearStash(id)
    end
end

function Bridge.openStash(src, id)
    return Bridge.stashSupported() and Bridge.inv.openStash(src, id) or false
end

-- 「アイテムを使う」を受け取る。handler(使った人, アイテム名, スロット, metadata)。インベントリが選ばれたあとに登録する
function Bridge.onItemUse(handler)
    CreateThread(function()
        for _ = 1, (Bridge.WAIT_SECONDS + 10) * 2 do
            if Bridge.inv then
                return Bridge.inv.onItemUse(handler)
            end

            Wait(500)
        end
    end)
end

-- ---- 画面 -------------------------------------------------------------------------------------------------------

-- 通知(ox_lib の標準。Qbox の Notify も、同じ ox_lib:notify を呼ぶだけ)
function Bridge.notify(src, text, kind)
    TriggerClientEvent('ox_lib:notify', src, { title = locale('title'), description = text, type = kind or 'inform' })
end
