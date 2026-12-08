-- scrap_shelter / client / gather.lua
-- 集める(クライアント側): 街の物を ox_target(ALT)で「調べる」→ 進行バー → 素材。
-- 取れるかどうかの判断は、すべてサーバー(server/gather.lua)。ここは、操作と表示だけ。

local cfg = Config.Gather or {}
local busy = false
local hiddenUntil = {}          -- [鍵] = この時刻(GetGameTimer のミリ秒)まで、選択肢を隠す(サーバーが「まだ調べ終わっている」と言った物)

-- サーバーの断り方 → 画面の文(言語ファイルのキー)
local MESSAGES = {
    disabled = 'gather_disabled',
    unavailable = 'gather_unavailable',
    nochar = 'gather_nochar',
    invalid = 'gather_invalid',
    far = 'gather_far',
    busy = 'gather_busy',
    cooldown = 'gather_cooldown',
    limit = 'gather_limit',
    full = 'gather_full',
    early = 'gather_failed',
}

local function notify(text, kind)
    lib.notify({ title = locale('title'), description = text, type = kind or 'inform' })
end

local function entityKey(entity)
    local c = GetEntityCoords(entity)
    return ScrapGatherKey(GetEntityModel(entity), c.x, c.y, c.z), c
end

local function refuse(reply, key)
    local reason = reply and reply.reason or 'invalid'

    if reason == 'cooldown' and reply.remaining then
        hiddenUntil[key] = GetGameTimer() + reply.remaining * 1000
        return notify(locale('gather_cooldown', math.max(1, math.ceil(reply.remaining / 60))), 'error')
    end

    notify(locale(MESSAGES[reason] or 'gather_invalid'), 'error')
end

local function gather(sourceId, entity)
    if busy then
        return
    end

    busy = true

    local key, c = entityKey(entity)
    local reply = lib.callback.await('scrap_shelter:gather:start', false, sourceId, GetEntityModel(entity), c.x, c.y, c.z)

    if not reply or not reply.ok then
        busy = false
        return refuse(reply, key)
    end

    local done = lib.progressCircle({
        duration = reply.duration,
        label = locale('gather_searching'),
        position = 'bottom',
        useWhileDead = false,
        canCancel = true,
        disable = { move = true, car = true, combat = true },
        anim = cfg.Anim,
    })

    if not done then
        lib.callback.await('scrap_shelter:gather:cancel', false)
        busy = false
        return notify(locale('gather_cancelled'))
    end

    local result = lib.callback.await('scrap_shelter:gather:finish', false)
    busy = false

    if not result or not result.ok then
        return refuse(result, key)
    end

    hiddenUntil[key] = GetGameTimer() + (cfg.Cooldown or 1800) * 1000

    if #result.items == 0 then
        return notify(locale('gather_nothing'))
    end

    local parts = {}

    for _, it in ipairs(result.items) do
        parts[#parts + 1] = ('%s x%d'):format(it.label, it.count)
    end

    notify(locale('gather_found', table.concat(parts, ', ')), 'success')
end

-- 調べ終わったと分かっている物は、選択肢を出さない(まだ取れるかの判断は、サーバー。これは見た目だけ)
local function canSearch(entity)
    if busy then
        return false
    end

    -- 建てた部品(パレット・段ボールなど)は、集める物ではない(ox_target の addModel は、同じモデルの、どの物にも付くので、ここで外す)
    if ScrapBuild and ScrapBuild.owned and ScrapBuild.owned[entity] then
        return false
    end

    local key = entityKey(entity)
    local untilMs = hiddenUntil[key]

    if untilMs and GetGameTimer() < untilMs then
        return false
    end

    hiddenUntil[key] = nil
    return true
end

local registered = {}

local function register()
    if not cfg.Enabled then
        return
    end

    for id, source in pairs(cfg.Sources or {}) do
        local name = 'scrap_shelter_gather_' .. id

        exports.ox_target:addModel(source.models, {
            {
                name = name,
                icon = source.icon or 'fa-solid fa-magnifying-glass',
                label = locale(source.label),
                distance = cfg.Distance,
                canInteract = canSearch,
                onSelect = function(data)
                    gather(id, data.entity)
                end,
            },
        })

        registered[id] = { models = source.models, name = name }
    end
end

register()

AddEventHandler('onResourceStop', function(resource)
    if resource ~= GetCurrentResourceName() then
        return
    end

    for _, r in pairs(registered) do
        exports.ox_target:removeModel(r.models, r.name)
    end
end)
