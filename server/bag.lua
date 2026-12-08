-- scrap_shelter / server / bag.lua
-- 寝袋: 置くと、死んだあとに、そこから復活できる(Rust の寝袋のように)。サーバーが正(クライアントの言うことは、信用しない)。
--
-- 1 人(キャラクター)に 1 つ。新しく置くと、前の寝袋は消える。持ち主だけが、拾える(アイテムに戻る)。
-- 家(骨組み)が無くても置ける。ただし、ほかの人の家の範囲(Config.Build.Envelope)の中・建てられない円の中には置けない。
-- 寝る: 自分の寝袋のそばで「寝る」を選ぶと、クライアント(client/sleep.lua)が、ここに聞く。寝ている間、体力が少しずつ回復する。
-- 復活: クライアント(client/bag.lua)が、死んだあとに「復活する」を押すと、ここに聞く。サーバーは、死んでいるか(体力)・連打でないかを確かめて、寝袋(無ければ Config.Bag.Fallback)の場所を返す。

Bag = {}

local cfg = Config.Build or {}
local bagCfg = Config.Bag or {}
local cell = cfg.Cell or 2.0

local bags = {}                 -- [id] = { id, owner, x, y, z, rz, v }(x / y / z = ミリメートル、rz = 0.1 度)
local byOwner = {}              -- [持ち主] = id
local lastRespawn = {}          -- [持ち主] = 最後に復活した時刻(ミリ秒)
local LIMIT = 10000000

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

-- クライアントに送る形(メートル・度)。mine = それを見る人の寝袋か
local function dto(b, mine)
    return { id = b.id, kind = 'bag', x = b.x / 1000, y = b.y / 1000, z = b.z / 1000, rz = b.rz / 10, v = b.v, mine = mine == true }
end

local function api()
    return Build.api
end

local function drop(b)
    bags[b.id] = nil

    if byOwner[b.owner] == b.id then
        byOwner[b.owner] = nil
    end

    TriggerClientEvent('scrap_shelter:client:bag:remove', -1, b.id)
end

-- ---- 置く ---------------------------------------------------------------------------------------------------------

local function place(src, x, y, z, rz, v)
    local a = api()

    if not (bagCfg.item and a.isReady()) then
        return fail('unavailable')
    end

    local owner = Bridge.playerKey(src)

    if not owner then
        return fail('nochar')
    end

    if v == nil then
        v = 1
    end

    if not intIn(x) or not intIn(y) or not intIn(z) or math.type(rz) ~= 'integer' or rz < 0 or rz > 3599 or math.type(v) ~= 'integer' or v < 1 or v > #(bagCfg.variants or {}) then
        return fail('invalid')
    end

    if a.throttled(src) or a.working[owner] then
        return fail('busy')
    end

    local wx, wy, wz = x / 1000, y / 1000, z / 1000
    local ped = GetPlayerPed(src)
    local p = ped and ped ~= 0 and GetEntityCoords(ped)

    if not p then
        return fail('far')
    end

    local dx, dy, dz = p.x - wx, p.y - wy, p.z - wz

    if math.sqrt(dx * dx + dy * dy + dz * dz) > cfg.PlaceRange then
        return fail('far')
    end

    if Grid.inForbidden(wx, wy, cfg.Forbidden) then
        return fail('forbidden')
    end

    local env = cfg.Envelope or 1.5

    for _, other in pairs(a.bases) do
        if Objects.near(other, wx, wy, wz) then
            -- 自分の家の範囲は、かまわない(自分の家の中に置いてよい)。ほかの人の家の範囲だけ断る
            if other.owner ~= owner then
                return fail('foreign')
            end
        end
    end

    if Bridge.itemCount(src, bagCfg.item) < 1 then
        return fail('noitem')
    end

    -- 先にアイテムを引く(引けなければ、何も変えない)。そのあと、データベースの行を入れ替える(失敗したら、アイテムを返す)
    if not Bridge.removeItem(src, bagCfg.item, 1) then
        return fail('noitem')
    end

    a.working[owner] = true

    local id
    local done, err = pcall(function()
        id = Store.bagInsert(owner, x, y, z, rz, v)

        if not id then
            error('bag insert failed')
        end
    end)

    if not done then
        Bridge.giveItem(src, bagCfg.item, 1)
        a.working[owner] = nil
        dbg('bag place failed', tostring(err))
        return fail('unavailable')
    end

    -- 前の寝袋は、消す(行は、新しい行を足したあとで消す。失敗しても、新しい寝袋は残る)
    local old = byOwner[owner] and bags[byOwner[owner]]

    if old then
        drop(old)                           -- 古い行は、Store.bagInsert が、新しい行を足す前に消している
    end

    local b = { id = id, owner = owner, x = x, y = y, z = z, rz = rz, v = v }
    bags[id] = b
    byOwner[owner] = id
    a.working[owner] = nil

    TriggerClientEvent('scrap_shelter:client:bag:add', -1, dto(b, false))
    TriggerClientEvent('scrap_shelter:client:bag:add', src, dto(b, true))
    dbg('bag place', tostring(src), id)
    return { ok = true, left = Bridge.itemCount(src, bagCfg.item) }
end

-- ---- 拾う ---------------------------------------------------------------------------------------------------------

