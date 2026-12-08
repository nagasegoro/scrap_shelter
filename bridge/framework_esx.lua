-- scrap_shelter / bridge / framework_esx.lua
-- ESX(es_extended)。【実験的: 実機で動かして確かめていない】
-- 公式ドキュメント(https://docs.esx-framework.org/en/esx_core/es_extended/server/xplayer と .../server/functions)で確認できたもの:
--   ESX.GetPlayerFromId(source) → xPlayer(無ければ nil) / xPlayer.getIdentifier() / xPlayer.getName() / xPlayer.getJob()(戻り値に name と grade がある)
-- 確認できなかったもの(ドキュメントに記載なし): ESX オブジェクトの取り方 exports['es_extended']:getSharedObject()(広く使われている形だが、未確認)。
--   xPlayer.getJob() の grade の型は、ドキュメント内で string と number が混在している(tonumber で、どちらでも数字にしている)。
-- 動かなかったときは、Config.Framework = 'standalone' にする方法がある。

local ESX

local function getPlayer(src)
    if not ESX then
        local ok, obj = pcall(function() return exports['es_extended']:getSharedObject() end)
        ESX = ok and obj or nil
    end

    if not ESX then
        return nil
    end

    local ok, xPlayer = pcall(ESX.GetPlayerFromId, src)
    return ok and xPlayer or nil
end

Bridge.frameworks.esx = {
    resource = 'es_extended',

    playerKey = function(src)
        local xPlayer = getPlayer(src)

        if not xPlayer then
            return nil
        end

        return xPlayer.getIdentifier and xPlayer.getIdentifier() or xPlayer.identifier
    end,

    playerName = function(src)
        local xPlayer = getPlayer(src)
        return xPlayer and xPlayer.getName and xPlayer.getName() or GetPlayerName(src)
    end,

    job = function(src)
        local xPlayer = getPlayer(src)
        local job = xPlayer and (xPlayer.getJob and xPlayer.getJob() or xPlayer.job)

        if not job or not job.name then
            return nil
        end

        return { name = job.name, grade = tonumber(job.grade) or 0 }
    end,
}
