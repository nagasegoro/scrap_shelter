-- scrap_shelter / server / build.lua
-- 建てる: 部品を置く・外す・ドアを開け閉めする。サーバーが正(クライアントの言うことは、信用しない)。
--
-- 家(base)= 1 人(キャラクター)に 1 軒。最初の床が、家の地面の高さ(z0)を決める。部品は、2 m の格子に合わせて置く(shared/grid.lua)。
-- クライアントは、置く前の確認(見た目)に、同じ規則(Grid.Rules)を使うが、本当の判定は、ここ:
--   持ち主 = 自分 / 自分の近く(PlaceRange)/ 建てられない円の外 / 同じ場所に無い / つながっている(最初は床から)/ 上限(MaxPieces)/ 部品のアイテムを持っている
-- 置いた部品は、データベースに保存し、全員のクライアントに知らせる(クライアントが、近くの分だけ、物として出す)。
-- 外す・ドアの開け閉めは、持ち主だけ(仲間は M3d)。床・柱・天井を外すと、支えを失う部品が出るときは、断る。
-- 壁は、格子ではなく、自由に置く物(壁材。server/objects.lua)。Config.Build.GridWalls = false(既定)のとき、格子の壁(wall)は、新しく置けない。
-- 階(lvl)・柱・階段: 上の階の床 = 下の階の天井。天井は、角に柱が要る。階段は、2 マスぶんを押さえ、上の端に天井が要る(shared/grid.lua)。

Build = {}

local cfg = Config.Build or {}
local cell = cfg.Cell or 2.0
local ADMIN = Config.AdminPrincipal or 'group.admin'

local bases = {}            -- [家の id] = { id, owner, z0, pieces = { [部品の id] = 部品 }, count }
local byOwner = {}          -- [持ち主] = 家の id
local pieces = {}           -- [部品の id] = { id, base, kind, gx, gy, dir, lvl, state, slot(先頭の鍵。データベースにも入る), slots(押さえる鍵の全部) }
local slots = {}            -- [場所の鍵] = 部品の id(置いている最中は true)
local working = {}          -- [持ち主] = true(置く・外すの最中。同時に 2 つ進めない)
local lastAction = {}       -- [src] = 最後の操作のミリ秒(連打の制限)
local itemKind = {}         -- [アイテム名] = 部品の種類
local itemMaterial = {}     -- [アイテム名] = 壁材の種類(自由に置く。server/objects.lua)
local ready = false

local MIN_INTERVAL = 250

local function dbg(...)
    if Config.Debug then
        print('[scrap_shelter] ' .. table.concat({ ... }, ' '))
    end
end

local function finite(v)
    return type(v) == 'number' and v == v and v > -1e5 and v < 1e5
end

local function gridInt(v)
    return math.type(v) == 'integer' and v > -50000 and v < 50000
end

-- クライアントに送る形(持ち主の識別子は、出さない)
local function dto(p)
    return { id = p.id, base = p.base, kind = p.kind, gx = p.gx, gy = p.gy, dir = p.dir, lvl = p.lvl, state = p.state, z0 = bases[p.base].z0 }
end

local function fail(reason)
    return { ok = false, reason = reason }
end

local function throttled(src)
    local t = GetGameTimer()

    if lastAction[src] and t - lastAction[src] < MIN_INTERVAL then
        return true
    end

    lastAction[src] = t
    return false
end

-- 体と部品の中心の距離(m)。体が無ければ nil
local function distanceTo(src, piece, z0)
    local ped = GetPlayerPed(src)

    if not ped or ped == 0 then
        return nil
    end

    local p = GetEntityCoords(ped)
    local cx, cy, ch = Grid.center(piece, cell, cfg.WallHeight)
    local dx, dy, dz = p.x - cx, p.y - cy, p.z - (z0 + (piece.lvl or 0) * Grid.levelHeight() + ch)
    return math.sqrt(dx * dx + dy * dy + dz * dz), p
end