local function pickup(src, id)
    local a = api()

    if not a.isReady() then
        return fail('unavailable')
    end

    local owner = Bridge.playerKey(src)

    if not owner then
        return fail('nochar')
    end

    local b = math.type(id) == 'integer' and bags[id]

    if not b then
        return fail('invalid')
    end

    if b.owner ~= owner then
        return fail('notmine')
    end

    local ped = GetPlayerPed(src)
    local p = ped and ped ~= 0 and GetEntityCoords(ped)

    if not p then
        return fail('far')
    end

    local dx, dy, dz = p.x - b.x / 1000, p.y - b.y / 1000, p.z - b.z / 1000

    if math.sqrt(dx * dx + dy * dy + dz * dz) > cfg.PlaceRange then
        return fail('far')
    end

    if a.throttled(src) or a.working[owner] then
        return fail('busy')
    end

    if not Bridge.canCarry(src, bagCfg.item, 1) then
        return fail('full')
    end

    a.working[owner] = true

    if not pcall(Store.bagDelete, b.id) then
        a.working[owner] = nil
        return fail('unavailable')
    end

    drop(b)
    Bridge.giveItem(src, bagCfg.item, 1)           -- 寝袋は、丸めて持ち帰れる(部品の解体と違って、アイテムに戻る)
    a.working[owner] = nil
    return { ok = true }
end

-- ---- 寝る ---------------------------------------------------------------------------------------------------------
-- 自分の寝袋で寝てよいか(持ち主か・近いか)だけを、サーバーが確かめて、寝る場所を返す。体力の回復は、クライアントの中で行う(体力は、もともとクライアントが持つもの)。

local function sleep(src, id)
    local sleepCfg = bagCfg.Sleep or {}
    local a = api()

    if sleepCfg.Enabled == false or not a.isReady() then
        return fail('unavailable')
    end

    local owner = Bridge.playerKey(src)

    if not owner then
        return fail('nochar')
    end

    local b = math.type(id) == 'integer' and bags[id]

    if not b then
        return fail('invalid')
    end

    if b.owner ~= owner then
        return fail('notmine')
    end

    local ped = GetPlayerPed(src)
    local p = ped and ped ~= 0 and GetEntityCoords(ped)

    if not p then
        return fail('far')
    end

    local dx, dy, dz = p.x - b.x / 1000, p.y - b.y / 1000, p.z - b.z / 1000

    if math.sqrt(dx * dx + dy * dy + dz * dz) > (sleepCfg.Range or cfg.PlaceRange) then
        return fail('far')
    end

    if a.throttled(src) then
        return fail('busy')
    end

    return { ok = true, x = b.x / 1000, y = b.y / 1000, z = b.z / 1000, h = b.rz / 10 }
end

-- ---- 復活 ---------------------------------------------------------------------------------------------------------
-- 死んでいるか: OneSync では、サーバーが、体力を読める(死んだ人は 100 以下)。連打は、Respawn.Cooldown 秒の間隔で断る

local function respawn(src)
    local owner = Bridge.playerKey(src)

    if not owner then
        return fail('nochar')
    end

    local respawnCfg = bagCfg.Respawn or {}
    local ped = GetPlayerPed(src)

    if not ped or ped == 0 then
        return fail('notdead')
    end

    if respawnCfg.RequireDead ~= false and GetEntityHealth(ped) > 100 then
        return fail('notdead')
    end

    local now = GetGameTimer()

    if lastRespawn[owner] and now - lastRespawn[owner] < (respawnCfg.Cooldown or 20) * 1000 then
        return fail('cooldown')
    end

    lastRespawn[owner] = now

    local b = byOwner[owner] and bags[byOwner[owner]]

    if b then
        -- 寝袋の原点は、寝袋の高さの中ごろ。人の原点は、腰の高さ(地面から約 1 m)なので、1 m 上から出して、地面に立たせる
        return { ok = true, bag = true, x = b.x / 1000, y = b.y / 1000, z = b.z / 1000 + 1.0, h = b.rz / 10 }
    end

    local f = respawnCfg.Fallback

    if not f then
        return fail('unavailable')
    end

    return { ok = true, bag = false, x = f.x, y = f.y, z = f.z, h = f.h or 0.0 }
end

-- ---- 一覧・片付け・起動 ----------------------------------------------------------------------------------------------------

-- 一覧(クライアントが、起動・接続のときに、受け取る。mine = 見る人の寝袋)
function Bag.list(src)
    local owner = src and Bridge.playerKey(src)
    local out = {}

    for _, b in pairs(bags) do
        out[#out + 1] = dto(b, owner ~= nil and b.owner == owner)
    end

    table.sort(out, function(p, q) return p.id < q.id end)
    return out
end

function Bag.start()
    for _, r in ipairs(Store.bagsLoad()) do
        if bagCfg.variants then
            local b = { id = r.id, owner = r.owner, x = tonumber(r.x), y = tonumber(r.y), z = tonumber(r.z), rz = tonumber(r.rz) or 0, v = math.max(1, math.min(tonumber(r.v) or 1, #bagCfg.variants)) }
            bags[b.id] = b
            byOwner[b.owner] = b.id
        end
    end
end

lib.callback.register('scrap_shelter:bag:place', place)
lib.callback.register('scrap_shelter:bag:pickup', pickup)
lib.callback.register('scrap_shelter:bag:respawn', respawn)
lib.callback.register('scrap_shelter:bag:sleep', sleep)

Bag.state = { bags = bags, byOwner = byOwner }
