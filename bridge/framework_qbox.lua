-- scrap_shelter / bridge / framework_qbox.lua
-- Qbox(qbx_core)。導入済みの qbx_core 1.24.1 のソース(server/functions.lua の exports)で確認した API だけを使う:
--   exports.qbx_core:GetPlayer(src).PlayerData = { citizenid, charinfo = { firstname, lastname }, job = { name, grade = { level } } }
-- 通知(Notify)は、ox_lib:notify を呼ぶだけなので使わない(ox_lib を直接使う)。管理者の判定は、廃止予定の HasPermission ではなく、標準の ACE(IsPlayerAceAllowed)を使う。

local function getPlayer(src)
    local ok, player = pcall(function() return exports.qbx_core:GetPlayer(src) end)
    return ok and player and player.PlayerData or nil
end

Bridge.frameworks.qbox = {
    resource = 'qbx_core',

    -- キャラクターを表す文字列(キャラクターを選んでいなければ nil)
    playerKey = function(src)
        local data = getPlayer(src)
        return data and data.citizenid
    end,

    -- 表示名(キャラクターの名前)
    playerName = function(src)
        local data = getPlayer(src)
        local info = data and data.charinfo

        if info and info.firstname then
            return ('%s %s'):format(info.firstname, info.lastname or '')
        end

        return GetPlayerName(src)
    end,

    -- 職業 { name, grade }(グレードは数字)。無ければ nil
    job = function(src)
        local data = getPlayer(src)
        local job = data and data.job

        if not job or not job.name then
            return nil
        end

        return { name = job.name, grade = tonumber(job.grade and job.grade.level) or 0 }
    end,
}
