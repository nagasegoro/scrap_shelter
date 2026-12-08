-- scrap_shelter / server / damage.lua
-- 部品・壁の「壊れにくさ(hp)」と、ダメージを与える窓口。火(server/fire.lua)も、のちのレイド(近接・爆発での破壊)も、ここを通す。
--   hp は、設定の hp(Config.Build.Pieces[種類].hp・Materials[種類].hp。段ボール 60・木 300・金属 1000)。減った分は、メモリだけで持つ(再起動で、元にもどる)。
--   0 になると、壊れる(アイテムは戻らない)。壊す処理は、支えの判定を使わない(焼け落ちた床の上の壁は、残って、宙に浮く = 外せる)。
-- 物の持ち主を知らなくてよい(だれの物でも)。「だれが壊してよいか」の判断は、呼ぶ側(レイドは、鍵と仲間のあと)。
-- 物の指し方: kind = 'o'(自由に置いた壁。server/objects.lua)| 'p'(格子の部品。server/build.lua)、id = その番号。

Damage = {}

local cfg = Config.Build or {}
local cell = cfg.Cell or 2.0

local hp = {}                   -- ['o:12'] = 残りの hp(減っている物だけ)

local function keyOf(kind, id)
    return kind .. ':' .. id
end

Damage.key = keyOf

-- 物の設定と、中心の位置(m)。無ければ nil
function Damage.item(kind, id)
    if kind == 'o' then
        local o = Objects.state.objects[id]
        local def = o and cfg.Materials and cfg.Materials[o.kind]

        if not def then
            return nil
        end

        return { def = def, x = o.x / 1000, y = o.y / 1000, z = o.z / 1000 }
    elseif kind == 'p' then
        local p = Build.state.pieces[id]
        local def = p and cfg.Pieces and cfg.Pieces[p.kind]
        local base = p and Build.state.bases[p.base]

        if not (def and base) then
            return nil
        end

        local cx, cy, ch = Grid.center(p, cell, cfg.WallHeight)
        return { def = def, x = cx, y = cy, z = base.z0 + (p.lvl or 0) * Grid.levelHeight() + ch }
    end

    return nil
end

function Damage.maxHp(def)
    return def.hp or 100
end

-- 残りの hp(無ければ nil)
function Damage.hp(kind, id)
    local it = Damage.item(kind, id)

    if not it then
        return nil
    end

    return hp[keyOf(kind, id)] or Damage.maxHp(it.def)
end

-- 壊す(アイテムは戻らない)。壊したら true
function Damage.destroy(kind, id, cause)
    hp[keyOf(kind, id)] = nil

    local done = false

    if kind == 'o' then
        done = Objects.destroy(id)
    elseif kind == 'p' then
        done = Build.destroy(id)
    end

    if done then
        TriggerEvent('scrap_shelter:destroyed', kind, id, cause)
    end

    return done
end

-- amount だけ、hp を減らす。残りの hp を返す(壊れたら 0・物が無ければ nil)
function Damage.hit(kind, id, amount, cause)
    local it = Damage.item(kind, id)

    if not it then
        hp[keyOf(kind, id)] = nil
        return nil
    end

    local left = (hp[keyOf(kind, id)] or Damage.maxHp(it.def)) - amount

    if left <= 0 then
        Damage.destroy(kind, id, cause)
        return 0
    end

    hp[keyOf(kind, id)] = left
    return left
end

-- 全部の物を、順に fn(kind, id, item) へ渡す(途中で壊れてもよいように、先に一覧を作る)
function Damage.each(fn)
    local list = {}

    for id in pairs(Objects.state.objects) do
        list[#list + 1] = { 'o', id }
    end

    for id in pairs(Build.state.pieces) do
        list[#list + 1] = { 'p', id }
    end

    for _, e in ipairs(list) do
        local it = Damage.item(e[1], e[2])

        if it then
            fn(e[1], e[2], it)
        end
    end
end

Damage.state = { hp = hp }
