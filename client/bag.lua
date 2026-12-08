-- scrap_shelter / client / bag.lua
-- 寝袋からの復活(置く・拾う・見た目は client/free.lua。サーバーは server/bag.lua)。
--   死んだら、少し待ってから(Respawn.Delay)、「E で復活」と出す。押すと、サーバーに場所を聞き(死んでいるかは、サーバーが体力で確かめる)、
--   画面を暗くして、その場所で生き返らせる(寝袋が無ければ、Respawn.Fallback)。
-- qbx_medical(Qbox 標準の死亡・復活)が動いているときは、何もしない(そちらに任せる)。

local bagCfg = Config.Bag or {}
local respawnCfg = bagCfg.Respawn or {}

local function enabled()
    if not (bagCfg.item and respawnCfg.Enabled) then
        return false
    end

    return GetResourceState('qbx_medical') ~= 'started'
end

local function fade(out)
    if out then
        DoScreenFadeOut(500)
    else
        DoScreenFadeIn(500)
    end

    local t = GetGameTimer()

    while (out and not IsScreenFadedOut() or not out and not IsScreenFadedIn()) and GetGameTimer() - t < 1500 do
        Wait(0)
    end
end

-- その場所で、生き返らせる
local function revive(x, y, z, h)
    fade(true)
    RequestCollisionAtCoord(x, y, z)
    NetworkResurrectLocalPlayer(x, y, z, h, true, false)

    local ped = PlayerPedId()
    ClearPedTasksImmediately(ped)
    ClearPedBloodDamage(ped)
    SetEntityHealth(ped, GetEntityMaxHealth(ped))
    Wait(300)
    fade(false)
    TriggerEvent('scrap_shelter:client:respawned')
end

local function tryRespawn()
    local res = lib.callback.await('scrap_shelter:bag:respawn', false)

    if not res or not res.ok then
        lib.notify({ title = locale('title'), description = ScrapBuild and ScrapBuild.reasonText and ScrapBuild.reasonText(res and res.reason or 'invalid') or locale('build_invalid'), type = 'error' })
        return false
    end

    lib.hideTextUI()
    revive(res.x, res.y, res.z, res.h)
    return true
end

CreateThread(function()
    if not enabled() then
        if bagCfg.item and respawnCfg.Enabled then
            print('[scrap_shelter] qbx_medical is running: the sleeping-bag respawn is off (the medical resource handles death)')
        end

        return
    end

    local deadSince, shown = nil, false

    while true do
        local ped = PlayerPedId()

        if IsEntityDead(ped) then
            deadSince = deadSince or GetGameTimer()

            if GetGameTimer() - deadSince >= (respawnCfg.Delay or 4000) then
                if not shown then
                    shown = true
                    lib.showTextUI(locale(ScrapBuild.hasBag and ScrapBuild.hasBag() and 'respawn_hint' or 'respawn_hint_default'), { position = 'bottom-center' })
                end

                if IsControlJustPressed(0, 38) then
                    if tryRespawn() then
                        deadSince, shown = nil, false
                    end
                end
            end

            Wait(0)
        else
            if shown then
                lib.hideTextUI()
            end

            deadSince, shown = nil, false
            Wait(500)
        end
    end
end)
