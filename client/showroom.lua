-- scrap_shelter / client / showroom.lua
-- 管理者の道具(開発用): /scrap_show [pieces|doors|gates|cardboard|misc|gather]
--   部品に使えそうな物(pieces)・家のドアの候補(doors)・平らな段ボール/スクラップ(cardboard)・板/マットレス(misc)・街で集める物(gather)を、自分の前に一列に並べて、見て・歩いて確かめる(展示場)。
--   確かめたいこと: 見た目 / 当たり判定(ぶつかるか・乗れるか)/ 原点(赤い点。モデルの基準の位置。置き方の計算に要る)/ 寸法。
--   各物の上に、名前と寸法(幅 x 奥行き x 高さ)が出る。寸法と、箱の最小・最大の座標(原点から見た位置)は、F8 とサーバーのログにも出る。
--   もう一度打つと、片付ける。物は、自分のクライアントだけに出る(ほかの人には見えない・保存しない)。
-- 広い平らな場所で使う(物は、足元の高さに置く)。

local SETS = {
    -- 部品に使えそうな物(/scrap_modelcheck の結果から。2026-12-06)
    pieces = {
        'prop_fncwood_07a', 'prop_fncwood_16a', 'prop_fncwood_01a', 'prop_fncwood_01c', 'prop_fncwood_01b', 'prop_fncwood_04a', 'prop_fncwood_11a',
        'prop_bs_map_door_01', 'prop_pallet_01a', 'prop_pallet_02a', 'prop_cons_plank', 'prop_boxpile_07d', 'prop_cardbordbox_05a',
    },
    -- 家のドアの候補(2026-12-07)。扉だけの物(枠なし)で、原点が蝶番の側にあるものが、回して開けるのに向く。
    --   prop_ で始まる物は、ふつうの物(置くと確実に出る)。名前は、公開の「GTA V の物の一覧」にある物(ゲームにあるかは、実行すると分かる = ゲームに無ければ「ゲームに無い」と出る)。
    --   v_ilev_ で始まる物は、内装用の物。v_ilev_fa_frontdoor(フランクリンの家の玄関。公開のドア一覧のハッシュと一致)は、置いても表示されなかった(実機)ので、比べる用に残す。
    --   prop_bs_map_door_01 は、いまの枠(比べる用)。気に入った物は、/scrap_doormodel <名前> で、置いたドアに当てはめて試す。
    doors = {
        'prop_michael_door', 'prop_map_door_01', 'prop_v_door_44', 'prop_ret_door', 'prop_ret_door_02', 'prop_ret_door_03', 'prop_ret_door_04',
        'prop_motel_door_09', 'prop_ron_door_01', 'prop_shop_front_door_l', 'prop_ss1_10_door_l', 'prop_hw1_23_door', 'prop_cs4_11_door',
        'prop_ch1_07_door_01l', 'prop_ch3_04_door_01l', 'prop_bh1_44_door_01l', 'prop_cs6_03_door_l', 'prop_sm_27_door', 'prop_door_01', 'prop_ld_bankdoors_02',
        'v_ilev_fa_frontdoor', 'v_ilev_ml_door1', 'v_ilev_ph_door01', 'prop_bs_map_door_01',
    },
    -- 門・柵の扉の候補(2026-12-07)。ふつうの物(prop_)なので、描かれるはず。ドアの代わりに使える。/scrap_doormodel <名前> で、置いたドアに当てはめて試す
    gates = {
        'prop_fncwood_07a', 'prop_fncwood_07gate1', 'prop_fncwood_16a', 'prop_fncwood_16b', 'prop_fncwood_16c', 'prop_fncwood_01a', 'prop_gate_farm_01a',
        'prop_bh1_03_gate_l', 'prop_cs_gravyard_gate_l', 'prop_fnclink_02gate1', 'prop_fnclink_03gate1', 'prop_fncres_02_gate1', 'prop_fncsec_01gate', 'prop_lrggate_01_l',
        'prop_sc1_06_gate_l', 'prop_gate_tep_01_l', 'prop_facgate_02_l', 'prop_arm_gate_l', 'prop_sm_27_gate',
    },
    -- 平らな段ボール・スクラップ。名前は、公開の一覧(2015 年)と記憶による。cardpile は、一覧に無い(記憶だけ = 未確認)。ゲームに無ければ「ゲームに無い」と出る
    cardboard = {
        'prop_rub_cardpile_01', 'prop_rub_cardpile_02', 'prop_rub_cardpile_03', 'prop_rub_cardpile_04', 'prop_rub_cardpile_05', 'prop_rub_cardpile_06', 'prop_rub_cardpile_07',
        'prop_rub_scrap_02', 'prop_rub_scrap_03', 'prop_rub_scrap_04', 'prop_rub_scrap_05', 'prop_rub_scrap_06', 'prop_rub_scrap_07',
        'prop_ld_scrap', 'prop_scrap_win_01', 'prop_scrap_2_crate', 'prop_rub_pile_01', 'prop_rub_pile_02',
    },
    -- 板・合板・マットレス(部品の補強・ベッドの候補)。名前は、公開の一覧(2015 年)による
    misc = {
        'prop_plywoodpile_01a', 'prop_plywoodpile_01b', 'prop_rub_planks_01', 'prop_rub_planks_02', 'prop_rub_planks_03', 'prop_rub_planks_04', 'prop_byard_planks01',
        'prop_rub_matress_01', 'prop_rub_matress_02', 'prop_rub_matress_03', 'prop_rub_matress_04', 'prop_homeless_matress_01', 'prop_homeless_matress_02',
    },
    -- 街で集める物
    gather = {
        'prop_cardbordbox_01a', 'prop_cardbordbox_02a', 'prop_cardbordbox_03a', 'prop_cardbordbox_04a', 'prop_cardbordbox_05a', 'prop_cs_cardbox_01',
        'prop_boxpile_01a', 'prop_boxpile_02b', 'prop_boxpile_04a', 'prop_boxpile_06b', 'prop_boxpile_07d', 'prop_boxpile_10a',
        'prop_pallet_pile_01', 'prop_woodpile_01a', 'prop_woodpile_01b', 'prop_box_wood05a', 'prop_box_wood02a',
        'prop_bin_01a', 'prop_bin_02a', 'prop_rub_binbag_01', 'prop_rub_binbag_03', 'prop_rub_pile_01', 'prop_rub_pile_02',
    },
}