-- 自分の部品の一覧(骨組みの一覧を作る元)
local function listOf(base, except)
    local out = {}

    if base then
        for _, p in pairs(base.pieces) do
            if p ~= except then
                out[#out + 1] = p
            end
        end
    end

    return out
end

-- 「見えないマス」(自由に置いた段ボールの床の、マス)。無ければ、空の一覧
local function virtualOf(base)
    return base and Objects and Objects.virtualFloors(base) or {}
end

local function context(base)
    local virtual = virtualOf(base)

    return {
        cfg = cfg,
        occupied = function(slot) return slots[slot] ~= nil end,
        hasBase = base ~= nil and (base.count > 0 or #virtual > 0),          -- 骨組み(格子の部品)か、段ボールの床(見えないマス)が、あるか。どちらも無い家は、最初の格子の床を、どこにでも置ける
        count = base and base.count or 0,
        sets = Grid.Sets.build(listOf(base), virtual),
    }
end

local function addToMemory(base, p)
    pieces[p.id] = p
    base.pieces[p.id] = p
    base.count = base.count + 1

    for _, s in ipairs(p.slots) do
        slots[s] = p.id
    end
end

local function removeFromMemory(p)
    local base = bases[p.base]
    pieces[p.id] = nil

    for _, s in ipairs(p.slots) do
        slots[s] = nil
    end

    if base then
        base.pieces[p.id] = nil
        base.count = base.count - 1
    end
end

local function dropBase(base)
    bases[base.id] = nil
    byOwner[base.owner] = nil
end

-- ---- 置く ---------------------------------------------------------------------------------------------------------

local function place(src, kind, gx, gy, dir, z0, lvl)
    if not cfg.Enabled then
        return fail('disabled')
    end

    if not ready then
        return fail('unavailable')
    end

    local owner = Bridge.playerKey(src)

    if not owner then
        return fail('nochar')
    end

    local def = type(kind) == 'string' and cfg.Pieces and cfg.Pieces[kind]

    if not def or not gridInt(gx) or not gridInt(gy) then
        return fail('invalid')
    end

    local shape = Grid.shape(kind)

    if shape == 'wall' and not cfg.GridWalls then
        return fail('gridwall')             -- 壁は、壁材(自由に置く)で作る。格子の壁は、新しくは置けない(置いた分は、残る・外せる)
    end

    if shape == 'wall' or shape == 'door' then
        if dir ~= 0 and dir ~= 1 then
            return fail('invalid')
        end
    else
        dir = 0
    end

    if lvl == nil then
        lvl = 0
    end

    if math.type(lvl) ~= 'integer' then
        return fail('invalid')
    end

    if throttled(src) or working[owner] then
        return fail('busy')
    end

    local base = bases[byOwner[owner]]

    -- 高さ: 家があれば、その z0。最初の床は、申告された地面の高さ(自分の足元から、あまり離れていないこと)
    if base then
        z0 = base.z0
    elseif not finite(z0) then
        return fail('invalid')
    end

    local piece = { kind = kind, gx = gx, gy = gy, dir = dir, lvl = lvl }
    local dist, ped = distanceTo(src, piece, z0)

    if not dist or dist > cfg.PlaceRange then
        return fail('far')
    end

    if not base and math.abs(z0 - (ped.z - 1.0)) > cfg.ZTolerance then
        return fail('zfar')
    end

    local cx, cy = Grid.anchor(kind, gx, gy, dir, cell)

    if Grid.inForbidden(cx, cy, cfg.Forbidden) then
        return fail('forbidden')
    end

    local ok, reason = Grid.Rules.check(context(base), kind, gx, gy, dir, lvl)

    if not ok then
        return fail(reason)
    end

    if Bridge.itemCount(src, def.item) < 1 then
        return fail('noitem')
    end

    -- ここから先は、データベースを待つ(待っている間に、ほかの操作が割り込まないように、場所と持ち主を押さえる)
    local slotList = Grid.slots(kind, gx, gy, dir, lvl)

    for _, s in ipairs(slotList) do
        slots[s] = true
    end

    working[owner] = true

    local newBaseId, pieceId
    local done, err = pcall(function()
        if not base then
            newBaseId = Store.baseInsert(owner, z0)

            if not newBaseId then
                error('base insert failed')
            end
        end

        pieceId = Store.pieceInsert(base and base.id or newBaseId, kind, gx, gy, dir, lvl, slotList[1])

        if not pieceId then
            error('piece insert failed')
        end
    end)

    if done and not Bridge.removeItem(src, def.item, 1) then
        done, err = false, 'no item'
    end

    if not done then
        -- 戻す(部品の行が書けていたら消す。新しく作った家が空なら、それも消す)
        if pieceId then
            pcall(Store.pieceDelete, pieceId)
        end

        if newBaseId then
            pcall(Store.baseDelete, newBaseId)
        end

        for _, s in ipairs(slotList) do
            slots[s] = nil
        end

        working[owner] = nil
        dbg('place failed', tostring(err))
        return fail(err == 'no item' and 'noitem' or 'unavailable')
    end

    if not base then
        base = { id = newBaseId, owner = owner, z0 = z0, pieces = {}, count = 0 }
        bases[base.id] = base
        byOwner[owner] = base.id
    end

    local p = { id = pieceId, base = base.id, kind = kind, gx = gx, gy = gy, dir = dir, lvl = lvl, state = 0, slot = slotList[1], slots = slotList }
    addToMemory(base, p)
    working[owner] = nil

    TriggerClientEvent('scrap_shelter:client:build:add', -1, dto(p))
    dbg('place', tostring(src), slotList[1])
    return { ok = true, piece = dto(p), left = Bridge.itemCount(src, def.item) }
end

-- ---- 外す ---------------------------------------------------------------------------------------------------------

local function ownPiece(src, id)
    local owner = Bridge.playerKey(src)
    local p = math.type(id) == 'integer' and pieces[id]

    if not owner then
        return nil, 'nochar'
    end

    if not p then
        return nil, 'invalid'
    end

    local base = bases[p.base]

    if not base or base.owner ~= owner then
        return nil, 'notmine'
    end

    local dist = distanceTo(src, p, base.z0)

    if not dist or dist > cfg.PlaceRange then
        return nil, 'far'
    end

    return p, nil, base, owner
end

local function remove(src, id)
    if not ready then
        return fail('unavailable')
    end

    local p, reason, base, owner = ownPiece(src, id)

    if not p then
        return fail(reason)
    end

    if throttled(src) or working[owner] then
        return fail('busy')
    end

    -- 外すと、上の部品(柱・天井・壁・ドア・階段)が支えを失うときは、断る(先に、上の部品から外す)。
    -- 「外す前は支えられていて、外したあとに失う物」だけを数える(柱の規則を足す前に置いた天井などが、ほかの部品を外せなくしないように)
    local others = listOf(base, p)

    local virtual = virtualOf(base)

    if Grid.Rules.orphans(others, Grid.Sets.build(others, virtual), cfg, Grid.Sets.build(listOf(base), virtual)) then
        return fail('supports')
    end

    -- 自由に置いた物(壁材)が、範囲の外になるときも、断る
    if Objects and not Objects.supportedWithout(base, p) then
        return fail('supports')
    end

    working[owner] = true

    local done, err = pcall(Store.pieceDelete, p.id)

    if not done then
        working[owner] = nil
        dbg('remove failed', tostring(err))
        return fail('unavailable')
    end

    removeFromMemory(p)

    if base.count <= 0 and not (Objects and Objects.any(base)) then
        pcall(Store.baseDelete, base.id)
        dropBase(base)
    end

    working[owner] = nil          -- 解体した部品は、持ち物に戻らない(壊れる)
    TriggerClientEvent('scrap_shelter:client:build:remove', -1, p.id)
    dbg('remove', tostring(src), tostring(p.slot))
    return { ok = true }
end

-- 火・襲撃などで壊れたとき(持ち主の操作ではない): 支えの判定・アイテムを使わない。アイテムは戻らない(server/damage.lua から)。
-- 最後の部品が壊れて、家が空になったら、家と、残った壁材・全部を片付ける(骨組みの無い家には、新しい床を置けないので)
function Build.destroy(id)
    local p = pieces[id]

    if not p then
        return false
    end

    local base = bases[p.base]
    pcall(Store.pieceDelete, p.id)
    removeFromMemory(p)
    TriggerClientEvent('scrap_shelter:client:build:remove', -1, p.id)

    if base and base.count <= 0 and not (Objects and Objects.any(base)) then
        pcall(Store.baseDelete, base.id)
        dropBase(base)
    end

    return true
end

-- ---- ドア ---------------------------------------------------------------------------------------------------------

-- 開いたドアは、DoorCloseDelay(ミリ秒)のあと、ひとりでに閉まる(サーバーが閉める = 持ち主が遠くへ行っても・いなくなっても、開けっ放しにならない。ドアのそばにいても閉まる)
local function scheduleClose(p)
    p.closeToken = (p.closeToken or 0) + 1
    local delay = cfg.DoorCloseDelay or 0

    if delay <= 0 or (p.state or 0) == 0 then
        return
    end

    local token = p.closeToken

    SetTimeout(delay, function()
        if pieces[p.id] == p and p.closeToken == token and (p.state or 0) ~= 0 then
            if pcall(Store.pieceState, p.id, 0) then
                p.state = 0
                TriggerClientEvent('scrap_shelter:client:build:door', -1, p.id, 0)
            end
        end
    end)
end

local function toggleDoor(src, id, want)
    if not ready then
        return fail('unavailable')
    end

    local p, reason = ownPiece(src, id)

    if not p then
        return fail(reason)
    end

    if Grid.shape(p.kind) ~= 'door' then
        return fail('invalid')
    end

    -- want: 0 = 閉じる・1 = 開ける・2 = 反対側へ開ける(押して開ける・離れると閉まる、の自動の開け閉め)。省略 = 開いていれば閉じ、閉じていれば開ける(1)
    if want ~= nil and want ~= 0 and want ~= 1 and want ~= 2 then
        return fail('invalid')
    end

    if want ~= nil and (p.state or 0) == want then
        return { ok = true, state = want }                    -- もう、その状態(書き込まない)
    end

    if throttled(src) then
        return fail('busy')
    end

    local state = want or ((p.state or 0) ~= 0 and 0 or 1)
    local done = pcall(Store.pieceState, p.id, state)

    if not done then
        return fail('unavailable')
    end

    p.state = state
    scheduleClose(p)
    TriggerClientEvent('scrap_shelter:client:build:door', -1, p.id, state)
    return { ok = true, state = state }
end

-- ---- 一覧(クライアントが、起動・接続のときに、全部受け取る)-------------------------------------------------------------------

local function list(src)
    local owner = Bridge.playerKey(src)
    local out = {}

    for _, p in pairs(pieces) do
        out[#out + 1] = dto(p)
    end

    table.sort(out, function(a, b) return a.id < b.id end)
    return { pieces = out, mine = owner and byOwner[owner] or nil, objects = Objects and Objects.list() or {}, bags = Bag and Bag.list(src) or {}, fires = Fire and Fire.list() or {} }
end

-- ---- 管理者: 家を片付ける -----------------------------------------------------------------------------------------------

local function clearBase(ownerKey)
    local base = bases[byOwner[ownerKey]]

    if not base then
        return 0
    end

    local ids = {}

    for id in pairs(base.pieces) do
        ids[#ids + 1] = id
    end

    table.sort(ids)

    pcall(Store.baseDelete, base.id)

    for _, id in ipairs(ids) do
        removeFromMemory(pieces[id])
        TriggerClientEvent('scrap_shelter:client:build:remove', -1, id)
    end

    local n = Objects and Objects.dropBase(base) or 0
    dropBase(base)
    return #ids + n
end

lib.addCommand('scrap_clearbase', {
    help = locale('cmd_clearbase_help'),
    params = { { name = 'target', type = 'playerId', optional = true, help = 'player id' } },
    restricted = ADMIN,
}, function(source, args)
    local target = args and args.target or source

    if not target or target == 0 then
        return print(locale('cmd_ingame_only'))
    end

    local owner = Bridge.playerKey(target)
    local n = owner and clearBase(owner) or 0
    local text = locale('clearbase_done', target, n)

    if source == 0 then
        print(text)
    else
        Bridge.notify(source, text, n > 0 and 'success' or 'inform')
    end
end)

-- ---- 登録 ---------------------------------------------------------------------------------------------------------

lib.callback.register('scrap_shelter:build:place', place)
lib.callback.register('scrap_shelter:build:remove', remove)
lib.callback.register('scrap_shelter:build:door', toggleDoor)
lib.callback.register('scrap_shelter:build:list', list)

AddEventHandler('playerDropped', function()
    lastAction[source] = nil
end)

-- 部品のアイテムを「使う」と、そのクライアントが建築モードに入る(アイテムは、置いたときに減る)
for kind, def in pairs(cfg.Pieces or {}) do
    itemKind[def.item] = kind
end

for kind, def in pairs(cfg.Materials or {}) do
    itemMaterial[def.item] = kind
end

Bridge.onItemUse(function(src, name)
    if not (cfg.Enabled and Bridge.playerKey(src)) then
        return
    end

    -- 寝袋のアイテム: 自由配置に入る(家が無くても置ける)
    if Config.Bag and name == Config.Bag.item then
        return TriggerClientEvent('scrap_shelter:client:free:start', src, 'bag')
    end

    -- 壁のアイテム: 格子の壁を許していないとき(既定)は、自由配置に入る。許しているとき(GridWalls = true)は、いままでどおり格子
    if itemMaterial[name] and (not cfg.GridWalls or not itemKind[name]) then       -- 床・天井(段ボール)は、いつも自由配置。壁だけ、GridWalls で前の方式にもどせる
        return TriggerClientEvent('scrap_shelter:client:free:start', src, itemMaterial[name])
    end

    local kind = itemKind[name]

    if kind then
        TriggerClientEvent('scrap_shelter:client:build:start', src, kind)
    end
end)

-- 起動(server/boot.lua が、データベースの用意のあとに呼ぶ): 家と部品を読み込む
function Build.start()
    local baseRows, pieceRows = Store.buildLoad()

    for _, b in ipairs(baseRows) do
        bases[b.id] = { id = b.id, owner = b.owner, z0 = tonumber(b.z0), pieces = {}, count = 0 }
        byOwner[b.owner] = b.id
    end

    for _, r in ipairs(pieceRows) do
        local base = bases[r.base_id]

        if base and cfg.Pieces[r.kind] then
            local dir, lvl = tonumber(r.dir) or 0, tonumber(r.lvl) or 0
            local slotList = Grid.slots(r.kind, r.gx, r.gy, dir, lvl)
            local p = { id = r.id, base = r.base_id, kind = r.kind, gx = r.gx, gy = r.gy, dir = dir, lvl = lvl, state = tonumber(r.state) or 0, slot = slotList[1], slots = slotList }

            if p.state ~= 0 then
                p.state = 0                                          -- 開けっ放しのまま再起動しても、閉まった状態から始める
                pcall(Store.pieceState, p.id, 0)
            end

            addToMemory(base, p)
        end
    end

    if Objects then
        Objects.start()
    end

    if Bag then
        Bag.start()
    end

    ready = true
end

-- server/objects.lua が使う(同じ家・同じ連打の制限・同じ「進行中」の印を共有する)
Build.api = {
    bases = bases,
    byOwner = byOwner,
    working = working,
    throttled = throttled,
    listOf = listOf,
    isReady = function() return ready end,
    dropBase = dropBase,
    -- 自由に置く床が、新しい家を始めたとき(server/objects.lua)
    newBase = function(id, owner, z0)
        local base = { id = id, owner = owner, z0 = z0, pieces = {}, count = 0 }
        bases[id] = base
        byOwner[owner] = id
        return base
    end,
}

-- 試験用
Build.state = { bases = bases, byOwner = byOwner, pieces = pieces, slots = slots }
