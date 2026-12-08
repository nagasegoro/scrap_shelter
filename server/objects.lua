-- scrap_shelter / server / objects.lua
-- 自由に置く物(壁材。あとで内装も): 骨組みのまわりに、自由な位置・向きで置く。サーバーが正(クライアントの言うことは、信用しない)。
--
-- 骨組み(server/build.lua。2 m の格子)と違って、位置は格子に合わせない。その代わり、置いてよい範囲を、きびしく決める:
--   自分の家がある / 自分の骨組みの足場の外側 Envelope m 以内(高さも)/ ほかの人の骨組みの範囲の外 / 建てられない円の外 / 自分の近く(PlaceRange)/
--   グループごとの上限(Limits)/ 壁のアイテムを持っている / 連打しない・同時に 2 つ進めない(server/build.lua と同じ仕組み)
-- 位置はミリメートルの整数、向きは 0.1 度の整数で受け取り、保存する(傾き = 立てる向きは、種類ごとに決まっていて、クライアントからは受け取らない)。
-- 外すのは、持ち主だけ。骨組みを外すと、範囲の外になる物が出るときは、骨組みのほうを断る(server/build.lua が、Objects.supportedWithout で確かめる)。

Objects = {}

local cfg = Config.Build or {}
local cell = cfg.Cell or 2.0

local objects = {}              -- [id] = { id, base, kind, x, y, z, rz }(x / y / z = ミリメートル、rz = 0.1 度)
local LIMIT = 10000000          -- 位置の絶対値の上限(ミリメートル。10 km)

local function dbg(...)
    if Config.Debug then
        print('[scrap_shelter] ' .. table.concat({ ... }, ' '))
    end
end

local function fail(reason)
    return { ok = false, reason = reason }
end

local function intIn(v)
    return math.type(v) == 'integer' and v >= -LIMIT and v <= LIMIT
end

-- クライアントに送る形(メートル・度)
local function dto(o)
    local base = Build.api.bases[o.base]
    return { id = o.id, base = o.base, kind = o.kind, x = o.x / 1000, y = o.y / 1000, z = o.z / 1000, rz = o.rz / 10, v = o.v, z0 = base and base.z0 or 0.0 }
end

local function api()
    return Build.api
end

-- 収納箱(材質の stash = true): ox_inventory の収納。名前は、物の番号から決まる。起動のたび・ox_inventory を起動し直したときに、登録し直す
local function stashIdOf(o)
    return 'scrap_shelter_stash_' .. o.id
end

local function registerStash(o)
    local def = cfg.Materials[o.kind]

    if def and def.stash then
        local s = cfg.Stash or {}
        Bridge.registerStash(stashIdOf(o), locale('piece_stash'), s.Slots or 30, s.Weight or 100000)
    end
end

local function addToMemory(base, o)
    objects[o.id] = o
    base.objects = base.objects or {}
    base.ocount = base.ocount or {}
    base.objects[o.id] = o

    local group = cfg.Materials[o.kind].group or 'wall'
    base.ocount[group] = (base.ocount[group] or 0) + 1
end

local function removeFromMemory(o)
    local base = api().bases[o.base]
    objects[o.id] = nil

    if base and base.objects then
        base.objects[o.id] = nil
        local group = cfg.Materials[o.kind] and cfg.Materials[o.kind].group or 'wall'
        base.ocount[group] = math.max(0, (base.ocount[group] or 1) - 1)
    end
end

-- この家に、自由に置いた物が、1 つでもあるか
function Objects.any(base)
    return next(base.objects or {}) ~= nil
end