local GAP = 0.8               -- 物と物の間(m)
local ROW_WIDTH = 28.0        -- 一列の幅(これを超えたら、次の列)
local ROW_GAP = 2.5           -- 列と列の間(m)
local FIRST_ROW = 4.0         -- 自分から、最初の列までの距離(m)
local LABEL_RANGE = 40.0      -- ここまで近づいたら、名前を出す(m)

local spawned = {}            -- { entity, label, lx, ly, lz }
local generation = 0          -- 名前を描くループの世代(片付けたら、古いループは止まる)

local function clear()
    generation = generation + 1

    for _, o in ipairs(spawned) do
        if DoesEntityExist(o.entity) then
            DeleteEntity(o.entity)
        end
    end

    spawned = {}
end

local function drawText3d(x, y, z, text)
    SetDrawOrigin(x, y, z, 0)
    SetTextScale(0.0, 0.32)
    SetTextFont(4)
    SetTextCentre(true)
    SetTextOutline()
    SetTextColour(255, 255, 255, 235)
    BeginTextCommandDisplayText('STRING')
    AddTextComponentSubstringPlayerName(text)
    EndTextCommandDisplayText(0.0, 0.0)
    ClearDrawOrigin()
end

local function startDrawing()
    local mine = generation

    CreateThread(function()
        while mine == generation do
            local pc = GetEntityCoords(cache.ped)

            for _, o in ipairs(spawned) do
                local dx, dy = o.lx - pc.x, o.ly - pc.y

                if dx * dx + dy * dy < LABEL_RANGE * LABEL_RANGE then
                    drawText3d(o.lx, o.ly, o.lz, o.label)

                    -- 原点(モデルの基準の位置)を、赤い小さな球で示す
                    local c = GetEntityCoords(o.entity)
                    DrawMarker(28, c.x, c.y, c.z, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.08, 0.08, 0.08, 255, 60, 60, 220, false, false, 2, false, nil, nil, false)
                end
            end

            Wait(0)
        end
    end)
