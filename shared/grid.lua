-- scrap_shelter / shared / grid.lua
-- 建てる(骨組み): 格子と、置いてよいかの規則。クライアント(置く前の確認・見た目)とサーバー(本当の判定)で、同じ処理を使う。
--
-- 部品の位置の決め方(整数の座標。世界の座標に固定した格子。階 lvl = 0, 1, 2 ...):
--   床・天井 = マス (gx, gy)。マスは、x が gx*Cell 〜 (gx+1)*Cell、y が gy*Cell 〜 (gy+1)*Cell
--   柱       = マスの角(格子点)(gx, gy)= 世界の (gx*Cell, gy*Cell)
--   壁・ドア = マスのふち (gx, gy, dir)。dir 0 = マス (gx, gy) の「南のふち」(y = gy*Cell。x 方向に伸びる)/ dir 1 = マス (gx, gy) の「西のふち」(x = gx*Cell。y 方向に伸びる)
--   階段     = 始まりのマス (gx, gy) と、向き dir(0 = +y・1 = -x・2 = -y・3 = +x。上る向き)。始まりのマスと、その先のマスの 2 マスぶん
-- ふちは、2 つのマスの境目。どちらのマスから見ても、同じふちになる(重複しない)。
--
-- 階: 1 階(lvl 0)の床 = 「床」の部品。**上の階の床 = 下の階の天井**(天井は、歩ける)。階 lvl の地面の高さ = z0 + lvl * LevelHeight。
--   天井(上の階の床)は、角に柱が MinPillars 本以上ないと置けない(柱が骨組みを支える)。階段の上の端には、上の階の床(天井)が要る。
--
-- 種類(kind)と形(shape): 部品の「種類」は材質の違い(floor = パレットの床 / wall = 板の壁 / wall_card = 段ボール箱の壁 ...)。
-- 置く規則・場所の鍵・つなげ方は、「形」で決まる(同じ形の種類は、同じ規則。同じマスに、床は 1 つ)。形は Config.Build.Pieces[種類].shape(省略すると、種類と同じ)。
-- 向き(heading)は GTA の規則: 反時計回りに増える。物の x 軸は、向き h のとき (cos h, sin h)。

Grid = {}

local floor, cos, sin, rad, abs = math.floor, math.cos, math.sin, math.rad, math.abs

local function cfg()
    return (Config and Config.Build) or {}
end

-- 1 階ぶんの高さ(m)
function Grid.levelHeight()
    return cfg().LevelHeight or 2.4
end

function Grid.cellAt(x, y, cell)
    return floor(x / cell), floor(y / cell)
end

function Grid.cellCenter(gx, gy, cell)
    return (gx + 0.5) * cell, (gy + 0.5) * cell
end

-- (x, y) にいちばん近いふち。gx, gy, dir
function Grid.nearestEdge(x, y, cell)
    local fx, fy = x / cell, y / cell
    local ix, iy = floor(fx + 0.5), floor(fy + 0.5)           -- いちばん近い縦の線・横の線
    local dx, dy = abs(fx - ix), abs(fy - iy)

    if dy <= dx then
        return floor(fx), iy, 0                                -- 横の線(y = iy*cell)の上の、x の列 floor(fx)
    end

    return ix, floor(fy), 1                                    -- 縦の線(x = ix*cell)の上の、y の列 floor(fy)
end

-- (x, y) にいちばん近い格子点(柱の位置)
function Grid.nearestVertex(x, y, cell)
    return floor(x / cell + 0.5), floor(y / cell + 0.5)
end

-- ふちが接している 2 つのマス
function Grid.edgeCells(gx, gy, dir)
    if dir == 0 then
        return { { gx, gy }, { gx, gy - 1 } }
    end

    return { { gx, gy }, { gx - 1, gy } }
end

-- 格子点を角にもつ 4 つのマス(柱の足元の床・甲板を探す)
function Grid.vertexCells(vx, vy)
    return { { vx, vy }, { vx - 1, vy }, { vx, vy - 1 }, { vx - 1, vy - 1 } }
end

-- マスの 4 つの角(格子点)
function Grid.cellCorners(gx, gy)
    return { { gx, gy }, { gx + 1, gy }, { gx, gy + 1 }, { gx + 1, gy + 1 } }
