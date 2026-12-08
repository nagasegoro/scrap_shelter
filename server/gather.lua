-- scrap_shelter / server / gather.lua
-- 集める: 街の物を調べて、素材を手に入れる。サーバーが正(クライアントの言うことは、信用しない)。
--
-- 流れ(クライアント = client/gather.lua):
--   1. start   クライアントが「この物を調べたい」と言う(種類・モデル・座標)。サーバーが検証して、よければ「待ち」に入れる
--   2. (クライアントが進行バーを出す。Config.Gather.Duration)
--   3. finish  クライアントが「終わった」と言う。サーバーが、時間・距離・まだ取れるか、を確かめ、素材を渡して、その物を「調べ終わり」にする
--   cancel     途中でやめたら、待ちを捨てる
--
-- 守り(サーバーは、世界の物が本当にあるかは確かめられない。地図の物には、サーバーに実体が無いため)。だから、次で、取りすぎを防ぐ:
--   - 種類の models に入っているモデルだけ / 自分のキャラクターの近く(Config.Gather.Range)の座標だけ
--   - 同じ物(モデル + 0.5 m に丸めた座標)は、Config.Gather.Cooldown 秒は、だれも取れない(再起動しても残る = データベース)
--   - 1 人(キャラクター)が Window 秒に始められるのは Count 回まで
--   - 進行バーの時間が経つ前の「終わった」は受け付けない / 持ち物がいっぱいなら、何も渡さず、調べ終わりにもしない

Gather = {}

local cfg = Config.Gather or {}
local cooldown = {}         -- [鍵] = また調べられる時刻(Unix 秒)。メモリが正。データベースは再起動に備えた控え
local pending = {}          -- [src] = { source, key, x, y, z, started(ミリ秒) }
local history = {}          -- [キャラクター] = { 始めた時刻(秒) ... }
local sourceModels = {}     -- [種類] = { [モデルの番号] = true }
local ready = false

local function now()
    return os.time()
end

local function dbg(...)
    if Config.Debug then
        print('[scrap_shelter] ' .. table.concat({ ... }, ' '))
    end
end

