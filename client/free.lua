-- scrap_shelter / client / free.lua
-- 自由に置く物(壁材・寝袋)。client/build.lua(骨組み = 格子)のあとに読み込まれ、ScrapBuild(build.lua が出す受け渡し)を通して、家の情報を使う。
--   1. 世界: サーバーから、自由に置いた物の一覧を受け取り(骨組みの一覧と一緒に)、近くの分だけ「物」として出す。
--   2. 置くモード: 壁・寝袋のアイテムを使うと入る。狙った所に半透明の物が出る。ホイール = 向き・Ctrl + ホイール = 高さ・Shift = 細かく・G = ふちへの吸い付き・R = 見た目を変える・E = 置く・Backspace = やめる。
--   3. 自分の物に ox_target: 壁 = 「解体する」(壊れる)、寝袋 = 「拾う」(アイテムに戻る)。
-- 置いてよいかの本当の判断は、サーバー(server/objects.lua・server/bag.lua)。ここの確認(Grid.Free)は、見た目のため。
-- 見た目(variant)は、ひとりでには変わらない。R で、次の見た目に変える(選んだ番号は、種類ごとに覚えて、次も、その見た目から始める)。物の向き・中心・底の高さは、ゲームの寸法から、その場で測る(回転の向きの約束に頼らない)。
-- 傾き(立てる向き)は、variant の pitch / roll(または stand = true で、平らな物を自動で立てる)。向き(yaw)だけを、プレイヤーが決める。

local cfg = Config.Build or {}
local bagCfg = Config.Bag or {}
local cell = cfg.Cell or 2.0

local mode = nil                -- 置くモード中: { kind, def, ghost, v, pitch, roll, bottom, cx, cy, planeYaw, yaw, lift, snap, ... }
local busy = false              -- 解体・拾うの最中

local SNAP_DISTANCE = 0.6       -- この距離(m)より近いふちに、吸い付く
local YAW_STEP, YAW_FINE = 5.0, 1.0
local LIFT_STEP, LIFT_MIN, LIFT_MAX = 0.05, -0.5, 2.4

local function loadModel(name)
    local hash = joaat(name)

    if not IsModelInCdimage(hash) then
        return nil
    end

    if not pcall(lib.requestModel, hash, 3000) then
        return nil
    end

    return hash
end

-- 種類の設定(壁材 = Config.Build.Materials、寝袋 = Config.Bag)
local function defOf(kind)
    if kind == 'bag' then
        return bagCfg
    end

    return cfg.Materials and cfg.Materials[kind]
end

