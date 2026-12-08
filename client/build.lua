-- scrap_shelter / client / build.lua
-- 建てる(クライアント側)。
--   1. 世界: サーバーから、全部の部品の一覧を受け取り、近くの分だけ「物」として出す(自分のクライアントだけの物。遠くへ行ったら消す)。
--   2. 建築モード: 部品のアイテムを使うと入る。狙った所に半透明の部品が出て、置けるときは緑・置けないときは赤の枠。E で置く・Backspace でやめる。
--   3. 自分の部品に ox_target: 「解体する」「ドアを開ける・閉める」。
-- 置いてよいかの本当の判断は、サーバー(server/build.lua)。ここの確認(shared/grid.lua の規則)は、見た目のため。
-- 階: 狙った点の高さで、どの階かが決まる(床や天井の上面を狙うと、その階)。階段は、上る向きを、最初はカメラの向きに合わせ、R で回す。

local cfg = Config.Build or {}
local cell = cfg.Cell or 2.0

-- client/free.lua(自由に置く物)との受け渡し。free.lua は、このファイルのあとに読み込まれる
ScrapBuild = { freeActive = false, owned = {} }       -- owned = このリソースが出した物(部品・半透明の物)の一覧。集める選択肢を、付けないために使う

local pieces = {}           -- [id] = { id, base, kind, gx, gy, dir, state, z0, objs = nil | { 物 } }
local slots = {}            -- [場所の鍵] = 部品の id
local myBase = nil          -- 自分の家の id
local mode = nil            -- 建築モード中: { kind, ghosts = {}, ... }
local busy = false          -- 解体・ドアの操作の最中

-- サーバーの断り方 → 画面の文(言語ファイルのキー)
local REASONS = {
    disabled = 'build_disabled', unavailable = 'build_unavailable', nochar = 'build_nochar', invalid = 'build_invalid', busy = 'build_busy',
    far = 'build_far', zfar = 'build_zfar', forbidden = 'build_forbidden', occupied = 'build_occupied', firstfloor = 'build_firstfloor',
    limit = 'build_limit', noconnect = 'build_noconnect', nofloor = 'build_nofloor', noitem = 'build_noitem', supports = 'build_supports',
    notmine = 'build_notmine', full = 'build_full', nopillar = 'build_nopillar', level = 'build_level', notempty = 'build_notempty',
    gridwall = 'build_gridwall', outside = 'build_outside', foreign = 'build_foreign', wallpillar = 'build_wallpillar', cooldown = 'bag_cooldown', notdead = 'bag_notdead',
}

local function notify(text, kind)
    lib.notify({ title = locale('title'), description = text, type = kind or 'inform' })
end

local function reasonText(reason)
    if reason == 'limit' then
        return locale('build_limit', cfg.MaxPieces)
    elseif reason == 'level' then
        return locale('build_level', cfg.MaxLevels)
    end

    return locale(REASONS[reason] or 'build_invalid')
end

-- ---- 世界(部品の物)-----------------------------------------------------------------------------------------------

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

-- 家のドア(def.fit): 本物の扉の模型(例 v_ilev_fa_frontdoor)の寸法を、ゲームから読んで、観音開きの扉の部品を組み立てる。
-- 模型の原点がどこにあっても、箱の位置で合わせる(蝶番は、ふちの両端)。扉の幅が 1 枚でふちの半分より広ければ、1 枚だけ(左の端が蝶番)。
-- 模型が無い・読み込めない・寸法が変なときは、def.parts(板のドア)にもどる。結果は、起動ごとに 1 回だけ決める(途中で変わらないように)。
local fitted = {}