-- この家の「足場」になる、自由に置いた床(段ボールの床)の一覧({ x, y, z, r }。メートル)。except = 数えない物(外す前の確認用)
local function anchorsOf(base, except)
    local out = {}

    for _, o in pairs(base.objects or {}) do
        local def = cfg.Materials[o.kind]

        if o ~= except and def and def.floor then
            out[#out + 1] = { x = o.x / 1000, y = o.y / 1000, z = o.z / 1000, r = cfg.AnchorRadius or 2.2 }
        end
    end

    return out
end

-- この家(base)の足場の外側に、点 (x, y, z)(メートル)があるか。except = 数えない骨組みの部品 / 物
function Objects.near(base, x, y, z, exceptPiece, exceptObject)
    return Grid.Free.near(api().listOf(base, exceptPiece), x, y, z, base.z0, cell, cfg.Envelope or 1.5, anchorsOf(base, exceptObject))
end

-- 家の大きさ(マス): 格子の床 + 自由に置いた床の半分
local function cellsOf(base, grid)
    local free = 0

    for _, o in pairs(base.objects or {}) do
        local def = cfg.Materials[o.kind]

        if def and def.floor then
            free = free + 1
        end
    end

    return Grid.Free.cells(Grid.Sets.build(grid).floorCount, free)
end

-- 「見えないマス」: 自由に置いた床(段ボールの床)の中心がある、格子のマス({ gx, gy } の一覧)。同じマスに何枚あっても 1 つ。
-- そのマスは、床があるものとして、格子の部品(柱・天井・つなげる床)の規則に使う。except = 数えない物(外す前の確認用)
function Objects.virtualFloors(base, except)
    local out, seen = {}, {}

    for _, o in pairs(base.objects or {}) do
        local def = cfg.Materials[o.kind]

        if o ~= except and def and def.floor then
            local gx, gy = Grid.cellAt(o.x / 1000, o.y / 1000, cell)
            local key = gx .. ':' .. gy

            if not seen[key] then
                seen[key] = true
                out[#out + 1] = { gx = gx, gy = gy }
            end
        end
    end

    table.sort(out, function(p, q) return p.gx < q.gx or (p.gx == q.gx and p.gy < q.gy) end)
    return out
end

-- 何も無くなった家(骨組みも、自由に置いた物も)は、消す
function Objects.prune(base)
    if base and base.count <= 0 and not Objects.any(base) then
        pcall(Store.baseDelete, base.id)
        api().dropBase(base)
    end
end

-- ---- 置く ---------------------------------------------------------------------------------------------------------

local function place(src, kind, x, y, z, rz, v, z0)
    local a = api()

    if not cfg.Enabled then
        return fail('disabled')
    end

    if not a.isReady() then
        return fail('unavailable')
    end

    local owner = Bridge.playerKey(src)

    if not owner then
        return fail('nochar')
    end

    local def = type(kind) == 'string' and cfg.Materials and cfg.Materials[kind]

    if v == nil then
        v = 1
    end

    if not def or not intIn(x) or not intIn(y) or not intIn(z) or math.type(rz) ~= 'integer' or rz < 0 or rz > 3599 then
        return fail('invalid')
    end

    if math.type(v) ~= 'integer' or v < 1 or v > #(def.variants or {}) then       -- 見た目の番号は、その材質の variants の中
        return fail('invalid')
    end

    if a.throttled(src) or a.working[owner] then
        return fail('busy')
    end

    local base = a.bases[a.byOwner[owner]]
    local startsBase = false

    if not base then
        -- 家が無い: 自由に置く床(段ボールの床)だけが、家を始められる
        if not def.startsBase then
            return fail('firstfloor')
        end

        if type(z0) ~= 'number' or z0 ~= z0 or z0 < -1e5 or z0 > 1e5 then
            return fail('invalid')
        end

        startsBase = true
    end

    local wx, wy, wz = x / 1000, y / 1000, z / 1000
    local ped = GetPlayerPed(src)

    if not ped or ped == 0 then
        return fail('far')
    end

    local p = GetEntityCoords(ped)
    local dx, dy, dz = p.x - wx, p.y - wy, p.z - wz

    if math.sqrt(dx * dx + dy * dy + dz * dz) > cfg.PlaceRange then
        return fail('far')
    end

    if Grid.inForbidden(wx, wy, cfg.Forbidden) then
        return fail('forbidden')
    end

    if startsBase and math.abs(z0 - (p.z - 1.0)) > cfg.ZTolerance then
        return fail('zfar')                                  -- 最初の床の地面の高さが、自分の足元から離れすぎている
    end

    if not startsBase and not Objects.near(base, wx, wy, wz) then
        return fail('outside')
    end

    for _, other in pairs(a.bases) do
        if other ~= base and Objects.near(other, wx, wy, wz) then
            return fail('foreign')
        end
    end

    -- 柱の規則: 段ボールは、1 マスの拠点なら柱が要らない。それ以外は、近く(PillarReach)に、同じ階の柱が要る
    if base then
        local own = a.listOf(base)

        if Grid.Free.needsPillar(def, cellsOf(base, own), cfg) and not Grid.Free.pillarNear(own, wx, wy, wz, base.z0, cell, cfg.PillarReach or 2.2) then
            return fail('wallpillar')
        end

        local group = def.group or 'wall'

        if ((base.ocount or {})[group] or 0) >= ((cfg.Limits or {})[group] or 0) then
            return fail('limit')
        end
    end

    if Bridge.itemCount(src, def.item) < 1 then
        return fail('noitem')
    end

    if def.stash and not Bridge.stashSupported() then
        return fail('unavailable')                           -- このサーバーのインベントリには、収納が無い
    end

    a.working[owner] = true

    local id, newBaseId
    local done, err = pcall(function()
        if startsBase then
            newBaseId = Store.baseInsert(owner, z0)

            if not newBaseId then
                error('base insert failed')
            end
        end

        id = Store.objectInsert(base and base.id or newBaseId, kind, x, y, z, rz, v)

        if not id then
            error('object insert failed')
        end
    end)

    if done and not Bridge.removeItem(src, def.item, 1) then
        done, err = false, 'no item'
    end

    if not done then
        if id then
            pcall(Store.objectDelete, id)
        end

        if newBaseId then
            pcall(Store.baseDelete, newBaseId)
        end

        a.working[owner] = nil
        dbg('object place failed', tostring(err))
        return fail(err == 'no item' and 'noitem' or 'unavailable')
    end

    if startsBase then
        base = a.newBase(newBaseId, owner, z0)
    end

    local o = { id = id, base = base.id, kind = kind, x = x, y = y, z = z, rz = rz, v = v }
    addToMemory(base, o)
    registerStash(o)
    a.working[owner] = nil

    TriggerClientEvent('scrap_shelter:client:objects:add', -1, dto(o))
    dbg('object place', tostring(src), kind, id)
    return { ok = true, object = dto(o), left = Bridge.itemCount(src, def.item) }
end

-- ---- 外す ---------------------------------------------------------------------------------------------------------

local function remove(src, id)
    local a = api()

    if not a.isReady() then
        return fail('unavailable')
    end

    local owner = Bridge.playerKey(src)

    if not owner then
        return fail('nochar')
    end

    local o = math.type(id) == 'integer' and objects[id]

    if not o then
        return fail('invalid')
    end

    local base = a.bases[o.base]

    if not base or base.owner ~= owner then
        return fail('notmine')
    end

    local ped = GetPlayerPed(src)
    local p = ped and ped ~= 0 and GetEntityCoords(ped)

    if not p then
        return fail('far')
    end

    local dx, dy, dz = p.x - o.x / 1000, p.y - o.y / 1000, p.z - o.z / 1000

    if math.sqrt(dx * dx + dy * dy + dz * dz) > cfg.PlaceRange then
        return fail('far')
    end

    if a.throttled(src) or a.working[owner] then
        return fail('busy')
    end

    -- 足場の床(段ボールの床)を外すと、範囲の外になる物が出るときは、断る
    local def = cfg.Materials[o.kind]

    if def and def.floor then
        for _, other in pairs(base.objects or {}) do
            if other ~= o and not Objects.near(base, other.x / 1000, other.y / 1000, other.z / 1000, nil, o) then
                return fail('supports')
            end
        end

        -- この床の「見えないマス」に頼っている格子の部品(柱・天井など)が、孤立するときも、断る
        local grid = a.listOf(base)

        if Grid.Rules.orphans(grid, Grid.Sets.build(grid, Objects.virtualFloors(base, o)), cfg, Grid.Sets.build(grid, Objects.virtualFloors(base))) then
            return fail('supports')
        end
    end

    -- 収納箱: 中に物が入っていたら、解体できない(先に出す)
    if def and def.stash then
        registerStash(o)

        if not Bridge.stashEmpty(stashIdOf(o)) then
            return fail('notempty')
        end
    end

    a.working[owner] = true

    if not pcall(Store.objectDelete, o.id) then
        a.working[owner] = nil
        return fail('unavailable')
    end

    removeFromMemory(o)             -- 解体した物は、持ち物に戻らない(壊れる)
    Objects.prune(base)
    a.working[owner] = nil
    TriggerClientEvent('scrap_shelter:client:objects:remove', -1, o.id)
    dbg('object remove', tostring(src), o.id)
    return { ok = true }
end

-- 火・襲撃などで壊れたとき(持ち主の操作ではない): アイテムは戻らない(server/damage.lua から)
function Objects.destroy(id)
    local o = objects[id]

    if not o then
        return false
    end

    local base = api().bases[o.base]
    local def = cfg.Materials[o.kind]

    if def and def.stash then
        Bridge.clearStash(stashIdOf(o))                      -- 壊れた収納箱の中身は、無くなる
    end

    pcall(Store.objectDelete, o.id)
    removeFromMemory(o)
    TriggerClientEvent('scrap_shelter:client:objects:remove', -1, o.id)
    Objects.prune(base)
    return true
end

-- ---- 骨組みとの関係 -----------------------------------------------------------------------------------------------------

-- 骨組みの部品 piece を外したあとも、この家の自由に置いた物が、全部、範囲の中にあるか(server/build.lua が、外す前に確かめる)
function Objects.supportedWithout(base, piece)
    for _, o in pairs(base.objects or {}) do
        if not Objects.near(base, o.x / 1000, o.y / 1000, o.z / 1000, piece) then
            return false
        end
    end

    return true
end

-- 家を片付けるとき(データベースの行は、Store.baseDelete が消している): メモリから外して、全員に知らせる。消した数を返す
function Objects.dropBase(base)
    local ids = {}

    for id in pairs(base.objects or {}) do
        ids[#ids + 1] = id
    end

    table.sort(ids)

    for _, id in ipairs(ids) do
        local o = objects[id]
        local def = o and cfg.Materials[o.kind]

        if def and def.stash then
            Bridge.clearStash(stashIdOf(o))
        end

        removeFromMemory(objects[id])
        TriggerClientEvent('scrap_shelter:client:objects:remove', -1, id)
    end

    return #ids
end

-- 一覧(クライアントが、起動・接続のときに、受け取る)
function Objects.list()
    local out = {}

    for _, o in pairs(objects) do
        out[#out + 1] = dto(o)
    end

    table.sort(out, function(a, b) return a.id < b.id end)
    return out
end

-- 起動(server/build.lua の Build.start が、家と部品を読み込んだあとに呼ぶ)
function Objects.start()
    local a = api()

    for _, r in ipairs(Store.objectsLoad()) do
        local base = a.bases[r.base_id]

        if base and cfg.Materials and cfg.Materials[r.kind] then
            local o = { id = r.id, base = r.base_id, kind = r.kind, x = tonumber(r.x), y = tonumber(r.y), z = tonumber(r.z), rz = tonumber(r.rz) or 0, v = math.max(1, math.min(tonumber(r.v) or 1, #(cfg.Materials[r.kind].variants or {}))) }
            addToMemory(base, o)
            registerStash(o)
        end
    end
end

-- 収納箱を開く: 持ち主だけ(鍵と仲間は、のちの段階)・近く(Stash.Range)
local function openStash(src, id)
    local a = api()

    if not a.isReady() then
        return fail('unavailable')
    end

    local owner = Bridge.playerKey(src)

    if not owner then
        return fail('nochar')
    end

    local o = math.type(id) == 'integer' and objects[id]
    local def = o and cfg.Materials[o.kind]

    if not (o and def and def.stash) then
        return fail('invalid')
    end

    local base = a.bases[o.base]

    if not base or base.owner ~= owner then
        return fail('notmine')
    end

    local ped = GetPlayerPed(src)
    local p = ped and ped ~= 0 and GetEntityCoords(ped)

    if not p then
        return fail('far')
    end

    local dx, dy, dz = p.x - o.x / 1000, p.y - o.y / 1000, p.z - o.z / 1000

    if math.sqrt(dx * dx + dy * dy + dz * dz) > ((cfg.Stash or {}).Range or 3.5) then
        return fail('far')
    end

    if a.throttled(src) then
        return fail('busy')
    end

    registerStash(o)

    if not Bridge.openStash(src, stashIdOf(o)) then
        return fail('unavailable')
    end

    return { ok = true }
end

-- ox_inventory を起動し直すと、登録した収納が消える: 登録し直す
AddEventHandler('onServerResourceStart', function(resource)
    if resource == 'ox_inventory' then
        for _, o in pairs(objects) do
            registerStash(o)
        end
    end
end)

lib.callback.register('scrap_shelter:objects:place', place)
lib.callback.register('scrap_shelter:objects:openStash', openStash)
lib.callback.register('scrap_shelter:objects:remove', remove)

-- 試験用
Objects.state = { objects = objects }
