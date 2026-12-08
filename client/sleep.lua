-- scrap_shelter / client / sleep.lua
-- 寝袋で寝る(置く・拾う・見た目は client/free.lua。サーバーは server/bag.lua)。
--   自分の寝袋のそばで「寝る」を選ぶと、サーバーに確かめて(自分の寝袋か・近いか)、暗転して、寝袋に横になる。
--   寝ている間、体力が少しずつ回復する(Config.Bag.Sleep.HealPerSecond)。E で起きる。ダメージを受けた・死んだ・寝袋が無くなったときも、目が覚める。
--   寝ている間は、ox_target(物を選ぶ)・建築・拾うはできない(ScrapBuild.asleep)。
-- 体力は、もともとクライアントが持つものなので、回復もここで行う(サーバーは、寝てよいかだけを確かめる)。

local bagCfg = Config.Bag or {}
local sleepCfg = bagCfg.Sleep or {}

local current = nil                -- 寝ている間: { id = 寝袋の番号, token = {}, x, y, z(寝る位置), h(向き), bx, by, bz(寝袋) }
local tune = { z = nil, h = nil }  -- /scrap_sleeptune で、ゲーム内で試す値(この端末だけ・再起動で消える)。z = 人の原点の、寝袋の面からの高さ(ZOffset の代わり)

local function notify(text, kind)
    lib.notify({ title = locale('title'), description = text, type = kind or 'inform' })
end

local function fade(out)
    if out then
        DoScreenFadeOut(400)
    else
        DoScreenFadeIn(500)
    end

    local t = GetGameTimer()

    while (out and not IsScreenFadedOut() or not out and not IsScreenFadedIn()) and GetGameTimer() - t < 1200 do
        Wait(0)
    end
end

local function targeting(disabled)
    if exports.ox_target and exports.ox_target.disableTargeting then
        pcall(function() exports.ox_target:disableTargeting(disabled) end)
    end
end

-- 寝る姿のアニメーション(使えなければ nil)
local function loadAnim()
    local a = sleepCfg.Anim

    if not (a and a.dict and a.clip) then
        return nil
    end

    if DoesAnimDictExist and not DoesAnimDictExist(a.dict) then
        return nil
    end

    if not pcall(lib.requestAnimDict, a.dict, 2000) then
        return nil
    end

    return a
end

-- 寝袋の長いほうの辺に沿って寝る(模型の幅 x と奥行 y の長いほう)
local function sleepHeading(item, fallback)
    local heading = fallback or 0.0
    local ent = item and item.ent

    if ent and DoesEntityExist(ent) then
        heading = GetEntityHeading(ent)
        local mn, mx = GetModelDimensions(GetEntityModel(ent))

        if mn and mx and (mx.x - mn.x) > (mx.y - mn.y) then
            heading = heading - 90.0                                   -- 長い辺が、模型の x 軸のとき
        end
    end

    return heading + (tune.h or sleepCfg.HeadingOffset or 0.0)
end

-- 寝る位置 = 寝袋の位置(寝袋の中心の x, y)と、寝袋の面(上面)の、ZOffset 上。
-- 寝る動きは、人の原点が「立ったときの高さ(地面から約 1 m)」のとき、体が、地面(ここでは、寝袋の面)に横たわる姿になる(だから、既定は 1.0)。原点を低くすると、体が、寝袋・地面の中に入って、見えなくなる
local function sleepPos(c)
    return c.bx, c.by, c.top + (tune.z or sleepCfg.ZOffset or 1.0)
end

local function canSleep(ped)
    return not (IsEntityDead(ped) or IsPedInAnyVehicle(ped, false) or IsPedSwimming(ped) or IsPedFalling(ped) or IsPedRagdoll(ped))
end

local function wake(why)
    local c = current

    if not c then
        return
    end

    current = nil
    ScrapBuild.asleep = false
    lib.hideTextUI()
    targeting(false)

    local ped = PlayerPedId()
    local dead = IsEntityDead(ped)

    if not dead then
        fade(true)
        ClearPedTasks(ped)
        FreezeEntityPosition(ped, false)
        SetEntityCoords(ped, c.bx, c.by, c.top + 1.0, false, false, false, false)       -- 寝袋の上に立つ(人の原点は、地面から約 1 m)
        SetEntityHeading(ped, c.h)
        Wait(200)
        ClearPedBloodDamage(ped)
        fade(false)
    else
        FreezeEntityPosition(ped, false)
    end

    if why == 'hurt' then
        notify(locale('sleep_hurt'), 'error')
    elseif why == 'full' then
        notify(locale('sleep_rested'), 'success')
    end

    TriggerEvent('scrap_shelter:client:woke', why)
end

local function loop(c)
    local ped = PlayerPedId()
    local interval = 1000
    local nextHeal = GetGameTimer() + interval
    local lastHp = GetEntityHealth(ped)

    lib.showTextUI(locale('sleep_hint'), { position = 'bottom-center' })

    while current == c do
        local now = GetGameTimer()
        local hp = GetEntityHealth(ped)
        local max = GetEntityMaxHealth(ped)

        if IsEntityDead(ped) then
            return wake('dead')
        end

        if not ScrapBuild.bagItem(c.id) then
            return wake('gone')
        end

        if hp < lastHp then                                  -- 回復の間に、体力が減った = ダメージ
            return wake('hurt')
        end

        -- 動きが途切れたら、流し直す(人を固定しているので、途切れると「大の字」で止まって見えるため)
        if c.anim and now >= (c.animCheck or 0) then
            c.animCheck = now + 500

            if not IsEntityPlayingAnim(ped, c.anim.dict, c.anim.clip, 3) then
                TaskPlayAnim(ped, c.anim.dict, c.anim.clip, 8.0, -8.0, -1, 1, 0.0, false, false, false)
            end
        end

        if IsControlJustPressed(0, 38) then
            return wake('user')
        end

        if now >= nextHeal then
            nextHeal = now + interval

            if hp < max then
                hp = math.min(max, hp + (sleepCfg.HealPerSecond or 2))
                SetEntityHealth(ped, hp)
            end

            if hp >= max and sleepCfg.WakeWhenFull then
                return wake('full')
            end
        end

        lastHp = hp
        Wait(0)
    end