local function fitLeaves(def)
    local fit = def.fit
    local hash = fit and loadModel(fit.model)

    if not hash then
        if fit then
            TriggerServerEvent('scrap_shelter:server:modelReport', { ('[door:%s] %s'):format(fit.model, locale('model_missing')) })
        end

        return nil
    end

    local mn, mx = GetModelDimensions(hash)
    SetModelAsNoLongerNeeded(hash)

    local wx, wy, hz = mx.x - mn.x, mx.y - mn.y, mx.z - mn.z
    local w, t = math.max(wx, wy), math.min(wx, wy)
    local usable = not (w < 0.5 or w > 2.0 or hz < 1.6 or hz > 3.0 or t > 0.3)

    -- 寸法をサーバーのログに残す(実機で、どの模型が使えたかを、あとで読めるように)
    TriggerServerEvent('scrap_shelter:server:modelReport', { ('[door:%s] %.2f x %.2f x %.2f  min(%.2f, %.2f, %.2f) max(%.2f, %.2f, %.2f)  %s'):format(fit.model, wx, wy, hz, mn.x, mn.y, mn.z, mx.x, mx.y, mx.z, usable and 'OK' or 'size not usable') })

    if not usable then
        return nil
    end

    local turn = wy > wx and -90.0 or 0.0              -- 扉の幅が、模型の y 軸の向きなら、90 度回して、ふちの線に合わせる
    local r = math.rad(turn)
    local cx, cy = (mn.x + mx.x) / 2, (mn.y + mx.y) / 2
    local ox = cx * math.cos(r) - cy * math.sin(r)     -- 箱の中心の、原点からのずれ(回したあと)
    local oy = cx * math.sin(r) + cy * math.cos(r)
    local half = (fit.span or 1.92) / 2
    local z = (fit.bottom or 0.0) - mn.z

    local function leaf(centerX, pivotX, angle, dy)
        return { model = fit.model, x = centerX - ox, y = dy - oy, z = z, h = turn, hinge = true, pivot = { x = pivotX, y = 0.0 }, angle = angle }
    end

    local parts

    if w <= half * 1.2 then                             -- 2 枚の観音開き(扉が、ふちの半分より少し広いまで)
        parts = { leaf(-half + w / 2, -half, -90.0, 0.0), leaf(half - w / 2, half, 90.0, w * 2 > half * 2 and 0.03 or 0.0) }
    else
        parts = { leaf(-half + w / 2, -half, -90.0, 0.0) }
    end

    return parts
end

local function partsOf(kind)
    local def = cfg.Pieces[kind]

    if def.fit then
        if fitted[kind] == nil then
            fitted[kind] = fitLeaves(def) or false
        end

        if fitted[kind] then
            return fitted[kind]
        end
    end

    return def.parts
end

local function isMine(p)
    return myBase ~= nil and p.base == myBase
end

-- 自分の部品に付ける選択肢(自分の部品かどうかは、選ぶときに見る。家を建てた直後でも、ずれないように)
local dismantle, toggleDoor

local function targetOptions(p)
    local options = {
        {
            name = 'scrap_shelter_dismantle',
            icon = 'fa-solid fa-hammer',
            label = locale('build_dismantle'),
            distance = 2.5,
            canInteract = function() return not busy and not mode and not ScrapBuild.freeActive and isMine(p) end,
            onSelect = function() dismantle(p.id) end,
        },
    }

    local doorAuto = cfg.DoorPush and cfg.DoorPush.Enabled ~= false                       -- 押して開ける(ALT の選択は出さない)

    if Grid.shape(p.kind) == 'door' and not doorAuto then
        options[#options + 1] = {
            name = 'scrap_shelter_door_open',
            icon = 'fa-solid fa-door-open',
            label = locale('build_door_open'),
            distance = 2.5,
            canInteract = function() return not busy and not mode and not ScrapBuild.freeActive and isMine(p) and (p.state or 0) == 0 end,
            onSelect = function() toggleDoor(p.id) end,
        }
        options[#options + 1] = {
            name = 'scrap_shelter_door_close',
            icon = 'fa-solid fa-door-closed',
            label = locale('build_door_close'),
            distance = 2.5,
            canInteract = function() return not busy and not mode and not ScrapBuild.freeActive and isMine(p) and (p.state or 0) ~= 0 end,
            onSelect = function() toggleDoor(p.id) end,
        }
    end

    return options
end

-- ドアの状態(0 閉・1 開く側へ開いている・2 反対へ開いている)を、開き具合(0・1・-1)に
local function ratioOf(state)
    if state == 1 then
        return 1.0
    elseif state == 2 then
        return -1.0
    end

    return 0.0