end

-- 階段の「上る向き」(dir 0〜3)→ マスで 1 つ進む向き
local DIRV = { [0] = { 0, 1 }, [1] = { -1, 0 }, [2] = { 0, -1 }, [3] = { 1, 0 } }

function Grid.dirVec(dir)
    local v = DIRV[(dir or 0) % 4]
    return v[1], v[2]
end

-- 種類 → 形('floor' | 'ceiling' | 'pillar' | 'wall' | 'door')
function Grid.shape(kind)
    local pieces = Config and Config.Build and Config.Build.Pieces
    local def = pieces and pieces[kind]
    return def and def.shape or kind
end

function Grid.isEdgeKind(kind)
    kind = Grid.shape(kind)
    return kind == 'wall' or kind == 'door'
end

-- 同じ場所に 2 つ置けないための鍵の一覧(データベースの UNIQUE には、先頭の 1 つを使う)
-- 1 階(lvl 0)の鍵は、古い形のまま(すでに保存してある部品と、同じ鍵になる)
function Grid.slots(kind, gx, gy, dir, lvl)
    local shape = Grid.shape(kind)
    lvl = lvl or 0

    local function suffix(L)
        return L > 0 and (':' .. L) or ''
    end

    if shape == 'floor' then
        return { ('F:%d:%d'):format(gx, gy) }
    elseif shape == 'ceiling' then
        return { ('C:%d:%d%s'):format(gx, gy, suffix(lvl)) }
    elseif shape == 'pillar' then
        return { ('P:%d:%d:%d'):format(gx, gy, lvl) }
    end

    return { ('E:%d:%d:%d%s'):format(gx, gy, dir or 0, suffix(lvl)) }
end

function Grid.slot(kind, gx, gy, dir, lvl)
    return Grid.slots(kind, gx, gy, dir, lvl)[1]
end

-- 部品の基準点(世界の x, y)と、向き
--   床・天井 = マスの中心 / 柱 = 格子点 / 壁・ドア = ふちの中心
function Grid.anchor(kind, gx, gy, dir, cell)
    local shape = Grid.shape(kind)

    if shape == 'pillar' then
        return gx * cell, gy * cell, 0.0
    elseif not Grid.isEdgeKind(kind) then
        local cx, cy = Grid.cellCenter(gx, gy, cell)
        return cx, cy, 0.0
    end

    if dir == 0 then
        return (gx + 0.5) * cell, gy * cell, 0.0
    end

    return gx * cell, (gy + 0.5) * cell, 90.0
end

-- ドアの、人がいる側: s = 開く側(state 1 で扉が出ていく側)を正とした、ドアの線からの距離(m)。t = ドアの線に沿った、中心からのずれ(m)。
-- 押し開けるドアは、s > 0 の側にいる人には state 2(反対へ開く)・s < 0 の側にいる人には state 1 で、人から遠ざかる側へ開く。
function Grid.doorSide(piece, cell, px, py)
    local ax, ay, ah = Grid.anchor(piece.kind, piece.gx, piece.gy, piece.dir, cell)
    local r = rad(ah)
    local dx, dy = px - ax, py - ay
    return dx * sin(r) - dy * cos(r), dx * cos(r) + dy * sin(r)
end