-- 設定の誤りは、起動のときに知らせる(誤った分は、使わない)
local function validateConfig()
    for id, source in pairs(cfg.Sources or {}) do
        local set = {}

        for _, name in ipairs(source.models or {}) do
            set[ScrapModelHash(joaat(name))] = true
        end

        sourceModels[id] = set

        local good = {}

        for i, e in ipairs(source.loot or {}) do
            local min, max = e.min or 1, e.max or e.min or 1

            if type(e.item) ~= 'string' or math.type(min) ~= 'integer' or math.type(max) ~= 'integer' or min < 1 or max < min
                or type(e.chance or 100) ~= 'number' or (e.chance or 100) < 1 or (e.chance or 100) > 100 then
                print(('^1%s^0'):format(locale('gather_config_bad', id, ('loot[%d]'):format(i))))
            else
                good[#good + 1] = { item = e.item, chance = e.chance or 100, min = min, max = max }
            end
        end

        source.loot = good
    end
end

local function finite(v)
    return type(v) == 'number' and v == v and v > -1e5 and v < 1e5
end

-- プレイヤーの体と、座標の距離(m)。体が無ければ nil
local function distanceTo(src, x, y, z)
    local ped = GetPlayerPed(src)

    if not ped or ped == 0 then
        return nil
    end

    local p = GetEntityCoords(ped)
    local dx, dy, dz = p.x - x, p.y - y, p.z - z
    return math.sqrt(dx * dx + dy * dy + dz * dz)
end

-- 1 人の「始めた回数」の確認。まだ余裕があれば、今回の分を数えて true
local function takeSlot(owner)
    local limit = cfg.Limit or { Count = 15, Window = 600 }
    local t = now()
    local list = history[owner] or {}
    local keep = {}

    for _, ts in ipairs(list) do
        if t - ts < limit.Window then
            keep[#keep + 1] = ts
        end
    end

    history[owner] = keep

    if #keep >= limit.Count then
        return false
    end

    keep[#keep + 1] = t
    return true
end

local function roll(loot)
    local out = {}

    for _, e in ipairs(loot) do
        if math.random(100) <= e.chance then
            out[#out + 1] = { item = e.item, count = math.random(e.min, e.max) }
        end
    end

    return out
end

-- ---- 1. 始める ---------------------------------------------------------------------------------------------------

local function start(src, sourceId, model, x, y, z)
    if not cfg.Enabled then
        return { ok = false, reason = 'disabled' }
    end

    if not ready then
        return { ok = false, reason = 'unavailable' }
    end

    local owner = Bridge.playerKey(src)

    if not owner then
        return { ok = false, reason = 'nochar' }
    end

    local source = type(sourceId) == 'string' and cfg.Sources and cfg.Sources[sourceId]
    local hash = ScrapModelHash(model)

    if not source or not hash or not finite(x) or not finite(y) or not finite(z) or not sourceModels[sourceId][hash] then
        return { ok = false, reason = 'invalid' }
    end

    local dist = distanceTo(src, x, y, z)

    if not dist or dist > cfg.Range then
        return { ok = false, reason = 'far' }
    end

    local p = pending[src]

    if p and (GetGameTimer() - p.started) < (cfg.Duration + 15000) then
        return { ok = false, reason = 'busy' }
    end

    local key = ScrapGatherKey(hash, x, y, z)
    local left = (cooldown[key] or 0) - now()

    if left > 0 then
        return { ok = false, reason = 'cooldown', remaining = left }
    end

    if not takeSlot(owner) then
        return { ok = false, reason = 'limit' }
    end

    pending[src] = { source = sourceId, key = key, x = x, y = y, z = z, started = GetGameTimer() }
    dbg('start', tostring(src), key)
    return { ok = true, duration = cfg.Duration }
end

-- ---- 3. 終わる ---------------------------------------------------------------------------------------------------

local function finish(src)
    local p = pending[src]
    pending[src] = nil

    if not p then
        return { ok = false, reason = 'invalid' }
    end

    -- 進行バーの時間が、ほぼ経っていること(少しの誤差は許す)。長く放っておいたものは捨てる
    local elapsed = GetGameTimer() - p.started

    if elapsed < cfg.Duration * 0.8 or elapsed > cfg.Duration + 60000 then
        return { ok = false, reason = 'early' }
    end

    local dist = distanceTo(src, p.x, p.y, p.z)

    if not dist or dist > cfg.Range + 1.0 then
        return { ok = false, reason = 'far' }
    end

    -- 待っている間に、ほかの人が先に取ったかもしれない
    local left = (cooldown[p.key] or 0) - now()

    if left > 0 then
        return { ok = false, reason = 'cooldown', remaining = left }
    end

    local drops = roll(cfg.Sources[p.source].loot)

    -- 渡せるか、まとめて先に確かめる(同じアイテムが 2 行あっても、合計で)
    local total = {}

    for _, d in ipairs(drops) do
        total[d.item] = (total[d.item] or 0) + d.count
    end

    for item, count in pairs(total) do
        if not Bridge.canCarry(src, item, count) then
            return { ok = false, reason = 'full' }
        end
    end

    local given = {}

    for _, d in ipairs(drops) do
        if Bridge.giveItem(src, d.item, d.count) then
            given[#given + 1] = { label = Bridge.itemLabel(d.item), count = d.count }
        end
    end

    -- 何も出なかったときも、その物は「調べ終わり」にする(何度も引き直せないように)
    local untilAt = now() + cfg.Cooldown
    cooldown[p.key] = untilAt
    Store.gatherSet(p.key, untilAt)
    dbg('finish', tostring(src), p.key, #given)
    return { ok = true, items = given }
end

-- ---- 登録 ---------------------------------------------------------------------------------------------------------

lib.callback.register('scrap_shelter:gather:start', start)
lib.callback.register('scrap_shelter:gather:finish', finish)

lib.callback.register('scrap_shelter:gather:cancel', function(src)
    pending[src] = nil
    return true
end)

AddEventHandler('playerDropped', function()
    pending[source] = nil
end)

-- 起動(server/boot.lua が、データベースの用意のあとに呼ぶ): 設定の確認 → 調べ終わった物の読み込み。数十分ごとに、期限の切れた分を捨てる
function Gather.start()
    validateConfig()
    cooldown = Store.gatherLoad(now())
    ready = true

    CreateThread(function()
        while true do
            Wait(30 * 60 * 1000)

            local t = now()

            for key, untilAt in pairs(cooldown) do
                if untilAt <= t then
                    cooldown[key] = nil
                end
            end

            Store.gatherPurge(t)
        end
    end)
end

-- 試験・他のファイルから使う
Gather.pending = pending