end

-- 並べる。置いた数と、報告の行を返す
local function build(setName)
    local ped = cache.ped
    local p = GetEntityCoords(ped)
    local heading = GetEntityHeading(ped)
    local rad = math.rad(heading)
    local rx, ry = math.cos(rad), math.sin(rad)           -- 自分から見て右
    local fx, fy = -math.sin(rad), math.cos(rad)          -- 自分から見て前
    local cursor, rowForward, rowDepth = -ROW_WIDTH / 2, FIRST_ROW, 0.0
    local lines = { ('[show:%s]'):format(setName) }
    local count = 0

    for _, name in ipairs(SETS[setName]) do
        local hash = joaat(name)

        if not IsModelInCdimage(hash) then
            lines[#lines + 1] = ('  %-28s %s'):format(name, locale('model_missing'))
        elseif not pcall(lib.requestModel, hash, 5000) then
            lines[#lines + 1] = ('  %-28s %s'):format(name, locale('model_load_failed'))
        else
            local mn, mx = GetModelDimensions(hash)
            local w, d, h = mx.x - mn.x, mx.y - mn.y, mx.z - mn.z

            if cursor + w > ROW_WIDTH / 2 then              -- 列がいっぱいなら、次の列へ
                rowForward = rowForward + rowDepth + ROW_GAP
                cursor, rowDepth = -ROW_WIDTH / 2, 0.0
            end

            -- 箱の中心を置きたい点。物の向きは、自分と同じ(物の x 軸 = 自分の右、y 軸 = 自分の前)
            local cx, cy = cursor + w / 2, rowForward + d / 2
            local px, py = p.x + rx * cx + fx * cy, p.y + ry * cx + fy * cy
            -- 原点は、箱の中心から、箱の中心の原点からのずれ(mn と mx の真ん中)だけ戻した所
            local offX, offY = (mn.x + mx.x) / 2, (mn.y + mx.y) / 2
            local ox, oy = px - (rx * offX + fx * offY), py - (ry * offX + fy * offY)

            local entity = CreateObjectNoOffset(hash, ox, oy, p.z, false, false, false)
            SetEntityHeading(entity, heading)
            PlaceObjectOnGroundProperly(entity)
            FreezeEntityPosition(entity, true)
            SetEntityCollision(entity, true, true)
            SetModelAsNoLongerNeeded(hash)

            local c = GetEntityCoords(entity)
            spawned[#spawned + 1] = {
                entity = entity,
                label = ('%s~n~%.2f x %.2f x %.2f'):format(name, w, d, h),
                lx = px, ly = py, lz = c.z + mx.z + 0.35,
            }

            lines[#lines + 1] = ('  %-28s %.2f x %.2f x %.2f   min(%.2f, %.2f, %.2f) max(%.2f, %.2f, %.2f)'):format(name, w, d, h, mn.x, mn.y, mn.z, mx.x, mx.y, mx.z)
            count = count + 1
            cursor = cursor + w + GAP
            rowDepth = math.max(rowDepth, d)
        end
    end

    return count, lines
end

RegisterNetEvent('scrap_shelter:client:show', function(setName)
    if #spawned > 0 then
        clear()
        return lib.notify({ title = locale('title'), description = locale('show_cleared'), type = 'inform' })
    end

    setName = setName or 'pieces'

    if not SETS[setName] then
        return lib.notify({ title = locale('title'), description = locale('show_unknown_set', setName), type = 'error' })
    end

    local count, lines = build(setName)

    for _, l in ipairs(lines) do
        print(l)
    end

    if count > 0 then
        startDrawing()
    end

    lib.notify({ title = locale('title'), description = locale('show_started', count), type = 'inform' })
    TriggerServerEvent('scrap_shelter:server:modelReport', lines)
end)

AddEventHandler('onResourceStop', function(resource)
    if resource == GetCurrentResourceName() then
        clear()
    end
end)