-- 部品を作る物 1 つの、世界の位置と向き。piece = { kind, gx, gy, dir, lvl }、z0 = この家の地面の高さ、open = ドアが開いているか
-- hinge = true の物は、ドアが開くと回る。回る角度は part.angle(度。省略すると 90。負なら時計回り = 観音開きの左の扉)。
-- 軸は part.pivot = { x, y }(部品の基準点からのずれ。省略すると、その物の原点 = その場で回るだけ)。
-- 軸のまわりで回すので、扉の板のように、原点が軸でない物も、蝶番を軸に開く。
function Grid.partWorld(piece, part, z0, cell, open)
    local ax, ay, ah = Grid.anchor(piece.kind, piece.gx, piece.gy, piece.dir, cell)
    local r = rad(ah)
    local lx, ly = part.x, part.y

    local swing = part.angle or 90.0

    -- open: true / false(全部開く・閉じる)か、-1〜1 の割合(開く途中。ドアが、ゆっくり開く動きに使う)。
    -- 負は、反対側へ開く(押し開けるドアは、人がいる側と反対へ開く = state 2)
    local k = 0.0

    if open == true then
        k = 1.0
    elseif type(open) == 'number' then
        k = open
    end

    if part.hinge and k ~= 0.0 and part.pivot then
        local a = rad(swing * k)
        local dx, dy = lx - part.pivot.x, ly - part.pivot.y
        lx = part.pivot.x + dx * cos(a) - dy * sin(a)            -- 軸から見たずれ (dx, dy) を、swing 度だけ回す(反時計回りが正)
        ly = part.pivot.y + dx * sin(a) + dy * cos(a)
    end

    local x = ax + lx * cos(r) - ly * sin(r)
    local y = ay + lx * sin(r) + ly * cos(r)
    local z = z0 + (piece.lvl or 0) * Grid.levelHeight() + part.z

    if Grid.shape(piece.kind) == 'floor' then
        z = z + ((piece.gx + piece.gy) % 2) * 0.012            -- 隣の床との、重なりのちらつきを避ける
    end

    if part.jz then
        z = z + part.jz * ((piece.gx + piece.gy + (piece.dir or 0)) % 2)      -- 壁どうしが重なる所(角)の、ちらつきを避ける(物ごとに、少しだけ高さを変える)
    end

    local h = ah + (part.h or 0)

    if part.hinge and k ~= 0.0 then
        h = h + swing * k
    end

    return x, y, z, h
end

-- 部品の中心(距離の確認用。世界の x, y, 地面からの高さの半分)
function Grid.center(piece, cell, height)
    local x, y = Grid.anchor(piece.kind, piece.gx, piece.gy, piece.dir, cell)
    return x, y, (height or 2.1) / 2
end

-- 建てられない円の中か
function Grid.inForbidden(x, y, zones)
    for _, z in ipairs(zones or {}) do
        local dx, dy = x - z.x, y - z.y

        if dx * dx + dy * dy <= z.radius * z.radius then
            return true
        end
    end

    return false
end

-- ---- 骨組みの一覧(床・天井・柱を、探しやすい形に)--------------------------------------------------------------------------
-- pieces = 自分の部品の一覧({ kind, gx, gy, dir, lvl })→ { floors = { ['gx:gy'] }, decks = { ['gx:gy:lvl'] }, pillars = { ['gx:gy:lvl'] } }
Grid.Sets = {}

-- virtual = 「見えないマス」の一覧({ gx, gy })。自由に置いた床(段ボールの床)の中心がある、格子のマス。そのマスは、床があるものとして、柱・天井・つなげる格子の床の規則に使う(floorCount には数えない)
function Grid.Sets.build(pieces, virtual)
    local sets = { floors = {}, decks = {}, pillars = {}, floorCount = 0 }

    for _, c in ipairs(virtual or {}) do
        sets.floors[c.gx .. ':' .. c.gy] = true
    end

    local seen = {}                  -- 本物の(格子の)床だけを数える

    for _, p in ipairs(pieces) do
        local shape = Grid.shape(p.kind)
        local lvl = p.lvl or 0

        if shape == 'floor' then
            local key = p.gx .. ':' .. p.gy

            if not seen[key] then
                seen[key] = true
                sets.floorCount = sets.floorCount + 1
            end

            sets.floors[key] = true
        elseif shape == 'ceiling' then
            sets.decks[p.gx .. ':' .. p.gy .. ':' .. lvl] = true
        elseif shape == 'pillar' then
            sets.pillars[p.gx .. ':' .. p.gy .. ':' .. lvl] = true
        end
    end

    return sets
end

-- ---- 置いてよいかの規則 ------------------------------------------------------------------------------------------
Grid.Rules = {}

-- その階で、そのマスは「歩ける面」があるか(1 階 = 床。上の階 = 下の階の天井)
local function walkable(sets, cx, cy, lvl)
    if lvl == 0 then
        return sets.floors[cx .. ':' .. cy] == true
    end

    return sets.decks[cx .. ':' .. cy .. ':' .. (lvl - 1)] == true
