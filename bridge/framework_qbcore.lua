-- scrap_shelter / bridge / framework_qbcore.lua
-- QBCore(qb-core)。【実験的: 実機で動かして確かめていない】
-- 次の呼び出しは、Qbox(qbx_core)が qb-core 互換として同じ形で提供している API と同じ形のはず、という前提で書いてある(Qbox 側は、導入済みのソースで確認済み):
--   exports['qb-core']:GetCoreObject() / QBCore.Functions.GetPlayer(src).PlayerData = { citizenid, charinfo = { firstname, lastname }, job = { name, grade = { level } } }
-- 動かなかったときは、Config.Framework = 'standalone' にする方法がある。

local QBCore

local function getPlayer(src)
    if not QBCore then
        local ok, core = pcall(function() return exports['qb-core']:GetCoreObject() end)
        QBCore = ok and core or nil
    end

    if not QBCore then
        return nil
    end

    local ok, player = pcall(QBCore.Functions.GetPlayer, src)
    return ok and player and player.PlayerData or nil
end

Bridge.frameworks.qbcore = {
    resource = 'qb-core',

    playerKey = function(src)
        local data = getPlayer(src)
        return data and data.citizenid
    end,

    playerName = function(src)
        local data = getPlayer(src)
        local info = data and data.charinfo

        if info and info.firstname then
            return ('%s %s'):format(info.firstname, info.lastname or '')
        end

        return GetPlayerName(src)
    end,

    job = function(src)
        local data = getPlayer(src)
        local job = data and data.job

        if not job or not job.name then
            return nil
        end

        return { name = job.name, grade = tonumber(type(job.grade) == 'table' and job.grade.level or job.grade) or 0 }
    end,
}
