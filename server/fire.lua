-- scrap_shelter / server / fire.lua
-- 火: 段ボール(強度 1)と木(強度 2)は燃え、金属(強度 3)は燃えない(Config.Fire.BurnTime に無い強度は、燃えない)。
--   火が付く: サーバーが受け取る爆発のイベント(explosionEvent。火炎瓶・ガソリンスタンド・車の爆発など = Config.Fire.IgniteTypes)が、燃える物の近く(IgniteRadius)で起きたとき。
--             クライアントの申告は、使わない(偽装できないように)。水・消火器の爆発(ExtinguishTypes)は、近くの火を消す。
--   燃える間: 毎秒、満タンからの BurnTime 秒で燃え尽きる割合の hp を減らす(server/damage.lua)。0 で、壊れる(アイテムは戻らない)。
--   広がる: 燃え始めて SpreadDelay 秒たつと、近く(SpreadRadius)の、燃える物に、1 度だけ火が移る(移った物は、その物の遅れで、また広がる)。
--   見た目: 燃えている物の位置に、ゲームの火を出す(client/fire.lua。サーバーが、全員に知らせる)。
-- 燃えている状態は、メモリだけ(再起動で、消える)。管理者の試験用に、/scrap_ignite がある。

Fire = {}

local fcfg = Config.Fire or {}
local ADMIN = Config.AdminPrincipal or 'group.admin'

local burning = {}              -- ['o:12'] = { kind, id, age, spread }

local function contains(list, v)
    for _, x in ipairs(list or {}) do
        if x == v then
            return true
        end
    end

    return false
end

local function dist(a, x, y, z)
    local dx, dy, dz = a.x - x, a.y - y, a.z - z
    return math.sqrt(dx * dx + dy * dy + dz * dz)
end

-- 燃える物か(強度に、燃え尽きるまでの時間がある)
function Fire.flammable(def)
    return fcfg.Enabled ~= false and def.tier ~= nil and (fcfg.BurnTime or {})[def.tier] ~= nil
end

function Fire.isBurning(kind, id)
    return burning[Damage.key(kind, id)] ~= nil
end

local function start(kind, id, it)
    local key = Damage.key(kind, id)
    burning[key] = { kind = kind, id = id, age = 0.0, spread = false }
    TriggerClientEvent('scrap_shelter:client:fire:start', -1, key, it.x, it.y, it.z)
end

local function stop(key)
    if burning[key] then
        burning[key] = nil
        TriggerClientEvent('scrap_shelter:client:fire:stop', -1, key)
    end
end

-- 火を付ける(燃える物で、まだ燃えていなければ)。付けたら true
function Fire.ignite(kind, id)
    local it = Damage.item(kind, id)

    if not it or not Fire.flammable(it.def) or Fire.isBurning(kind, id) then
        return false
    end

    start(kind, id, it)
    return true
end

-- 点 (x, y, z) の radius m 以内の、燃える物に、火を付ける。付けた数
function Fire.igniteNear(x, y, z, radius)
    local n = 0

    Damage.each(function(kind, id, it)
        if dist(it, x, y, z) <= radius and Fire.ignite(kind, id) then
            n = n + 1
        end
    end)

    return n
end

-- 点の radius m 以内の火を消す。消した数
function Fire.extinguishNear(x, y, z, radius)
    local n = 0

    for key, b in pairs(burning) do
        local it = Damage.item(b.kind, b.id)

        if not it or dist(it, x, y, z) <= radius then
            stop(key)
            n = n + 1
        end
    end

    return n
end

-- いま燃えている物の一覧(接続したクライアントに、見た目を出させる)
function Fire.list()
    local out = {}

    for key, b in pairs(burning) do
        local it = Damage.item(b.kind, b.id)

        if it then
            out[#out + 1] = { key = key, x = it.x, y = it.y, z = it.z }
        end
    end

    table.sort(out, function(p, q) return p.key < q.key end)
    return out
end

-- dt 秒ぶん、進める
function Fire.tick(dt)
    local keys = {}

    for key in pairs(burning) do
        keys[#keys + 1] = key
    end

    table.sort(keys)

    for _, key in ipairs(keys) do
        local b = burning[key]
        local it = b and Damage.item(b.kind, b.id)

        if not it then
            stop(key)
        else
            b.age = b.age + dt
            local tier = it.def.tier
            local left = Damage.hit(b.kind, b.id, Damage.maxHp(it.def) * dt / fcfg.BurnTime[tier], 'fire')

            if left == nil or left <= 0 then
                stop(key)
            elseif not b.spread and b.age >= ((fcfg.SpreadDelay or {})[tier] or 10) then
                b.spread = true
                Fire.igniteNear(it.x, it.y, it.z, fcfg.SpreadRadius or 2.5)
            end
        end
    end
end

-- 爆発のイベント(サーバーが、全員の爆発を受け取る)。火を付ける・消す
AddEventHandler('explosionEvent', function(_, ev)
    if fcfg.Enabled == false or type(ev) ~= 'table' or type(ev.explosionType) ~= 'number' then
        return
    end

    local x, y, z = ev.posX, ev.posY, ev.posZ

    if type(x) ~= 'number' or type(y) ~= 'number' or type(z) ~= 'number' then
        return
    end

    if contains(fcfg.IgniteTypes, ev.explosionType) then
        Fire.igniteNear(x, y, z, fcfg.IgniteRadius or 3.5)
    elseif contains(fcfg.ExtinguishTypes, ev.explosionType) then
        Fire.extinguishNear(x, y, z, fcfg.IgniteRadius or 3.5)
    end
end)

-- 管理者の試験用: いちばん近い燃える物に、火を付ける。off = 近くの火を全部消す
lib.addCommand('scrap_ignite', {
    help = locale('cmd_ignite_help'),
    params = { { name = 'mode', type = 'string', optional = true, help = 'off' } },
    restricted = ADMIN,
}, function(source, args)
    if source == 0 then
        return print(locale('cmd_ingame_only'))
    end

    local ped = GetPlayerPed(source)
    local p = ped and ped ~= 0 and GetEntityCoords(ped)

    if not p then
        return
    end

    local text

    if args and args.mode == 'off' then
        text = locale('ignite_off', Fire.extinguishNear(p.x, p.y, p.z, 12.0))
    else
        local best, bestD = nil, 4.0

        Damage.each(function(kind, id, it)
            local d = dist(it, p.x, p.y, p.z)

            if d <= bestD and Fire.flammable(it.def) and not Fire.isBurning(kind, id) then
                best, bestD = { kind, id }, d
            end
        end)

        text = best and Fire.ignite(best[1], best[2]) and locale('ignite_done') or locale('ignite_none')
    end

    Bridge.notify(source, text, 'inform')
end)

-- 時間を進める(1 秒ごと。実際にたった時間で進める)
CreateThread(function()
    local last = GetGameTimer()

    while true do
        Wait(1000)

        local now = GetGameTimer()
        Fire.tick(math.min((now - last) / 1000.0, 5.0))
        last = now
    end
end)

Fire.state = { burning = burning }