end

-- 置いたあと「ずっと」必要な支え。置くときと、外すとき(ほかの部品が支えを失わないか)の両方で使う。戻り値: true、または false と理由
function Grid.Rules.supported(sets, conf, kind, gx, gy, dir, lvl)
    local shape = Grid.shape(kind)
    lvl = lvl or 0

    if shape == 'floor' then
        return lvl == 0
    elseif shape == 'pillar' then
        for _, c in ipairs(Grid.vertexCells(gx, gy)) do
            if walkable(sets, c[1], c[2], lvl) then
                return true
            end
        end

        return false, 'nofloor'
    elseif shape == 'ceiling' then
        if not walkable(sets, gx, gy, lvl) then
            return false, 'nofloor'
        end

        local n = 0

        for _, v in ipairs(Grid.cellCorners(gx, gy)) do
            if sets.pillars[v[1] .. ':' .. v[2] .. ':' .. lvl] then
                n = n + 1
            end
        end

        if n < (conf.MinPillars or 2) then
            return false, 'nopillar'
        end

        return true
    end

    for _, c in ipairs(Grid.edgeCells(gx, gy, dir)) do
        if walkable(sets, c[1], c[2], lvl) then
            return true
        end
    end

    return false, 'noconnect'
end

-- ctx = {
--   cfg       = Config.Build
--   occupied  = function(slot) → その場所に、(だれのでも)部品があるか
--   hasBase   = 自分の家があるか
--   count     = 自分の部品の数
--   sets      = Grid.Sets.build(自分の部品)
-- }
-- 戻り値: true、または false と理由('occupied' | 'firstfloor' | 'level' | 'limit' | 'noconnect' | 'nofloor' | 'nopillar')
function Grid.Rules.check(ctx, kind, gx, gy, dir, lvl)
    local conf = ctx.cfg
    local shape = Grid.shape(kind)
    lvl = lvl or 0

    for _, slot in ipairs(Grid.slots(kind, gx, gy, dir, lvl)) do
        if ctx.occupied(slot) then
            return false, 'occupied'
        end
    end

    if lvl < 0 or lvl >= (conf.MaxLevels or 3) or (shape == 'floor' and lvl ~= 0) then
        return false, 'level'
    end

    if not ctx.hasBase then
        if shape ~= 'floor' then
            return false, 'firstfloor'
        end

        return true
    end

    if ctx.count >= conf.MaxPieces then
        return false, 'limit'
    end

    if shape == 'floor' then
        local f = ctx.sets.floors

        -- 自分のマスが「見えないマス」(段ボールの床のマス。まだ本物の床は無い。本物の床があれば、場所の鍵で、すでに断っている)のときも、置ける
        if f[gx .. ':' .. gy] or f[(gx + 1) .. ':' .. gy] or f[(gx - 1) .. ':' .. gy] or f[gx .. ':' .. (gy + 1)] or f[gx .. ':' .. (gy - 1)] then
            return true
        end

        return false, 'noconnect'
    end

    return Grid.Rules.supported(ctx.sets, conf, kind, gx, gy, dir, lvl)
end

-- この部品を外したあと(sets = 外したあとの骨組み)、残りの部品の中に、支えを失う物があるか。pieces = 残りの部品の一覧
-- before = 外す前の骨組み(省略可)。渡すと、「外す前は支えられていて、外したあとに失う物」だけを数える
-- (規則を足す前に置いた部品が、新しい規則で支え不足でも、ほかの部品を外せなくならない)
function Grid.Rules.orphans(pieces, sets, conf, before)
    for _, p in ipairs(pieces) do
        local wasOk = before == nil or Grid.Rules.supported(before, conf or {}, p.kind, p.gx, p.gy, p.dir, p.lvl)

        if wasOk and not Grid.Rules.supported(sets, conf or {}, p.kind, p.gx, p.gy, p.dir, p.lvl) then
            return true
        end
    end

    return false
end

