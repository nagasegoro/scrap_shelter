-- scrap_shelter / client / modelcheck.lua
-- 管理者の道具(開発用): /scrap_modelcheck(サーバーが権限を確かめて、このクライアントに知らせる)
--   候補のモデルが、このゲームにあるか、寸法(幅 x 奥行き x 高さ。m)はいくらかを調べて、F8 のコンソールと、サーバーのログに出す。
--   部品(床・壁・天井・ドア)に、どの物が使えるかを決めるための、材料。部品が決まったら、このファイルは要らなくなる(配布物からは外せる)。
-- GTA V の物は、大きさを変えられない(スケールの命令が無い)ので、部品に使えるかは、ここで出る寸法で決める。
-- 名前は、公開されている物の一覧と記憶による仮のもの。ゲームに無ければ「無い」と出る(GTA V のフォルダは、見ない・触らない)。

local CANDIDATES = {
    -- 集める(段ボール・木・ゴミ。街に置いてある物)
    gather_cardboard = { 'prop_cardbordbox_01a', 'prop_cardbordbox_02a', 'prop_cardbordbox_03a', 'prop_cardbordbox_04a', 'prop_cardbordbox_05a', 'prop_cs_cardbox_01', 'prop_boxpile_01a', 'prop_boxpile_02b', 'prop_boxpile_04a', 'prop_boxpile_06b', 'prop_boxpile_07d', 'prop_boxpile_10a', 'prop_boxpile_10b' },
    gather_wood = { 'prop_pallet_01a', 'prop_pallet_02a', 'prop_pallet_pile_01', 'prop_woodpile_01a', 'prop_woodpile_01b', 'prop_box_wood05a', 'prop_box_wood02a' },
    gather_trash = { 'prop_dumpster_01a', 'prop_dumpster_02a', 'prop_dumpster_3a', 'prop_bin_01a', 'prop_bin_02a', 'prop_rub_binbag_01', 'prop_rub_binbag_03' },
    -- 部品に使えそうな物(板・フェンス・段ボール箱の大きいもの など)
    piece_floor = { 'prop_pallet_01a', 'prop_pallet_02a', 'prop_conc_slab_01', 'prop_ind_pallet_01' },
    piece_wall = { 'prop_fncwood_01a', 'prop_fncwood_01b', 'prop_fncwood_01c', 'prop_fncwood_04a', 'prop_fncwood_05a', 'prop_fncwood_07a', 'prop_fncwood_11a', 'prop_fncwood_16a', 'prop_boxpile_07d', 'prop_cardbordbox_05a' },
    piece_ceiling = { 'prop_fncwood_01a', 'prop_pallet_01a', 'prop_cons_plank', 'prop_sheet_metal_01' },
    piece_door = { 'prop_cs_door_01', 'prop_bs_map_door_01', 'prop_fncwood_16a' },
}

-- モデルを読み込んで、寸法を返す。ゲームに無ければ nil、読み込めなければ false
local function inspect(name)
    local hash = joaat(name)

    if not IsModelInCdimage(hash) then
        return nil
    end

    local ok = pcall(lib.requestModel, hash, 5000)

    if not ok then
        return false
    end

    local min, max = GetModelDimensions(hash)
    SetModelAsNoLongerNeeded(hash)
    return { w = max.x - min.x, d = max.y - min.y, h = max.z - min.z }
end

RegisterNetEvent('scrap_shelter:client:modelcheck', function()
    -- サーバー以外(他のスクリプト・チート)から呼ばれても、結果をサーバーに送るだけで害は無い(サーバーが権限を確かめる)
    local lines = {}
    local groups = {}

    for group in pairs(CANDIDATES) do
        groups[#groups + 1] = group
    end

    table.sort(groups)

    for _, group in ipairs(groups) do
        lines[#lines + 1] = ('[%s]'):format(group)

        for _, name in ipairs(CANDIDATES[group]) do
            local r = inspect(name)

            if r == nil then
                lines[#lines + 1] = ('  %-28s %s'):format(name, locale('model_missing'))
            elseif r == false then
                lines[#lines + 1] = ('  %-28s %s'):format(name, locale('model_load_failed'))
            else
                lines[#lines + 1] = ('  %-28s %.2f x %.2f x %.2f'):format(name, r.w, r.d, r.h)
            end
        end
    end

    for _, l in ipairs(lines) do
        print(l)
    end

    lib.notify({ title = locale('title'), description = locale('modelcheck_done', #lines), type = 'inform' })
    TriggerServerEvent('scrap_shelter:server:modelReport', lines)
end)
