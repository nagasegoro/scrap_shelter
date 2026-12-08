-- scrap_shelter / client / fire.lua
-- 火の見た目: サーバー(server/fire.lua)が「この物が燃えている」と知らせた位置に、ゲームの火(StartScriptFire)を出す。
--   近い(ShowDistance m 以内)火だけ出し、遠ざかったら消す。ゲームの火には上限があるので、1 つのクライアントが出すのは MaxVisual 個まで。
--   燃えているかどうか・hp は、サーバーが決める。ここは、見せるだけ(クライアントは、火を、サーバーに申告しない)。

local fcfg = Config.Fire or {}

local fires = {}                -- [鍵] = { x, y, z, handle = nil | 火 }

local function shown()
    local n = 0

    for _, f in pairs(fires) do
        if f.handle then
            n = n + 1
        end
    end

    return n
end

local function show(f)
    if f.handle or shown() >= (fcfg.MaxVisual or 24) then
        return
    end

    local found, gz = GetGroundZFor_3dCoord(f.x, f.y, f.z + 1.0, false)           -- 火は、地面(か、床の上)に出す
    f.handle = StartScriptFire(f.x, f.y, found and gz or f.z, fcfg.Children or 6, false)
end

local function hide(f)
    if f.handle then
        RemoveScriptFire(f.handle)
        f.handle = nil
    end
end

local function near(f)
    local c = GetEntityCoords(cache.ped)
    local dx, dy = f.x - c.x, f.y - c.y
    local r = fcfg.ShowDistance or 120.0
    return dx * dx + dy * dy < r * r
end

local function add(key, x, y, z)
    local old = fires[key]

    if old then
        hide(old)
    end

    local f = { x = x, y = y, z = z }
    fires[key] = f

    if near(f) then
        show(f)
    end
end

RegisterNetEvent('scrap_shelter:client:fire:start', function(key, x, y, z)
    if type(key) == 'string' and type(x) == 'number' and type(y) == 'number' and type(z) == 'number' then
        add(key, x, y, z)
    end
end)

RegisterNetEvent('scrap_shelter:client:fire:stop', function(key)
    local f = fires[key]

    if f then
        hide(f)
        fires[key] = nil
    end
end)

-- 一覧(接続したとき・建築の同期のとき)。free.lua が先に持っている onSync に、つなげる
local previous = ScrapBuild and ScrapBuild.onSync

if ScrapBuild then
    ScrapBuild.onSync = function(res)
        if previous then
            previous(res)
        end

        for _, f in pairs(fires) do
            hide(f)
        end

        fires = {}

        for _, d in ipairs(res.fires or {}) do
            add(d.key, d.x, d.y, d.z)
        end
    end
end

-- 近づいた火を出し、遠ざかった火を消す
CreateThread(function()
    while true do
        if cache.ped then
            for _, f in pairs(fires) do
                if near(f) then
                    show(f)
                else
                    hide(f)
                end
            end
        end

        Wait(2000)
    end
end)

AddEventHandler('onResourceStop', function(resource)
    if resource ~= GetCurrentResourceName() then
        return
    end

    for _, f in pairs(fires) do
        hide(f)
    end
end)