-- ---- 自由に置く物(壁材・内装)-------------------------------------------------------------------------------------------
-- 骨組み(床・天井・階段)のまわりの、決まった範囲(外側 env m)の中にだけ置ける。サーバー(本当の判定)とクライアント(見た目の確認)で、同じ処理を使う。
Grid.Free = {}

-- 骨組みの部品 1 つが「足場」になる範囲: 長方形の一覧({ x1, y1, x2, y2 })と、その歩ける面の階(1 階の床 = 0。天井は、上の階の床)。足場にならない部品(柱・壁・ドア)は nil
local function footprint(p, cell)
    local shape = Grid.shape(p.kind)
    local lvl = p.lvl or 0

    local function rect(gx, gy)
        return { gx * cell, gy * cell, (gx + 1) * cell, (gy + 1) * cell }
    end

    if shape == 'floor' then
        return { rect(p.gx, p.gy) }, lvl
    elseif shape == 'ceiling' then
        return { rect(p.gx, p.gy) }, lvl + 1
    end

    return nil
end

-- 点 (x, y, z) が、骨組み pieces(一覧。{ kind, gx, gy, dir, lvl })の足場の外側 env m 以内か。z0 = その家の地面の高さ。
-- anchors = 自由に置いた床(段ボールの床)の一覧({ x, y, z, r })。その中心から r m 以内も、足場に数える(格子の部品が無い、段ボールだけの家のため)。
-- 高さは、足場の面から、下に 1 m・上に 1 階ぶん + 1 m まで(物の原点が、底より上にあっても入るように、ゆるく見る)
function Grid.Free.near(pieces, x, y, z, z0, cell, env, anchors)
    local height = Grid.levelHeight()

    for _, p in ipairs(pieces) do
        local rects, level = footprint(p, cell)

        if rects then
            local surface = z0 + level * height

            if z >= surface - 1.0 and z <= surface + height + 1.0 then
                for _, r in ipairs(rects) do
                    if x >= r[1] - env and x <= r[3] + env and y >= r[2] - env and y <= r[4] + env then
                        return true
                    end
                end
            end
        end
    end

    for _, a in ipairs(anchors or {}) do
        local dx, dy = x - a.x, y - a.y

        if z >= a.z - 1.0 and z <= a.z + height + 1.0 and dx * dx + dy * dy <= (a.r or 2.2) ^ 2 then
            return true
        end
    end

    return false
end

-- 点に、いちばん近いふち(格子の線)の上の、いちばん近い点と、そのふちの向き(0 = x 方向に伸びる・1 = y 方向に伸びる)と、距離(m)
function Grid.Free.nearestLine(x, y, cell)
    local gx, gy, dir = Grid.nearestEdge(x, y, cell)

    if dir == 0 then
        return x, gy * cell, 0, abs(y - gy * cell)
    end

    return gx * cell, y, 1, abs(x - gx * cell)
end

-- 点 (x, y, z) の、reach m 以内(水平)に、同じ階の柱があるか。pieces = 骨組みの部品の一覧、z0 = 家の地面の高さ
function Grid.Free.pillarNear(pieces, x, y, z, z0, cell, reach)
    local height = Grid.levelHeight()

    for _, p in ipairs(pieces) do
        if Grid.shape(p.kind) == 'pillar' then
            local surface = z0 + (p.lvl or 0) * height

            if z >= surface - 1.0 and z <= surface + height + 1.0 then
                local dx, dy = x - p.gx * cell, y - p.gy * cell

                if dx * dx + dy * dy <= reach * reach then
                    return true
                end
            end
        end
    end

    return false
end

-- 拠点の大きさ(マスの数): 格子の床の数 + 自由に置いた床(段ボール)の枚数の半分(切り上げ。段ボール 2 枚 = 1 マス)
function Grid.Free.cells(gridFloors, freeFloors)
    return gridFloors + math.ceil((freeFloors or 0) / 2)
end

-- この壁材(def = Config.Build.Materials の 1 つ)を置くのに、柱が要るか。floorCount = 自分の拠点の大きさ(Grid.Free.cells)
function Grid.Free.needsPillar(def, floorCount, conf)
    if conf.WallsNeedPillars == false or def.noPillar then
        return false
    end

    return not (def.pillarless and floorCount <= (conf.PillarlessCells or 1))
end