end

local function spawn(p)
    local def = cfg.Pieces and cfg.Pieces[p.kind]

    if p.objs or not def then
        return
    end

    p.objs = {}
    p.parts = partsOf(p.kind)
    local list = {}

    for i, part in ipairs(p.parts) do
        local hash = loadModel(part.model)

        if hash then
            local x, y, z, h = Grid.partWorld(p, part, p.z0, cell, ratioOf(p.state))
            local obj = CreateObjectNoOffset(hash, x, y, z, false, false, false)
            SetEntityHeading(obj, h)
            FreezeEntityPosition(obj, true)
            SetEntityCollision(obj, true, true)
            SetModelAsNoLongerNeeded(hash)
            p.objs[i] = obj
            ScrapBuild.owned[obj] = true
            list[#list + 1] = obj
        end
    end

    if #list > 0 then
        exports.ox_target:addLocalEntity(list, targetOptions(p))
    end
end

local function despawn(p)
    if not p.objs then
        return
    end

    for _, obj in pairs(p.objs) do
        ScrapBuild.owned[obj] = nil
        exports.ox_target:removeLocalEntity(obj)

        if DoesEntityExist(obj) then
            DeleteEntity(obj)
        end
    end

    p.objs, p.parts = nil, nil
    p.swing, p.swingToken = nil, nil                                  -- 動いている途中なら、止める(出し直すときは、state の状態から)
end

local function nearEnough(p, maxDist)
    local x, y = Grid.anchor(p.kind, p.gx, p.gy, p.dir, cell)
    local c = GetEntityCoords(cache.ped)
    local dx, dy = x - c.x, y - c.y
    return dx * dx + dy * dy < maxDist * maxDist
end

local function addPiece(d)
    local old = pieces[d.id]

    if old then
        despawn(old)
    end

    local p = { id = d.id, base = d.base, kind = d.kind, gx = d.gx, gy = d.gy, dir = d.dir or 0, lvl = d.lvl or 0, state = d.state or 0, z0 = d.z0 }
    p.slots = Grid.slots(p.kind, p.gx, p.gy, p.dir, p.lvl)
    pieces[p.id] = p

    for _, s in ipairs(p.slots) do
        slots[s] = p.id
    end

    if nearEnough(p, cfg.RenderRadius) then
        spawn(p)
    end
end

local function removePiece(id)
    local p = pieces[id]

    if not p then
        return
    end

    despawn(p)

    for _, s in ipairs(p.slots) do
        slots[s] = nil
    end

    pieces[id] = nil
end

-- ドアの扉を、開き具合 ratio(0 = 閉じている・1 = 開く側へ全部・-1 = 反対へ全部)に動かす。軸のまわりで回るので、向きだけでなく、位置も動かす
local function swingTo(p, ratio)
    for i, part in ipairs(p.parts or {}) do
        if part.hinge and p.objs and p.objs[i] and DoesEntityExist(p.objs[i]) then
            local x, y, z, h = Grid.partWorld(p, part, p.z0, cell, ratio)
            SetEntityCoordsNoOffset(p.objs[i], x, y, z, false, false, false)
            SetEntityHeading(p.objs[i], h)
        end
    end
end

-- ドアの開け閉め: ふつうのドアのように、ゆっくり回る(DoorSwingTime)。途中で逆に動かしても、いまの角度から、なめらかに動く
local function setDoor(id, state)
    local p = pieces[id]

    if not p then
        return
    end

    if p.state == state then
        return                                       -- もう、その状態(動いている途中でも、そのまま)
    end

    local target = ratioOf(state)
    local from = p.swing or ratioOf(p.state)
    p.state = state

    if not p.objs then
        p.swing = target
        return
    end

    local token = {}
    p.swingToken = token
    local duration = cfg.DoorSwingTime or 700

    if duration <= 0 then
        p.swing = target
        return swingTo(p, target)
    end

    CreateThread(function()
        local t0 = GetGameTimer()

        while p.swingToken == token and p.objs do
            local k = math.min((GetGameTimer() - t0) / duration, 1.0)
            local eased = k * k * (3 - 2 * k)                                  -- 動き出しと止まりが、やわらかい
            p.swing = from + (target - from) * eased
            swingTo(p, p.swing)

            if k >= 1.0 then
                break
            end

            Wait(0)
        end
    end)
end

-- サーバーから、全部の一覧をもらう(起動・接続・建築モードに入るとき)
local function sync()
    local res = lib.callback.await('scrap_shelter:build:list', false)

    if not res then
        return false
    end

    for _, p in pairs(pieces) do
        despawn(p)
    end

    pieces, slots = {}, {}
    myBase = res.mine

    for _, d in ipairs(res.pieces or {}) do
        addPiece(d)
    end

    if ScrapBuild.onSync then
        ScrapBuild.onSync(res)
    end

    return true
end

-- 近づいた部品を出し、遠ざかった部品を消す
CreateThread(function()
    while true do
        if cache.ped and next(pieces) then
            for _, p in pairs(pieces) do
                if not p.objs and nearEnough(p, cfg.RenderRadius) then
                    spawn(p)
                elseif p.objs and not nearEnough(p, cfg.DespawnRadius) then
                    despawn(p)
                end
            end
        end

        Wait(1000)
    end
end)

-- ---- 解体・ドア ---------------------------------------------------------------------------------------------------

function dismantle(id)
    if busy then
        return
    end

    busy = true

    local done = lib.progressCircle({
        duration = cfg.DismantleTime,
        label = locale('build_dismantling'),
        position = 'bottom',
        useWhileDead = false,
        canCancel = true,
        disable = { move = true, car = true, combat = true },
        anim = (Config.Gather or {}).Anim,
    })

    if done then
        local res = lib.callback.await('scrap_shelter:build:remove', false, id)

        if res and res.ok then
            notify(locale('build_removed'), 'success')
        else
            notify(reasonText(res and res.reason or 'invalid'), 'error')
        end
    end

    busy = false
end

function toggleDoor(id)
    if busy then
        return
    end

    busy = true
    local res = lib.callback.await('scrap_shelter:build:door', false, id)
    busy = false

    if res and res.ok then
        setDoor(id, res.state)
    else
        notify(reasonText(res and res.reason or 'invalid'), 'error')
    end
end

-- ---- 建築モード ---------------------------------------------------------------------------------------------------

-- 自分の家の様子(無ければ nil)
local function myInfo()
    if not myBase then
        return nil
    end

    local info = { z0 = nil, count = 0 }
    local mine = {}

    for _, p in pairs(pieces) do
        if p.base == myBase then
            info.z0 = p.z0
            info.count = info.count + 1
            mine[#mine + 1] = p
        end
    end

    -- 「見えないマス」: 自由に置いた段ボールの床の、マス(client/free.lua が教える)。あれば、その家に、柱などを足せる
    local virtual, vz0 = {}, nil

    if ScrapBuild.virtualFloors then
        virtual, vz0 = ScrapBuild.virtualFloors()
    end

    info.z0 = info.z0 or vz0
    info.virtual = virtual
    info.sets = Grid.Sets.build(mine, virtual)
    return (info.count > 0 or #virtual > 0) and info or nil
end

local function destroyGhosts()
    if not mode then
        return
    end

    for _, g in pairs(mode.ghosts) do
        ScrapBuild.owned[g] = nil

        if DoesEntityExist(g) then
            DeleteEntity(g)
        end
    end

    mode.ghosts = {}
end

local function createGhosts(kind)
    local ghosts = {}
    local c = GetEntityCoords(cache.ped)

    for i, part in ipairs(partsOf(kind)) do
        local hash = loadModel(part.model)

        if hash then
            local g = CreateObjectNoOffset(hash, c.x, c.y, c.z - 50.0, false, false, false)
            SetEntityAlpha(g, cfg.GhostAlpha, false)
            SetEntityCollision(g, false, false)
            FreezeEntityPosition(g, true)
            SetModelAsNoLongerNeeded(hash)
            ghosts[i] = g
            ScrapBuild.owned[g] = true
        end
    end

    return ghosts
end

local function moveGhosts(kind, gx, gy, dir, z0, lvl)
    for i, part in ipairs(partsOf(kind)) do
        local g = mode.ghosts[i]

        if g then
            local x, y, z, h = Grid.partWorld({ kind = kind, gx = gx, gy = gy, dir = dir, lvl = lvl }, part, z0, cell, false)
            SetEntityCoordsNoOffset(g, x, y, z, false, false, false)
            SetEntityHeading(g, h)
        end
    end
end

local function hideGhosts()
    local c = GetEntityCoords(cache.ped)

    for _, g in pairs(mode.ghosts) do
        SetEntityCoordsNoOffset(g, c.x, c.y, c.z - 50.0, false, false, false)
    end
end

local function drawTarget(kind, gx, gy, dir, z0, lvl, valid)
    local r, g, b = 70, 200, 90

    if not valid then
        r, g, b = 230, 60, 50
    end

    local base = z0 + lvl * Grid.levelHeight()                 -- この階の、床の面の高さ
    local x1, y1 = gx * cell, gy * cell
    local x2, y2, z1, z2

    local shape = Grid.shape(kind)

    if shape == 'floor' then
        x2, y2, z1, z2 = x1 + cell, y1 + cell, base, base + 0.12
    elseif shape == 'ceiling' then
        x2, y2, z1, z2 = x1 + cell, y1 + cell, base + cfg.WallHeight, base + cfg.WallHeight + 0.12
    elseif shape == 'pillar' then
        x1, y1 = gx * cell - 0.15, gy * cell - 0.15
        x2, y2, z1, z2 = x1 + 0.3, y1 + 0.3, base, base + cfg.WallHeight
    elseif dir == 0 then
        x2, y2, z1, z2 = x1 + cell, y1 + 0.1, base, base + cfg.WallHeight
        y1 = y1 - 0.1
    else
        x2, y2, z1, z2 = x1 + 0.1, y1 + cell, base, base + cfg.WallHeight
        x1 = x1 - 0.1
    end

    DrawBox(x1, y1, z1, x2, y2, z2, r, g, b, 80)
end

-- 狙った点の高さ → 階(床や天井の上面を狙うと、その階。0 〜 MaxLevels - 1)
local function levelAt(z, z0)
    local L = math.floor((z - z0 + 0.6) / Grid.levelHeight())
    return math.max(0, math.min(L, (cfg.MaxLevels or 3) - 1))
end

-- 狙った点 → 置く場所(マス・ふち・格子点、向き、階)。first = 最初の床(家が無い)
local function targetOf(kind, x, y, z, z0, first)
    local shape = Grid.shape(kind)
    local lvl = (first or shape == 'floor') and 0 or levelAt(z, z0)

    if shape == 'pillar' then
        local gx, gy = Grid.nearestVertex(x, y, cell)
        return gx, gy, 0, lvl
    elseif Grid.isEdgeKind(kind) then
        local gx, gy, dir = Grid.nearestEdge(x, y, cell)
        return gx, gy, dir, lvl
    end

    local gx, gy = Grid.cellAt(x, y, cell)
    return gx, gy, 0, lvl
end

-- 置けるか(見た目のための確認。サーバーも、同じ規則で、もう一度確かめる)
local function check(kind, gx, gy, dir, info, z0, lvl)
    local piece = { kind = kind, gx = gx, gy = gy, dir = dir, lvl = lvl }
    local ax, ay = Grid.anchor(kind, gx, gy, dir, cell)

    if Grid.inForbidden(ax, ay, cfg.Forbidden) then
        return false, 'forbidden'
    end

    local cx, cy, ch = Grid.center(piece, cell, cfg.WallHeight)
    local p = GetEntityCoords(cache.ped)
    local dx, dy, dz = p.x - cx, p.y - cy, p.z - (z0 + lvl * Grid.levelHeight() + ch)

    if math.sqrt(dx * dx + dy * dy + dz * dz) > cfg.PlaceRange - 0.5 then
        return false, 'far'
    end

    local ctx = {
        cfg = cfg,
        occupied = function(slot) return slots[slot] ~= nil end,
        hasBase = info ~= nil,
        count = info and info.count or 0,
        sets = info and info.sets or { floors = {}, decks = {}, pillars = {} },
    }

    return Grid.Rules.check(ctx, kind, gx, gy, dir, lvl)
end

local function leaveBuild()
    if not mode then
        return
    end

    destroyGhosts()
    mode = nil
    lib.hideTextUI()
end

-- キー入力は、毎フレーム動く別のループで受け取る(狙いのレイキャストは、1 フレーム以上かかるので、押した瞬間を取りこぼさないように)
local function inputLoop(my)
    while mode == my do
        -- 建築モードの間は、撃つ・殴るを止める
        DisableControlAction(0, 24, true)
        DisableControlAction(0, 25, true)
        DisableControlAction(0, 257, true)
        DisableControlAction(0, 140, true)
        DisableControlAction(0, 141, true)
        DisableControlAction(0, 142, true)

        if IsControlJustPressed(0, 38) then
            mode.wantPlace = true
        end

        if IsControlJustPressed(0, 177) then
            mode.wantCancel = true
        end

        Wait(0)
    end
end

local function buildLoop(my)
    local kind = mode.kind
    local def = cfg.Pieces[kind]
    local lastKey, lastText = nil, nil

    while mode == my do
        local ped = cache.ped

        if IsEntityDead(ped) or IsPedInAnyVehicle(ped, false) then
            break
        end

        if mode.wantCancel then
            if not mode.silent then
                notify(locale('build_cancelled'))
            end

            break
        end

        -- 家があるときは、自分の部品(物)にも当てる(上の階の床・天井の上面を狙えるように)。最初の床は、地面だけ(物の上に、地面の高さを決めない)
        local hit, _, coords = lib.raycast.fromCamera(myInfo() and 17 or 1, 4, cfg.AimRange)       -- 1 フレーム以上待つ

        if mode ~= my then
            break
        end

        if hit then
            local info = myInfo()
            local z0 = info and info.z0 or coords.z

            -- 「見えないマス」(段ボールの床のマス)を、うすく見せる(柱などを、どのマスの角に置けるかが分かるように)
            for _, c in ipairs(info and info.virtual or {}) do
                DrawBox(c.gx * cell, c.gy * cell, z0 + 0.01, (c.gx + 1) * cell, (c.gy + 1) * cell, z0 + 0.05, 220, 220, 220, 45)
            end
            local gx, gy, dir, lvl = targetOf(kind, coords.x, coords.y, coords.z, z0, info == nil)
            local valid, reason = check(kind, gx, gy, dir, info, z0, lvl)
            local key = ('%d:%d:%d:%d:%.2f'):format(gx, gy, dir, lvl, z0)

            if key ~= lastKey then
                moveGhosts(kind, gx, gy, dir, z0, lvl)
                lastKey = key
            end

            drawTarget(kind, gx, gy, dir, z0, lvl, valid)

            local text = locale('build_hint', locale(def.label))

            if not valid then
                text = text .. '  \n' .. reasonText(reason)
            end

            if text ~= lastText then
                lib.showTextUI(text, { position = 'right-center' })
                lastText = text
            end

            if mode.wantPlace then
                mode.wantPlace = false

                if valid then
                    local res = lib.callback.await('scrap_shelter:build:place', false, kind, gx, gy, dir, z0, lvl)

                    if res and res.ok then
                        myBase = res.piece.base
                        notify(locale('build_ok'), 'success')

                        if res.left <= 0 then
                            break
                        end
                    else
                        notify(reasonText(res and res.reason or 'invalid'), 'error')
                    end

                    lastKey = nil
                end
            end
        else
            hideGhosts()
            lastKey = nil
            mode.wantPlace = false
        end
    end

    if mode == my then
        leaveBuild()
    end
end

local startBuild

local function beginBuild(kind)
    sync()

    if not myInfo() and Grid.shape(kind) ~= 'floor' then
        return notify(locale('build_firstfloor'), 'error')
    end

    local m = { kind = kind, ghosts = createGhosts(kind), wantPlace = false, wantCancel = false }
    mode = m
    CreateThread(function() inputLoop(m) end)
    CreateThread(function() buildLoop(m) end)
end

-- 別の建築アイテム(部品・壁)を使ったら、いまのモードを、だまってやめて、そちらに切り替える
function startBuild(kind)
    if ScrapBuild.asleep then
        return notify(locale('sleep_busy'), 'error')
    end

    if busy or not cfg.Enabled or not (cfg.Pieces and cfg.Pieces[kind]) then
        return
    end

    if not (mode or ScrapBuild.freeActive) then
        return beginBuild(kind)
    end

    if mode then
        mode.silent, mode.wantCancel = true, true
    end

    if ScrapBuild.cancelFree then
        ScrapBuild.cancelFree()
    end

    CreateThread(function()
        for _ = 1, 120 do
            if not mode and not ScrapBuild.freeActive then
                return beginBuild(kind)
            end

            Wait(0)
        end
    end)
end

-- free.lua が使う
ScrapBuild.notify = notify
ScrapBuild.reasonText = reasonText
ScrapBuild.sync = function() return sync() end
ScrapBuild.busy = function() return busy or mode ~= nil end
ScrapBuild.busyDismantle = function() return busy end
ScrapBuild.cancelBuild = function() if mode then mode.silent, mode.wantCancel = true, true end end
ScrapBuild.inBuild = function() return mode ~= nil end
ScrapBuild.myBase = function() return myBase end
ScrapBuild.setMyBase = function(id) myBase = id end

-- ほかの人の家の骨組み(寝袋・段ボールの床が、他人の家の範囲に入らないかの確認用): { { base = 家の番号, pieces = { 部品 }, z0 = 高さ } ... }
ScrapBuild.others = function()
    local byBase, out = {}, {}

    for _, p in pairs(pieces) do
        if p.base ~= myBase then
            local g = byBase[p.base]

            if not g then
                g = { base = p.base, pieces = {}, z0 = p.z0 }
                byBase[p.base] = g
                out[#out + 1] = g
            end

            g.pieces[#g.pieces + 1] = p
        end
    end

    return out
end

-- 自分の家の骨組みの一覧と、地面の高さ(家が無ければ nil)
ScrapBuild.mine = function()
    local list, z0 = {}, nil

    for _, p in pairs(pieces) do
        if myBase and p.base == myBase then
            list[#list + 1] = p
            z0 = p.z0
        end
    end

    return #list > 0 and list or nil, z0
end

-- 管理者: 置いたドアの模型を、差し替えて試す(/scrap_doormodel <モデル名>。off = 既定の見た目。名前なし = 今の状態を見る)
local FIT_TEXT = {
    door = { ok = 'door_model_ok', fail = 'door_model_fail', off = 'door_model_off', current = 'door_model_current' },
}

local function setFitModel(kind, name)
    local def = cfg.Pieces and cfg.Pieces[kind]
    local text = FIT_TEXT[kind]

    if not def then
        return
    end

    if name == nil or name == '' then
        local cur = def.fit and def.fit.model or nil
        return notify(cur and locale(text.current, cur, fitted[kind] and 'OK' or 'default') or locale(text.off))
    end

    if name == 'off' then
        def.fit = nil
    else
        def.fit = { model = name, span = 1.92, bottom = 0.0 }
    end

    fitted = {}

    for _, p in pairs(pieces) do
        if Grid.shape(p.kind) == kind and p.objs then
            despawn(p)

            if nearEnough(p, cfg.RenderRadius) then
                spawn(p)
            end
        end
    end

    if name == 'off' then
        notify(locale(text.off))
    elseif fitted[kind] then
        notify(locale(text.ok, name), 'success')
    else
        notify(locale(text.fail, name), 'error')
    end
end

RegisterNetEvent('scrap_shelter:client:doormodel', function(name) setFitModel('door', name) end)

RegisterNetEvent('scrap_shelter:client:build:start', startBuild)

RegisterNetEvent('scrap_shelter:client:build:add', function(d)
    if type(d) == 'table' and d.id then
        addPiece(d)
    end
end)

RegisterNetEvent('scrap_shelter:client:build:remove', function(id)
    removePiece(id)
end)

RegisterNetEvent('scrap_shelter:client:build:door', function(id, state)
    setDoor(id, state)
end)

-- ---- ふつうのドアのように -----------------------------------------------------------------------------------------------------

-- ドア: 前進キーで押すと開く(人がいる側と反対へ開くので、どちらからでも開く)。離れると閉まる。
-- 開け閉めできるのは持ち主だけ(ほかの人には、「持ち主だけ」と出る)。サーバーには「状態(0 閉・1 / 2 = 開く側)」を頼む(同じ状態なら、サーバーは何もしない)
local function askDoor(p, want)
    CreateThread(function()
        local res = lib.callback.await('scrap_shelter:build:door', false, p.id, want)

        if res and res.ok then
            setDoor(p.id, res.state)
        end
    end)
end

CreateThread(function()
    local lastNotice = -100000

    while true do
        local push = cfg.DoorPush
        local sleep = 250
        local ped = cache.ped

        if push and push.Enabled ~= false and ped and not IsEntityDead(ped) and not IsPedInAnyVehicle(ped, false) then
            local c = GetEntityCoords(ped)
            local now = GetGameTimer()
            local H = Grid.levelHeight()
            local forward = math.rad(GetEntityHeading(ped))
            local fx, fy = -math.sin(forward), math.cos(forward)
            local pressing = IsControlPressed(0, 32)
            local feet = c.z - 1.0

            for _, p in pairs(pieces) do
                if p.objs and Grid.shape(p.kind) == 'door' then
                    local s, t = Grid.doorSide(p, cell, c.x, c.y)
                    local base = p.z0 + (p.lvl or 0) * H
                    local sameLevel = feet > base - 1.0 and feet < base + 1.6

                    if sameLevel and math.abs(t) <= (push.HalfSpan or 1.0) + 1.0 and math.abs(s) <= 2.5 then
                        sleep = 50
                    end

                    if (p.state or 0) ~= 0 then
                        p.pushT = nil                                          -- 開いている(閉めるのは、サーバー。DoorCloseDelay)
                    elseif sameLevel and math.abs(s) <= (push.Reach or 0.75) and math.abs(t) <= (push.HalfSpan or 1.0) then
                        -- ドアにぶつかっている: ドアの方向へ、前進キーを押し続けている(止まって見えても、押している間は数える)
                        local toward = s > 0 and -1.0 or 1.0                                  -- ドアの線へ向かう向き(開く側の法線 n = (sin h, -cos h) の、どちら向きか)
                        local _, _, ah = Grid.anchor(p.kind, p.gx, p.gy, p.dir, cell)
                        local nx, ny = math.sin(math.rad(ah)), -math.cos(math.rad(ah))
                        local facing = (fx * nx + fy * ny) * toward >= math.cos(math.rad(push.FaceAngle or 60.0))

                        if pressing and facing then
                            p.pushT = p.pushT or now

                            if now - p.pushT >= (push.Dwell or 150) and now >= (p.autoAt or 0) then
                                p.autoAt = now + 1200

                                if isMine(p) then
                                    askDoor(p, s > 0 and 2 or 1)                               -- 人がいる側と反対へ開く
                                elseif now - lastNotice >= (push.LockedNotice or 5000) then
                                    lastNotice = now
                                    notify(locale('door_locked'), 'error')
                                end
                            end
                        else
                            p.pushT = nil
                        end
                    else
                        p.pushT = nil
                    end
                end
            end
        end

        Wait(sleep)
    end
end)

-- 起動のとき・接続のとき、一覧を受け取る
CreateThread(function()
    Wait(1500)
    sync()
end)

AddEventHandler('onResourceStop', function(resource)
    if resource ~= GetCurrentResourceName() then
        return
    end

    leaveBuild()

    for _, p in pairs(pieces) do
        despawn(p)
    end
end)