local function variantOf(def, v)
    local list = def.variants or {}
    return list[math.max(1, math.min(tonumber(v) or 1, #list))]
end

-- variant の傾き(pitch, roll)。stand = true の平らな物(いちばん薄い向きが高さで、他の 2 辺が 0.5 m 以上)は、90 度立てる
local function tiltOf(variant, hash)
    if variant.pitch or variant.roll then
        return variant.pitch or 0.0, variant.roll or 0.0
    end

    if variant.stand then
        local mn, mx = GetModelDimensions(hash)
        local wx, wy, hz = mx.x - mn.x, mx.y - mn.y, mx.z - mn.z

        if hz < 0.4 and hz < wx and hz < wy and math.min(wx, wy) > 0.5 then
            return 90.0, 0.0
        end
    end

    return 0.0, 0.0
end

-- ---- 世界(自由に置いた物)-----------------------------------------------------------------------------------------------
-- 壁材(walls)と寝袋(bags)は、同じ出し入れの仕組みで、選択肢だけが違う

local dismantle, pickup

local function newStore(targetOptions)
    local store = { items = {} }

    function store.spawn(o)
        local def = defOf(o.kind)

        if o.ent or not def then
            return
        end

        local variant = variantOf(def, o.v)
        local hash = variant and loadModel(variant.model)

        if not hash then
            return
        end

        local pitch, roll = tiltOf(variant, hash)
        local e = CreateObjectNoOffset(hash, o.x, o.y, o.z, false, false, false)
        SetEntityRotation(e, pitch, roll, o.rz, 2, true)
        SetEntityCoordsNoOffset(e, o.x, o.y, o.z, false, false, false)
        FreezeEntityPosition(e, true)
        SetEntityCollision(e, true, true)
        SetModelAsNoLongerNeeded(hash)
        o.ent = e
        ScrapBuild.owned[e] = true
        exports.ox_target:addLocalEntity(e, targetOptions(o))
    end

    function store.despawn(o)
        if not o.ent then
            return
        end

        exports.ox_target:removeLocalEntity(o.ent)
        ScrapBuild.owned[o.ent] = nil

        if DoesEntityExist(o.ent) then
            DeleteEntity(o.ent)
        end

        o.ent = nil
    end

    local function nearEnough(o, maxDist)
        local c = GetEntityCoords(cache.ped)
        local dx, dy = o.x - c.x, o.y - c.y
        return dx * dx + dy * dy < maxDist * maxDist
    end

    function store.add(d)
        local old = store.items[d.id]

        if old then
            store.despawn(old)
        end

        local o = { id = d.id, base = d.base, kind = d.kind, x = d.x, y = d.y, z = d.z, rz = d.rz or 0.0, v = d.v or 1, mine = d.mine, z0 = d.z0 }
        store.items[o.id] = o

        if nearEnough(o, cfg.RenderRadius) then
            store.spawn(o)
        end
    end

    function store.remove(id)
        local o = store.items[id]

        if o then
            store.despawn(o)
            store.items[id] = nil
        end
    end

    function store.reset(list)
        for _, o in pairs(store.items) do
            store.despawn(o)
        end

        store.items = {}

        for _, d in ipairs(list or {}) do
            store.add(d)
        end
    end

    function store.tick()
        for _, o in pairs(store.items) do
            if not o.ent and nearEnough(o, cfg.RenderRadius) then
                store.spawn(o)
            elseif o.ent and not nearEnough(o, cfg.DespawnRadius) then
                store.despawn(o)
            end
        end
    end

    return store
end

-- 収納箱を開く(サーバーが、持ち主・距離を確かめる)
local function openStash(id)
    local res = lib.callback.await('scrap_shelter:objects:openStash', false, id)

    if not (res and res.ok) then
        ScrapBuild.notify(ScrapBuild.reasonText(res and res.reason or 'invalid'), 'error')
    end
end

local walls = newStore(function(o)
    local def = cfg.Materials and cfg.Materials[o.kind]
    local options = {}

    if def and def.stash then
        options[#options + 1] = {
            name = 'scrap_shelter_stash_open',
            icon = 'fa-solid fa-box-open',
            label = locale('stash_open'),
            distance = 2.5,
            canInteract = function() return not busy and not mode and not ScrapBuild.busy() and not ScrapBuild.asleep and ScrapBuild.myBase() ~= nil and o.base == ScrapBuild.myBase() end,
            onSelect = function() openStash(o.id) end,
        }
    end

    options[#options + 1] = {
        name = 'scrap_shelter_object_dismantle',
        icon = 'fa-solid fa-hammer',
        label = locale('build_dismantle'),
        distance = 2.5,
        canInteract = function() return not busy and not mode and not ScrapBuild.busy() and ScrapBuild.myBase() ~= nil and o.base == ScrapBuild.myBase() end,
        onSelect = function() dismantle(o.id) end,
    }

    return options
end)

local bags = newStore(function(o)
    return {
        {
            name = 'scrap_shelter_bag_sleep',
            icon = 'fa-solid fa-moon',
            label = locale('bag_sleep'),
            distance = 2.5,
            canInteract = function() return not busy and not mode and not ScrapBuild.busy() and not ScrapBuild.asleep and o.mine == true and (bagCfg.Sleep or {}).Enabled ~= false end,
            onSelect = function() if ScrapBuild.sleep then ScrapBuild.sleep(o) end end,
        },
        {
            name = 'scrap_shelter_bag_pickup',
            icon = 'fa-solid fa-bed',
            label = locale('bag_pickup'),
            distance = 2.5,
            canInteract = function() return not busy and not mode and not ScrapBuild.busy() and not ScrapBuild.asleep and o.mine == true end,
            onSelect = function() pickup(o.id) end,
        },
    }
end)

-- build.lua が、一覧(骨組みと自由に置いた物)をもらうたびに呼ぶ
ScrapBuild.onSync = function(res)
    walls.reset(res.objects)
    bags.reset(res.bags)
end

CreateThread(function()
    while true do
        if cache.ped then
            walls.tick()
            bags.tick()
        end

        Wait(1000)
    end
end)

RegisterNetEvent('scrap_shelter:client:objects:add', function(d)
    if type(d) == 'table' and d.id then
        walls.add(d)
    end
end)

RegisterNetEvent('scrap_shelter:client:objects:remove', function(id)
    walls.remove(id)
end)

RegisterNetEvent('scrap_shelter:client:bag:add', function(d)
    if type(d) == 'table' and d.id then
        bags.add(d)
    end
end)

RegisterNetEvent('scrap_shelter:client:bag:remove', function(id)
    bags.remove(id)
end)

-- ---- 解体・拾う ---------------------------------------------------------------------------------------------------

local function progress(label)
    return lib.progressCircle({
        duration = cfg.DismantleTime,
        label = label,
        position = 'bottom',
        useWhileDead = false,
        canCancel = true,
        disable = { move = true, car = true, combat = true },
        anim = (Config.Gather or {}).Anim,
    })
end

function dismantle(id)
    if busy then
        return
    end

    busy = true

    if progress(locale('build_dismantling')) then
        local res = lib.callback.await('scrap_shelter:objects:remove', false, id)

        if res and res.ok then
            ScrapBuild.notify(locale('build_removed'), 'success')
        else
            ScrapBuild.notify(ScrapBuild.reasonText(res and res.reason or 'invalid'), 'error')
        end
    end

    busy = false
end

function pickup(id)
    if busy then
        return
    end

    busy = true

    if progress(locale('bag_picking')) then
        local res = lib.callback.await('scrap_shelter:bag:pickup', false, id)

        if res and res.ok then
            ScrapBuild.notify(locale('bag_picked'), 'success')
        else
            ScrapBuild.notify(ScrapBuild.reasonText(res and res.reason or 'invalid'), 'error')
        end
    end

    busy = false
end

-- ---- 置くモード ---------------------------------------------------------------------------------------------------

local function destroyGhost()
    if mode and mode.ghost then
        ScrapBuild.owned[mode.ghost] = nil

        if DoesEntityExist(mode.ghost) then
            DeleteEntity(mode.ghost)
        end

        mode.ghost = nil
    end
end

-- 半透明の物を、variant v で作り直して、傾けた物の寸法を測る。傾けた物の 8 つの角を、ゲームに聞く(回転の向きの約束に頼らない):
--   bottom = 底の高さ(原点から見て。負 = 原点より下)・cx, cy = 箱の中心(向き 0 度のときの、原点からのずれ)・planeYaw = 向き 0 度のとき、面が伸びる向き(0 = x・90 = y)
local function prepareGhost(m, v)
    destroyGhost()

    local variant = variantOf(m.def, v)
    local hash = variant and loadModel(variant.model)

    if not hash then
        return false
    end

    local pitch, roll = tiltOf(variant, hash)
    local c = GetEntityCoords(cache.ped)
    local ghost = CreateObjectNoOffset(hash, c.x, c.y, c.z - 50.0, false, false, false)
    SetEntityAlpha(ghost, cfg.GhostAlpha, false)
    SetEntityCollision(ghost, false, false)
    FreezeEntityPosition(ghost, true)
    SetEntityRotation(ghost, pitch, roll, 0.0, 2, true)

    local mn, mx = GetModelDimensions(hash)
    local o = GetEntityCoords(ghost)
    local low, minx, maxx, miny, maxy = math.huge, math.huge, -math.huge, math.huge, -math.huge

    for _, x in ipairs({ mn.x, mx.x }) do
        for _, y in ipairs({ mn.y, mx.y }) do
            for _, z in ipairs({ mn.z, mx.z }) do
                local w = GetOffsetFromEntityInWorldCoords(ghost, x, y, z)
                low = math.min(low, w.z - o.z)
                minx, maxx = math.min(minx, w.x - o.x), math.max(maxx, w.x - o.x)
                miny, maxy = math.min(miny, w.y - o.y), math.max(maxy, w.y - o.y)
            end
        end
    end

    SetModelAsNoLongerNeeded(hash)
    ScrapBuild.owned[ghost] = true

    m.ghost, m.v, m.pitch, m.roll, m.bottom = ghost, v, pitch, roll, low
    m.cx, m.cy = (minx + maxx) / 2, (miny + maxy) / 2
    m.planeYaw = (maxy - miny) > (maxx - minx) + 0.05 and 90.0 or 0.0
    return true
end

local function leave()
    if not mode then
        return
    end

    destroyGhost()
    mode = nil
    ScrapBuild.freeActive = false
    lib.hideTextUI()
end

-- ホイールの 1 目盛り(+1 = 上・-1 = 下)。武器ホイールが開かないように、ホイールの操作は止める
local function wheel()
    DisableControlAction(0, 14, true)
    DisableControlAction(0, 15, true)
    DisableControlAction(0, 16, true)
    DisableControlAction(0, 17, true)

    if IsControlJustPressed(0, 241) or IsDisabledControlJustPressed(0, 15) then
        return 1
    elseif IsControlJustPressed(0, 242) or IsDisabledControlJustPressed(0, 14) then
        return -1
    end

    return 0
end

-- キー入力は、毎フレーム動く別のループで受け取る(狙いのレイキャストは、1 フレーム以上かかるので、押した瞬間を取りこぼさないように)
local function inputLoop(my)
    while mode == my do
        DisableControlAction(0, 24, true)
        DisableControlAction(0, 25, true)
        DisableControlAction(0, 257, true)
        DisableControlAction(0, 140, true)
        DisableControlAction(0, 141, true)
        DisableControlAction(0, 142, true)

        local w = wheel()

        if w ~= 0 then
            if IsControlPressed(0, 36) then
                mode.lift = math.max(LIFT_MIN, math.min(LIFT_MAX, mode.lift + w * LIFT_STEP))
            else
                mode.yaw = (mode.yaw + w * (IsControlPressed(0, 21) and YAW_FINE or YAW_STEP)) % 360.0
            end
        end

        if IsControlJustPressed(0, 47) then
            mode.snap = not mode.snap
        end

        if IsControlJustPressed(0, 45) then
            mode.wantCycle = true
        end

        if IsControlJustPressed(0, 38) then
            mode.wantPlace = true
        end

        if IsControlJustPressed(0, 177) then
            mode.wantCancel = true
        end

        Wait(0)
    end
end

local function round(v)
    return math.floor(v + 0.5)
end

-- 見た目の選び方: ひとりでには、変わらない。ボタン(R)で変えた番号を、種類ごとに覚えて(再接続しても)、次に使うときも、その見た目から始める
local picked = {}                -- [種類] = 見た目の番号

local function looks(kind)
    local def = defOf(kind)
    local n = #(def and def.variants or {})
    local v = picked[kind]

    if not v then
        v = GetResourceKvpInt and GetResourceKvpInt('scrap_shelter:look:' .. kind) or 0
    end

    if v < 1 or v > n then
        v = 1
    end

    picked[kind] = v
    return v
end

local function rememberLook(kind, v)
    picked[kind] = v

    if SetResourceKvpInt then
        SetResourceKvpInt('scrap_shelter:look:' .. kind, v)
    end
end

-- 置けるか(見た目のための確認。サーバーも、同じ規則で、もう一度確かめる)
-- 自由に置いた床(段ボールの床)の「足場」の一覧({ x, y, z, r })と、その枚数。baseId = 家の番号
local function anchorsOf(baseId)
    local out, n = {}, 0

    for _, o in pairs(walls.items) do
        local def = defOf(o.kind)

        if o.base == baseId and def and def.floor then
            out[#out + 1] = { x = o.x, y = o.y, z = o.z, r = cfg.AnchorRadius or 2.2 }
            n = n + 1
        end
    end

    return out, n
end

-- ほかの人の家(骨組みか、自由に置いた床)の範囲の中か
local function foreignNear(x, y, oz)
    local seen = {}

    for _, g in ipairs(ScrapBuild.others()) do
        seen[g.base] = true

        if Grid.Free.near(g.pieces, x, y, oz, g.z0, cell, cfg.Envelope or 1.5, (anchorsOf(g.base))) then
            return true
        end
    end

    for _, o in pairs(walls.items) do                      -- 骨組みが無い、段ボールの床だけの家
        if o.base ~= ScrapBuild.myBase() and not seen[o.base] then
            seen[o.base] = true

            if Grid.Free.near({}, x, y, oz, o.z0 or 0.0, cell, cfg.Envelope or 1.5, (anchorsOf(o.base))) then
                return true
            end
        end
    end

    return false
end

local function check(m, x, y, oz, ped)
    local p = GetEntityCoords(ped)
    local dx, dy, dz = p.x - x, p.y - y, p.z - oz

    if Grid.inForbidden(x, y, cfg.Forbidden) then
        return false, 'forbidden'
    elseif math.sqrt(dx * dx + dy * dy + dz * dz) > cfg.PlaceRange - 0.5 then
        return false, 'far'
    end

    if m.kind == 'bag' then
        -- 寝袋は、家が無くても置ける。ほかの人の家の範囲の中だけ、置けない(家の一覧は、自分のも、ほかの人のも、クライアントにある)
        return not foreignNear(x, y, oz), 'foreign'
    end

    local mine, z0 = ScrapBuild.mine()
    local baseId = ScrapBuild.myBase()

    if not baseId then
        -- 家が無い: 自由に置く床(段ボールの床)だけが、家を始められる(ほかの人の家の範囲の外で)
        if not m.def.startsBase then
            return false, 'firstfloor'
        end

        return not foreignNear(x, y, oz), 'foreign'
    end

    local anchors, freeFloors = anchorsOf(baseId)

    if not z0 then                                         -- 骨組み(格子の部品)が無く、自由に置いた床だけの家: 地面の高さは、床の知らせから
        for _, o in pairs(walls.items) do
            if o.base == baseId and o.z0 then
                z0 = o.z0
                break
            end
        end
    end

    mine = mine or {}

    if not Grid.Free.near(mine, x, y, oz, z0 or 0.0, cell, cfg.Envelope or 1.5, anchors) then
        return false, 'outside'
    end

    if foreignNear(x, y, oz) then
        return false, 'foreign'
    end

    local cells = Grid.Free.cells(Grid.Sets.build(mine).floorCount, freeFloors)

    if Grid.Free.needsPillar(m.def, cells, cfg) and not Grid.Free.pillarNear(mine, x, y, oz, z0 or 0.0, cell, cfg.PillarReach or 2.2) then
        return false, 'wallpillar'
    end

    return true
end

local function freeLoop(my)
    local m = mode
    local def = m.def
    local lastText

    while mode == my do
        local ped = cache.ped

        if IsEntityDead(ped) or IsPedInAnyVehicle(ped, false) then
            break
        end

        if mode.wantCancel then
            if not mode.silent then
                ScrapBuild.notify(locale('build_cancelled'))
            end

            break
        end

        if mode.wantCycle then
            mode.wantCycle = false

            if #(def.variants or {}) > 1 then
                local keepYaw = mode.yaw
                prepareGhost(mode, mode.v % #def.variants + 1)             -- 次の見た目(最後の次は、1 番)
                mode.yaw = keepYaw
                rememberLook(mode.kind, mode.v)
            end
        end

        local hit, _, coords = lib.raycast.fromCamera(17, 4, cfg.AimRange)       -- 1 フレーム以上待つ

        if mode ~= my then
            break
        end

        if hit and mode.ghost then
            local x, y, yaw = coords.x, coords.y, mode.yaw

            if mode.snap then
                local lx, ly, dir, dist = Grid.Free.nearestLine(x, y, cell)

                if dist <= SNAP_DISTANCE then
                    x, y = lx, ly
                    yaw = ((dir == 0 and 0.0 or 90.0) - mode.planeYaw) % 360.0
                end
            end

            -- 箱の中心が、狙った点に来るように、原点を決める(原点が角にある物でも、狙った所に中心が来る)
            local a = math.rad(yaw)
            local ox = x - (mode.cx * math.cos(a) - mode.cy * math.sin(a))
            local oy = y - (mode.cx * math.sin(a) + mode.cy * math.cos(a))
            local oz = coords.z + mode.lift - mode.bottom
            local valid, reason = check(mode, x, y, oz, ped)

            SetEntityCoordsNoOffset(mode.ghost, ox, oy, oz, false, false, false)
            SetEntityRotation(mode.ghost, mode.pitch, mode.roll, yaw, 2, true)

            local r, g, b = 70, 200, 90

            if not valid then
                r, g, b = 230, 60, 50
            end

            local gz = coords.z + mode.lift
            DrawBox(x - 0.12, y - 0.12, gz, x + 0.12, y + 0.12, gz + 0.04, r, g, b, 160)         -- 置く点の目印

            local text = locale('free_hint', locale(def.label), locale(mode.snap and 'free_snap_on' or 'free_snap_off'), mode.v, #(def.variants or {}))

            if not valid then
                text = text .. '  \n' .. ScrapBuild.reasonText(reason)
            end

            if text ~= lastText then
                lib.showTextUI(text, { position = 'right-center' })
                lastText = text
            end

            if mode.wantPlace then
                mode.wantPlace = false

                if valid then
                    local call = m.kind == 'bag' and 'scrap_shelter:bag:place' or 'scrap_shelter:objects:place'
                    local res

                    if m.kind == 'bag' then
                        res = lib.callback.await(call, false, round(ox * 1000), round(oy * 1000), round(oz * 1000), round(yaw * 10) % 3600, mode.v)
                    else
                        -- 最初の床(段ボールの床)は、家の地面の高さ(狙った点)も送る
                        res = lib.callback.await(call, false, m.kind, round(ox * 1000), round(oy * 1000), round(oz * 1000), round(yaw * 10) % 3600, mode.v, m.def.startsBase and coords.z or nil)
                    end

                    if mode ~= my then
                        break
                    end

                    if res and res.ok then
                        if res.object and res.object.base and not ScrapBuild.myBase() then
                            ScrapBuild.setMyBase(res.object.base)                      -- 段ボールの床で、家が始まった
                        end

                        ScrapBuild.notify(locale(m.kind == 'bag' and 'bag_placed' or 'build_ok'), 'success')

                        if res.left <= 0 then
                            break
                        end

                    else
                        ScrapBuild.notify(ScrapBuild.reasonText(res and res.reason or 'invalid'), 'error')
                    end
                end
            end
        elseif mode.ghost then
            local c = GetEntityCoords(ped)
            SetEntityCoordsNoOffset(mode.ghost, c.x, c.y, c.z - 50.0, false, false, false)
            mode.wantPlace = false
        end
    end

    if mode == my then
        leave()
    end
end

local startFree

local function beginFree(kind)
    local def = defOf(kind)

    ScrapBuild.sync()

    if kind ~= 'bag' and not def.startsBase and not ScrapBuild.myBase() then
        return ScrapBuild.notify(locale('build_firstfloor'), 'error')
    end

    local m = {
        kind = kind, def = def, lift = def.lift or 0.0, snap = kind ~= 'bag' and not def.floor and not def.lift and def.snap ~= false, yaw = 0.0,
        wantPlace = false, wantCancel = false, wantCycle = false,
    }

    if not prepareGhost(m, looks(kind)) then
        return ScrapBuild.notify(locale('build_unavailable'), 'error')
    end

    m.yaw = (-m.planeYaw) % 360.0
    mode = m
    ScrapBuild.freeActive = true
    CreateThread(function() inputLoop(m) end)
    CreateThread(function() freeLoop(m) end)
end

-- 別の建築アイテムを使ったら、いまのモードを、だまってやめて、そちらに切り替える
function startFree(kind)
    local def = defOf(kind)

    if ScrapBuild.asleep then
        return ScrapBuild.notify(locale('sleep_busy'), 'error')
    end

    if busy or ScrapBuild.busyDismantle() or not cfg.Enabled or not def or not def.variants then
        return
    end

    if not (mode or ScrapBuild.inBuild()) then
        return beginFree(kind)
    end

    if mode then
        mode.silent, mode.wantCancel = true, true
    end

    ScrapBuild.cancelBuild()

    CreateThread(function()
        for _ = 1, 120 do
            if not mode and not ScrapBuild.inBuild() then
                return beginFree(kind)
            end

            Wait(0)
        end
    end)
end

-- 「見えないマス」: 自分の家の、自由に置いた床(段ボールの床)の中心がある、格子のマスの一覧({ gx, gy })と、家の地面の高さ(client/build.lua の myInfo が使う)
ScrapBuild.virtualFloors = function()
    local out, seen, z0 = {}, {}, nil
    local baseId = ScrapBuild.myBase()

    for _, o in pairs(walls.items) do
        local def = defOf(o.kind)

        if baseId and o.base == baseId and def and def.floor then
            local gx, gy = Grid.cellAt(o.x, o.y, cell)
            local key = gx .. ':' .. gy
            z0 = z0 or o.z0

            if not seen[key] then
                seen[key] = true
                out[#out + 1] = { gx = gx, gy = gy }
            end
        end
    end

    return out, z0
end

-- 自分の寝袋の物(client/sleep.lua が、寝ている間、寝袋が残っているかを見る)
ScrapBuild.bagItem = function(id)
    return bags.items[id]
end

-- 自分の寝袋があるか(client/bag.lua が、復活の案内の文を決めるのに使う)
ScrapBuild.hasBag = function()
    for _, o in pairs(bags.items) do
        if o.mine then
            return true
        end
    end

    return false
end

ScrapBuild.cancelFree = function()
    if mode then
        mode.silent, mode.wantCancel = true, true
    end
end

RegisterNetEvent('scrap_shelter:client:free:start', startFree)

AddEventHandler('onResourceStop', function(resource)
    if resource ~= GetCurrentResourceName() then
        return
    end

    leave()
    walls.reset({})
    bags.reset({})
end)
