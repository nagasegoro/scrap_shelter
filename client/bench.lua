-- scrap_shelter / client / bench.lua
-- 作業台(部品を作る場所)の、見える物。クラフトそのものは ox_inventory の標準のクラフト台(data/crafting.lua の ox_target のゾーン)で、
-- この物は、ただの目印(自分のクライアントだけに出る。近づいたら出し、離れたら消す)。座標は Config.Bench と、crafting.lua の座標を同じにする。
-- /scrap_benchpos(管理者)を、置きたい所で打つと、その座標が、設定の書式で出る。

local spawned = {}          -- [Config.Bench の番号] = 物
local RANGE = 100.0

local function remove(i)
    if spawned[i] and DoesEntityExist(spawned[i]) then
        DeleteEntity(spawned[i])
    end

    spawned[i] = nil
end

CreateThread(function()
    while true do
        local c = GetEntityCoords(cache.ped)

        for i, b in ipairs(Config.Bench or {}) do
            local dx, dy = b.x - c.x, b.y - c.y
            local near = dx * dx + dy * dy < RANGE * RANGE

            if near and not spawned[i] then
                local hash = joaat(b.model)

                if IsModelInCdimage(hash) and pcall(lib.requestModel, hash, 3000) then
                    local obj = CreateObjectNoOffset(hash, b.x, b.y, b.z, false, false, false)
                    SetEntityHeading(obj, b.h or 0.0)
                    PlaceObjectOnGroundProperly(obj)
                    FreezeEntityPosition(obj, true)
                    SetEntityCollision(obj, true, true)
                    SetModelAsNoLongerNeeded(hash)
                    spawned[i] = obj
                end
            elseif not near and spawned[i] then
                remove(i)
            end
        end

        Wait(2000)
    end
end)

AddEventHandler('onResourceStop', function(resource)
    if resource == GetCurrentResourceName() then
        for i in pairs(spawned) do
            remove(i)
        end
    end
end)

-- 今の場所を、作業台の座標として出す(足元の高さ = 体の高さ - 1)
RegisterNetEvent('scrap_shelter:client:benchpos', function()
    local ped = cache.ped
    local c = GetEntityCoords(ped)
    local h = GetEntityHeading(ped)
    local x, y, z = c.x, c.y, c.z - 1.0

    local lines = {
        '[benchpos]',
        ('  scrap_shelter/config.lua  Config.Bench:  { model = \'prop_box_wood02a\', x = %.1f, y = %.1f, z = %.2f, h = %.0f.0 },'):format(x, y, z, h // 1),
        ('  ox_inventory/data/crafting.lua  zones:   coords = vec3(%.1f, %.1f, %.2f)'):format(x, y, z + 0.5),
    }

    for _, l in ipairs(lines) do
        print(l)
    end

    lib.notify({ title = locale('title'), description = locale('benchpos_done'), type = 'inform' })
    TriggerServerEvent('scrap_shelter:server:modelReport', lines)
end)