end

local function lieDown(c)
    local ped = PlayerPedId()
    local x, y, z = sleepPos(c)
    local anim = loadAnim()

    FreezeEntityPosition(ped, true)
    SetEntityCoordsNoOffset(ped, x, y, z, false, false, false)
    SetEntityHeading(ped, c.h)
    SetCurrentPedWeapon(ped, joaat('WEAPON_UNARMED'), true)

    if anim then
        TaskPlayAnim(ped, anim.dict, anim.clip, 8.0, -8.0, -1, 1, 0.0, false, false, false)
        Wait(300)
    end

    if anim and IsEntityPlayingAnim(ped, anim.dict, anim.clip, 3) then
        c.anim = anim                                                             -- 流れている(途切れたら、loop が流し直す)
    elseif sleepCfg.Scenario then
        TaskStartScenarioInPlace(ped, sleepCfg.Scenario, 0, true)                -- アニメーションが流れなかったら、標準の「寝そべる」の動き
        Wait(300)
    end

    SetEntityVisible(ped, true, false)                                            -- 消えて見えないことが無いように
    ResetEntityAlpha(ped)
end

-- 調べる用: 寝たあとの、体の位置・見えているか・動きが流れているかを、サーバーのログに残す(管理者だけ。Config.Bag.Sleep.Report)
local function report(c)
    if not sleepCfg.Report then
        return
    end

    local ped = PlayerPedId()
    local o = GetEntityCoords(ped)
    local lines = { ('[sleep] bag(%.2f, %.2f, %.2f) top %.2f  ped(%.2f, %.2f, %.2f) heading %.0f'):format(c.bx, c.by, c.bz, c.top, o.x, o.y, o.z, GetEntityHeading(ped)) }
    local names = { pelvis = 11816, head = 31086, footL = 14201, footR = 52301 }

    for _, key in ipairs({ 'pelvis', 'head', 'footL', 'footR' }) do
        local b = GetPedBoneCoords(ped, names[key], 0.0, 0.0, 0.0)
        lines[#lines + 1] = ('[sleep] %s offset from ped: (%.2f, %.2f, %.2f)'):format(key, b.x - o.x, b.y - o.y, b.z - o.z)
    end

    lines[#lines + 1] = ('[sleep] visible %s  alpha %s  anim playing %s  scenario %s'):format(tostring(IsEntityVisible(ped)), tostring(GetEntityAlpha(ped)), tostring(c.anim ~= nil and IsEntityPlayingAnim(ped, c.anim.dict, c.anim.clip, 3)), tostring(c.anim == nil))
    TriggerServerEvent('scrap_shelter:server:modelReport', lines)
end

-- 寝袋(client/free.lua の物)の「寝る」から呼ばれる
function ScrapBuild.sleep(item)
    if current or sleepCfg.Enabled == false or not item then
        return
    end

    local ped = PlayerPedId()

    if not canSleep(ped) then
        return notify(locale('sleep_cant'), 'error')
    end

    local res = lib.callback.await('scrap_shelter:bag:sleep', false, item.id)

    if not (res and res.ok) then
        return notify(ScrapBuild.reasonText(res and res.reason or 'invalid'), 'error')
    end

    if current or not canSleep(PlayerPedId()) then                                -- 返事を待つ間に、状況が変わった
        return
    end

    local c = { id = item.id, bx = res.x, by = res.y, bz = res.z, h = res.h or 0.0, top = res.z + 0.12 }

    local ent = item.ent

    if ent and DoesEntityExist(ent) then
        local _, mx = GetModelDimensions(GetEntityModel(ent))

        if mx and mx.z and mx.z > 0.0 then
            c.top = res.z + mx.z                                                   -- 寝袋の面(原点は、厚みの中央)
        end
    end

    c.h = sleepHeading(item, res.h)
    current = c
    ScrapBuild.asleep = true
    targeting(true)

    fade(true)
    lieDown(c)
    fade(false)

    CreateThread(function()
        Wait(800)

        if current == c then
            report(c)
        end
    end)

    loop(c)
end

-- 試す用: ゲームの中で、寝る高さ・向きの補正を変える(寝ている最中なら、すぐ反映)。引数なし = 設定の値にもどす
RegisterCommand('scrap_sleeptune', function(_, args)
    tune.z, tune.h = tonumber(args[1]), tonumber(args[2])

    if current then
        local ped = PlayerPedId()
        local x, y, z = sleepPos(current)
        SetEntityCoordsNoOffset(ped, x, y, z, false, false, false)
        local item = ScrapBuild.bagItem(current.id)
        SetEntityHeading(ped, sleepHeading(item, current.h))
    end

    notify(locale('sleep_tune', tune.z or sleepCfg.ZOffset or 1.0, tune.h or sleepCfg.HeadingOffset or 0.0), 'inform')
end, false)

AddEventHandler('onResourceStop', function(resource)
    if resource ~= GetCurrentResourceName() or not current then
        return
    end

    local ped = PlayerPedId()
    current = nil
    ScrapBuild.asleep = false
    ClearPedTasks(ped)
    FreezeEntityPosition(ped, false)
    lib.hideTextUI()
    targeting(false)
end)
