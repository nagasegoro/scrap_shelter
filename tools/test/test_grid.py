"""scrap_shelter の格子と、置いてよいかの規則(shared/grid.lua)と、部品の組み合わせ(config.lua の Config.Build.Pieces)を試験する。
物の寸法・原点は、実機の /scrap_show で測った値(doc/scrap_shelter.md 2.6〜2.9)。部品の組み合わせが、マスやふちを、すき間なく埋めるかを確かめる。
見た目・当たり判定は、ここでは確かめられない(実機で)。

使い方(lupa が入った Python で):
    python -X utf8 tools/test/test_grid.py <リソースのフォルダ>
"""
import math
import random
import sys
from pathlib import Path

from lupa import LuaRuntime

ROOT = Path(sys.argv[1]).resolve()
FAILS, COUNT = [], [0]


def ok(cond, msg):
    COUNT[0] += 1
    if not cond:
        FAILS.append(msg)
        print('NG:', msg)


lua = LuaRuntime(unpack_returned_tuples=True, encoding='utf-8')
g = lua.globals()
g.py_read = lambda rel: (ROOT / rel).read_text(encoding='utf-8')
lua.execute("""
function T_load(rel) local fn, err = load(py_read(rel), '@' .. rel) assert(fn, err) return fn() end
T_load('config.lua')
T_load('shared/grid.lua')
""")
Grid = lua.eval('Grid')
CFG = lua.eval('Config.Build')
CELL = CFG.Cell


def parts_of(kind):
    parts = CFG.Pieces[kind].parts
    return [parts[i] for i in range(1, len(parts) + 1)]


# 実機で測った、箱の最小・最大(原点から見た位置。m)。doc/scrap_shelter.md 2.7・2.8
BOX = {
    'prop_rub_cardpile_06': ((-1.23, -0.77, -0.01), (1.12, 0.71, 0.05)),
    'prop_fncwood_16a': ((-1.07, -0.15, -0.05), (1.09, 0.15, 2.08)),
    'prop_pallet_01a': ((-0.92, -0.78, 0.00), (0.92, 0.78, 0.26)),
    'prop_bs_map_door_01': ((-1.25, -0.09, -1.07), (0.00, 0.09, 1.23)),
    'prop_rub_planks_01': ((-0.10, -0.02, -1.13), (0.10, 0.02, 1.13)),
    'prop_cons_plank': ((-0.02, -0.05, -0.28), (0.02, 0.15, 2.14)),                 # 柱の細い板(原点は、板の幅の端・底の 0.28 m 下)
    'prop_rub_planks_03': ((-0.48, -0.02, -1.24), (0.48, 0.02, 1.24)),            # 扉の板(幅 0.96 の広い板)
    'prop_cardbordbox_04a': ((-0.48, -0.35, 0.00), (0.48, 0.35, 0.69)),            # 段ボール箱(壁・原点は中心・底)
}

# ---- 1. マスとふち --------------------------------------------------------------------------------------------------
ok(tuple(Grid.cellAt(0.0, 0.0, CELL)) == (0, 0), 'cellAt(0, 0)')
ok(tuple(Grid.cellAt(-0.01, 3.99, CELL)) == (-1, 1), 'cellAt: 負の座標は、手前のマス')
ok(tuple(Grid.cellCenter(2, -1, CELL)) == (5.0, -1.0), 'cellCenter')
ok(Grid.slot('floor', 1, 2, 0) == 'F:1:2' and Grid.slot('ceiling', 1, 2, 0) == 'C:1:2', '床・天井の鍵')
ok(Grid.slot('wall', 1, 2, 0) == Grid.slot('door', 1, 2, 0) == 'E:1:2:0' and Grid.slot('wall', 1, 2, 1) == 'E:1:2:1', '壁とドアは、同じふちの鍵(同じふちに両方は置けない)')

# いちばん近いふち: 点から、周りの 4 本の線への距離を実際に測って、最短かを確かめる
rnd = random.Random(7)
for _ in range(2000):
    x, y = rnd.uniform(-30, 30), rnd.uniform(-30, 30)
    gx, gy, d = Grid.nearestEdge(x, y, CELL)

    # 候補: 横の線(y = j*cell)・縦の線(x = i*cell)
    best = min(
        [(abs(y - round(y / CELL) * CELL), 0), (abs(x - round(x / CELL) * CELL), 1)],
        key=lambda t: t[0],
    )

    if d == 0:
        line_dist = abs(y - gy * CELL)
        within = gx * CELL <= x <= (gx + 1) * CELL
    else:
        line_dist = abs(x - gx * CELL)
        within = gy * CELL <= y <= (gy + 1) * CELL

    ok(within and abs(line_dist - best[0]) < 1e-6, f'最寄りのふち({x:.2f}, {y:.2f}) → ({gx}, {gy}, {d}): 線までの距離 {line_dist:.3f} / 最短 {best[0]:.3f}')

    if len(FAILS) > 5:          # 壊れていたら、大量に出さずに止める
        break

# ふちが接する 2 つのマス
c0 = [tuple(c[i] for i in (1, 2)) for c in [Grid.edgeCells(3, 4, 0)[i] for i in (1, 2)]]
c1 = [tuple(c[i] for i in (1, 2)) for c in [Grid.edgeCells(3, 4, 1)[i] for i in (1, 2)]]
ok(c0 == [(3, 4), (3, 3)], f'dir 0(南のふち)が接するマス: {c0}')
ok(c1 == [(3, 4), (2, 4)], f'dir 1(西のふち)が接するマス: {c1}')

# ---- 2. 部品の位置(世界の座標)-------------------------------------------------------------------------------------
def world_box(kind, gx, gy, dir_, part, z0=0.0, open_=False):
    """部品の物の箱を、世界の座標の範囲 (x0, x1, y0, y1, z0, z1)(向きが 90 度の倍数のとき)にする"""
    x, y, z, h = Grid.partWorld(lua.eval(f"{{ kind = '{kind}', gx = {gx}, gy = {gy}, dir = {dir_} }}"), part, z0, CELL, open_)
    mn, mx = BOX[part.model]
    corners = []
    r = math.radians(h)

    for cx in (mn[0], mx[0]):
        for cy in (mn[1], mx[1]):
            corners.append((x + cx * math.cos(r) - cy * math.sin(r), y + cx * math.sin(r) + cy * math.cos(r)))

    xs, ys = [c[0] for c in corners], [c[1] for c in corners]
    return min(xs), max(xs), min(ys), max(ys), z + mn[2], z + mx[2], h


for p in (*parts_of('floor'), *parts_of('wall'), *parts_of('ceiling'), *parts_of('door')):
    ok(p.model in BOX, f'試験に、この物の寸法がある: {p.model}')

# 床: パレット 2 枚で、マス (0, 0) = x 0..2, y 0..2 を覆う(x 方向は、パレットの幅 1.84 m。両わきに 8 cm のすき間 = 並べたパレットの溝)
boxes = [world_box('floor', 0, 0, 0, p) for p in parts_of('floor')]
ok(all(b[0] <= 0.1 and b[1] >= 1.9 for b in boxes), f'床: どのパレットも、x 方向にマスの幅のほぼ全部(両わき 10 cm 未満のすき間)を覆う: {[(round(b[0], 2), round(b[1], 2)) for b in boxes]}')
ok(min(b[2] for b in boxes) <= 0.01 and max(b[3] for b in boxes) >= 1.99, f'床: 2 枚で、y 方向にマス全体を覆う: {[(round(b[2], 2), round(b[3], 2)) for b in boxes]}')
ok(boxes[0][3] >= boxes[1][2], '床: 2 枚の間に、すき間が無い(重なる)')
floor_top = max(b[5] for b in boxes)
ok(floor_top < 0.2 and min(b[4] for b in boxes) >= -0.13, f'床: 地面に 12 cm 埋まり、面は地面の 0.2 m 未満(入口の段差が縁石ほど): 面 {floor_top:.3f}')
ok(all(parts_of('floor')[i].model == 'prop_pallet_01a' for i in (0, 1)), '床は、パレット')
# 隣のマスの床と、同じ高さで重ならない(ちらつき対策)
a = world_box('floor', 0, 0, 0, parts_of('floor')[0])
b = world_box('floor', 1, 0, 0, parts_of('floor')[0])
ok(abs(a[5] - b[5]) > 0.005, f'隣り合う床は、少し高さを変える(ちらつきを避ける): {a[5]:.3f} / {b[5]:.3f}')
ok(abs(world_box('floor', 0, 0, 0, parts_of('floor')[0])[5] - world_box('floor', 1, 1, 0, parts_of('floor')[0])[5]) < 1e-9, '(gx + gy) が同じ偶奇なら、同じ高さ')

# 壁: ふち (1, 2, dir 0) = y 4.0 の線、x 2.0..4.0 を覆う / dir 1 = x 2.0 の線、y 4.0..6.0
w = world_box('wall', 1, 2, 0, parts_of('wall')[0])
ok(w[0] <= 2.0 and w[1] >= 4.0 and abs((w[2] + w[3]) / 2 - 4.0) < 0.02, f'壁 dir 0: ふちの x 2..4 を覆い、y = 4 の線に立つ: x {w[0]:.2f}..{w[1]:.2f}, y 中心 {(w[2] + w[3]) / 2:.3f}')
w1 = world_box('wall', 1, 2, 1, parts_of('wall')[0])
ok(w1[2] <= 4.0 and w1[3] >= 6.0 and abs((w1[0] + w1[1]) / 2 - 2.0) < 0.02, f'壁 dir 1: ふちの y 4..6 を覆い、x = 2 の線に立つ: y {w1[2]:.2f}..{w1[3]:.2f}, x 中心 {(w1[0] + w1[1]) / 2:.3f}')
ok(abs(w[4] - 0.0) < 1e-9 and abs(w[5] - CFG.WallHeight) < 0.05, f'壁: 地面から立ち上がり、高さは WallHeight 付近: {w[4]:.2f}..{w[5]:.2f}')
ok(abs(w1[6] - 90.0) < 1e-9 and abs(w[6]) < 1e-9, '壁: dir 1 は 90 度回す')

# 天井: 壁の上に載る。2 枚で、マス全体の y を覆い、x は、マスの幅に近い(パレットの幅 1.84 のすき間が、両わきに 8 cm)
cb = [world_box('ceiling', 0, 0, 0, p) for p in parts_of('ceiling')]
ok(min(b[2] for b in cb) <= 0.0 and max(b[3] for b in cb) >= 2.0, f'天井: 2 枚で、y 方向にマス全体を覆う: {[(round(b[2], 2), round(b[3], 2)) for b in cb]}')
ok(all(2.0 - (b[1] - b[0]) < 0.2 for b in cb), '天井: x 方向のすき間は、20 cm 未満')
ok(min(b[4] for b in cb) < w[5] and all(b[4] >= w[5] - 0.1 and b[4] < w[5] + 0.05 for b in cb), f'天井: 壁の上端({w[5]:.2f})に、少し食い込んで載る(2 枚目は、1 枚目の上に重ねる): 下面 {[round(b[4], 2) for b in cb]}')
headroom = min(b[4] for b in cb) - floor_top
ok(headroom >= 1.85, f'室内の高さ(床の面 → 天井の下面)が、人の背(約 1.8 m)より高い: {headroom:.2f} m')

# ドア: 観音開き。扉の板 2 枚(幅 0.96)で、ふちの幅(2 m)のほぼ全部(1.92 m)を開ける。左は左端、右は右端が蝶番。開くと、左は時計回り・右は反時計回りに 90 度
dp = parts_of('door')
leaves = sorted([p for p in dp if p.hinge], key=lambda p: p.x)
ok(len(dp) == 2 and len(leaves) == 2 and all(p.model == 'prop_rub_planks_03' for p in leaves), 'ドア: 扉の板 2 枚だけ(どちらも蝶番で動く)')
left, right = leaves
ok(left.angle == -90.0 and right.angle == 90.0 and abs(left.pivot.x + 0.96) < 1e-9 and abs(right.pivot.x - 0.96) < 1e-9, '左の扉: 左端が軸・時計回り(-90)/ 右の扉: 右端が軸・反時計回り(+90)')
door_piece = lua.eval("{ kind = 'door', gx = 1, gy = 2, dir = 0 }")
cl = [world_box('door', 1, 2, 0, p) for p in leaves]
span = [min(b[0] for b in cl), max(b[1] for b in cl)]
ok(span[0] <= 2.05 and span[1] >= 3.95, f'扉(閉): 2 枚で、ふち(x 2..4)のほぼ全部(1.92 m)を覆う: {span[0]:.2f}..{span[1]:.2f}')
ok(abs(cl[0][1] - cl[1][0]) < 0.02, '扉(閉): 2 枚が、中央で、すき間なく合わさる')
ok(all(abs(b[5] - CFG.WallHeight) < 0.02 and b[4] < 0.0 for b in cl), f'扉: 地面に埋めて、高さは WallHeight: {[(round(b[4], 2), round(b[5], 2)) for b in cl]}')
ok(all(abs((b[2] + b[3]) / 2 - 4.0) < 0.05 for b in cl), '扉(閉): ふちの線(y = 4)の上に立つ')


def pivot_world(part, open_):
    x, y, z, h = Grid.partWorld(door_piece, part, 0.0, CELL, open_)
    r = math.radians(h)
    ox, oy = part.pivot.x - part.x, part.pivot.y - part.y           # 板の原点から見た、軸の位置
    return x + ox * math.cos(r) - oy * math.sin(r), y + ox * math.sin(r) + oy * math.cos(r)


op = [world_box('door', 1, 2, 0, p, open_=True) for p in leaves]
ok(abs(abs(op[0][6]) - 90.0) < 1e-9 and abs(op[1][6] - 90.0) < 1e-9, f'扉(開): 左は -90 度・右は +90 度 回る: {op[0][6]}, {op[1][6]}')
for name, part in (('左', left), ('右', right)):
    a_, b_ = pivot_world(part, False), pivot_world(part, True)
    ok(abs(a_[0] - b_[0]) < 1e-9 and abs(a_[1] - b_[1]) < 1e-9, f'{name}の扉: 開け閉めで、蝶番(軸)の世界の位置は動かない: {a_} / {b_}')
ok(all(b[3] - b[2] > 0.9 and b[1] - b[0] < 0.2 for b in op), f'扉(開): ふちの線に直角に出る(長さ 0.96 m): {[(round(b[0], 2), round(b[1], 2), round(b[2], 2), round(b[3], 2)) for b in op]}')
# 開き具合(0〜1): ドアがゆっくり回る途中の姿。0 = 閉・1 = 開(true / false と同じ)
for name, part in (('左', left), ('右', right)):
    w_cl, w_op = Grid.partWorld(door_piece, part, 0.0, CELL, False), Grid.partWorld(door_piece, part, 0.0, CELL, True)
    w0, w1 = Grid.partWorld(door_piece, part, 0.0, CELL, 0.0), Grid.partWorld(door_piece, part, 0.0, CELL, 1.0)
    ok(all(abs(a - b) < 1e-9 for a, b in zip(w_cl, w0)) and all(abs(a - b) < 1e-9 for a, b in zip(w_op, w1)), f'{name}の扉: 開き具合 0 / 1 は、閉 / 開(false / true)と同じ')
    wh = Grid.partWorld(door_piece, part, 0.0, CELL, 0.5)
    ok(abs(abs(wh[3] - w_cl[3]) - 45.0) < 1e-9, f'{name}の扉: 開き具合 0.5 は、向きが 45 度だけ回る: {wh[3] - w_cl[3]}')
    ok(abs(w_cl[2] - wh[2]) < 1e-9, f'{name}の扉: 回っても、高さは変わらない')
    ax, ay = None, None
    for k in (0.0, 0.25, 0.5, 0.75, 1.0):
        w = Grid.partWorld(door_piece, part, 0.0, CELL, k)
        r = math.radians(w[3])
        ox, oy = part.pivot.x - part.x, part.pivot.y - part.y
        px_, py_ = w[0] + ox * math.cos(r) - oy * math.sin(r), w[1] + ox * math.sin(r) + oy * math.cos(r)
        if ax is None:
            ax, ay = px_, py_
        ok(abs(px_ - ax) < 1e-9 and abs(py_ - ay) < 1e-9, f'{name}の扉: 開き具合 {k} でも、蝶番(軸)の世界の位置は動かない')
# 押して開けるドア: 人がいる側(doorSide の s)と反対へ開く = どちらからでも開く
for dr, gx, gy in ((0, 1, 2), (1, 2, 1)):
    pc = lua.eval(f"{{ kind = 'door', gx = {gx}, gy = {gy}, dir = {dr} }}")
    ax_, ay_, ah_ = Grid.anchor('door', gx, gy, dr, CELL)
    rr = math.radians(ah_)
    # 開く側(state 1)の向き = (sin h, -cos h)
    n_ = (math.sin(rr), -math.cos(rr))
    s_pos, t0 = Grid.doorSide(pc, CELL, ax_ + n_[0] * 0.5, ay_ + n_[1] * 0.5)
    s_neg, _ = Grid.doorSide(pc, CELL, ax_ - n_[0] * 0.5, ay_ - n_[1] * 0.5)
    ok(abs(s_pos - 0.5) < 1e-9 and abs(s_neg + 0.5) < 1e-9 and abs(t0) < 1e-9, f'ドア(dir {dr}): 開く側は s > 0・反対側は s < 0・ふちの中心は t = 0: {s_pos:.2f} / {s_neg:.2f} / {t0:.2f}')
    _, t1 = Grid.doorSide(pc, CELL, ax_ + math.cos(rr) * 0.7, ay_ + math.sin(rr) * 0.7)
    ok(abs(t1 - 0.7) < 1e-9, f'ドア(dir {dr}): ふちに沿ったずれが t: {t1:.2f}')
    for k, sign in ((1.0, 1), (-1.0, -1)):
        tips = []
        for part in parts_of('door'):
            if part.hinge:
                wx, wy, _, wh = Grid.partWorld(pc, part, 0.0, CELL, k)
                tips.append(Grid.doorSide(pc, CELL, wx, wy)[0])
        ok(tips and all(sign * s_ > -1e-6 for s_ in tips), f'ドア(dir {dr}): 開き具合 {k:+.0f} で、扉は、{"開く側(s > 0)" if sign > 0 else "反対側(s < 0)"}へ出る: {[round(s_, 2) for s_ in tips]}')
ok(abs(op[0][2] - op[1][2]) < 0.05 and abs(op[0][3] - op[1][3]) < 0.05, '扉(開): 左右とも、同じ側(ふちの線の手前)に開く')
ok(op[0][2] < 3.2 and op[1][2] < 3.2, f'扉(開): ふちの線(y = 4)から、y が小さい側へ 0.96 m 開く: 先端 {op[0][2]:.2f}')
ok(abs(op[0][0] + op[0][1]) / 2 < 2.2 and abs(op[1][0] + op[1][1]) / 2 > 3.8, '扉(開): 蝶番は、ふちの両端(x = 2 と 4)のまま')

# ---- 3. 置いてよいかの規則 ------------------------------------------------------------------------------------------
def ctx(occupied=(), has_base=True, count=0, floors=(), decks=(), pillars=()):
    occ = set(occupied)
    sets = lua.table_from({'floors': lua.table_from({k: True for k in floors}), 'decks': lua.table_from({k: True for k in decks}), 'pillars': lua.table_from({k: True for k in pillars})})
    return lua.eval("function(cfg, occ, hasBase, count, sets) return { cfg = cfg, occupied = function(s) return occ[s] == true end, hasBase = hasBase, count = count, sets = sets } end")(
        CFG, lua.table_from({s: True for s in occ}), has_base, count, sets)


def check(c, kind, gx, gy, dir_=0, lvl=0):
    r = Grid.Rules.check(c, kind, gx, gy, dir_, lvl)
    return r if isinstance(r, tuple) else (r, None)


mk = lua.eval("function(kind, gx, gy, dir, lvl) return { kind = kind, gx = gx, gy = gy, dir = dir, lvl = lvl } end")


def sets_of(floors=(), decks=(), pillars=()):
    return lua.table_from({'floors': lua.table_from({k: True for k in floors}), 'decks': lua.table_from({k: True for k in decks}), 'pillars': lua.table_from({k: True for k in pillars})})


def orphans(pieces, floors=(), decks=(), pillars=(), before=None):
    args = [lua.table_from(pieces), sets_of(floors, decks, pillars), CFG]
    if before is not None:
        args.append(sets_of(*before))
    return Grid.Rules.orphans(*args)


# 最初は床だけ
c = ctx(has_base=False)
ok(check(c, 'floor', 5, 5) == (True, None), '最初の床は、どこでも置ける')
ok(check(c, 'wall', 5, 5, 0) == (False, 'firstfloor'), '最初に壁は置けない')
ok(check(c, 'ceiling', 5, 5) == (False, 'firstfloor'), '最初に天井は置けない')
ok(check(c, 'door', 5, 5, 1) == (False, 'firstfloor'), '最初にドアは置けない')
ok(check(c, 'pillar', 5, 5) == (False, 'firstfloor'), '最初に柱は置けない')

c = ctx(occupied=['F:0:0'], floors=['0:0'], count=1)
ok(check(c, 'floor', 0, 0) == (False, 'occupied'), '同じマスに、床は 2 つ置けない')
ok(check(c, 'floor', 1, 0) == (True, None) and check(c, 'floor', -1, 0)[0] and check(c, 'floor', 0, 1)[0] and check(c, 'floor', 0, -1)[0], '床は、上下左右に、つなげて置ける')
ok(check(c, 'floor', 1, 1) == (False, 'noconnect'), '斜めには、つなげられない')
ok(check(c, 'floor', 3, 0) == (False, 'noconnect'), '離れた所には置けない')

# 柱: マスの角。足元に、床(1 階)・天井(上の階)が要る
cc = ctx(occupied=['F:0:0'], floors=['0:0'], count=1)
ok(all(check(cc, 'pillar', *v) == (True, None) for v in ((0, 0), (1, 0), (0, 1), (1, 1))), '柱: 床のマスの 4 つの角に立てられる')
ok(check(cc, 'pillar', 2, 2) == (False, 'nofloor') and check(cc, 'pillar', -1, 0) == (False, 'nofloor'), '柱: 床に接しない格子点には立てられない')
ok(check(ctx(occupied=['F:0:0', 'P:0:0:0'], floors=['0:0'], count=2), 'pillar', 0, 0) == (False, 'occupied'), '同じ角に、柱は 2 本立てられない')

# 天井(上の階の床): 床の上 + 角に柱が MinPillars 本以上
ok(CFG.MinPillars == 2, '天井に要る柱の数(既定 2)')
two = ctx(occupied=['F:0:0'], floors=['0:0'], pillars=['0:0:0', '1:1:0'], count=3)
ok(check(two, 'ceiling', 0, 0) == (True, None), '天井: 床の上で、角に柱が 2 本あれば置ける(向かい合う角でもよい)')
ok(check(ctx(floors=['0:0'], pillars=['0:0:0'], count=2), 'ceiling', 0, 0) == (False, 'nopillar'), '天井: 柱が 1 本では置けない')
ok(check(ctx(floors=['0:0'], pillars=['5:5:0', '6:6:0'], count=3), 'ceiling', 0, 0) == (False, 'nopillar'), '天井: ほかの場所の柱は、数えない')
ok(check(ctx(floors=['0:0'], pillars=['0:0:0', '1:0:0'], count=3), 'ceiling', 1, 0) == (False, 'nofloor'), '天井: 床の無いマスには置けない')
ok(check(ctx(occupied=['F:0:0', 'C:0:0'], floors=['0:0'], pillars=['0:0:0', '1:1:0'], count=4), 'ceiling', 0, 0) == (False, 'occupied'), '同じマスに、天井は 2 つ置けない')

# 壁・ドア: 床のマスのふち(どちら側のマスでも)
ok(all(check(c, 'wall', *e)[0] for e in ((0, 0, 0), (0, 0, 1), (0, 1, 0), (1, 0, 1))), '壁: 床のマスの 4 つのふちに置ける(南・西・北・東)')
ok(check(c, 'wall', 5, 5, 0) == (False, 'noconnect') and check(c, 'door', 0, 2, 0) == (False, 'noconnect'), '壁・ドア: 床に接しないふちには置けない')
c2 = ctx(occupied=['E:0:0:0', 'F:0:0'], floors=['0:0'], count=2)
ok(check(c2, 'door', 0, 0, 0) == (False, 'occupied') and check(c2, 'wall', 0, 0, 0) == (False, 'occupied'), '同じふちに、壁とドアは重ねられない')
ok(check(c2, 'wall', 0, 0, 1) == (True, None), '別のふちには置ける')

# 他人の部品: 場所は塞がるが、つなげる相手にはならない
c3 = ctx(occupied=['F:7:7'], floors=['0:0'], count=1)
ok(check(c3, 'floor', 7, 7) == (False, 'occupied') and check(c3, 'floor', 8, 7) == (False, 'noconnect'), '他人の床の隣には、つなげて置けない(自分の床にだけつながる)')

# 上限
full = ctx(occupied=['F:0:0'], floors=['0:0'], count=CFG.MaxPieces)
ok(check(full, 'floor', 1, 0) == (False, 'limit'), f'上限({CFG.MaxPieces} 個)に達したら置けない')
ok(check(ctx(occupied=['F:0:0'], floors=['0:0'], count=CFG.MaxPieces - 1), 'floor', 1, 0)[0], '上限の 1 つ手前は置ける')

# ---- 3b. 階 ---------------------------------------------------------------------------------------------------------
ok(CFG.MaxLevels == 3 and abs(CFG.LevelHeight - 2.4) < 1e-9, '最大 3 階・1 階ぶんの高さ 2.4 m')
ok(check(c, 'floor', 1, 0, 0, 1) == (False, 'level'), '床は、1 階だけ(上の階の床は、天井)')
ok(check(c, 'pillar', 0, 0, 0, 3) == (False, 'level') and check(c, 'pillar', 0, 0, 0, -1) == (False, 'level'), '階の範囲の外(3 階以上・負)は置けない')
up = ctx(occupied=['F:0:0', 'C:0:0'], floors=['0:0'], decks=['0:0:0'], pillars=['0:0:0', '1:1:0'], count=4)
ok(check(up, 'pillar', 0, 0, 0, 1) == (True, None) and check(up, 'pillar', 1, 1, 0, 1) == (True, None), '上の階の柱: 下の階の天井(上の階の床)の上に立てられる')
ok(check(up, 'pillar', 5, 5, 0, 1) == (False, 'nofloor'), '上の階の柱: 下の階の天井が無い所には立てられない')
ok(check(up, 'wall', 0, 0, 0, 1) == (True, None) and check(up, 'wall', 5, 5, 0, 1) == (False, 'noconnect'), '上の階の壁: 下の階の天井のふちにだけ置ける')
up2 = ctx(occupied=['F:0:0', 'C:0:0'], floors=['0:0'], decks=['0:0:0'], pillars=['0:0:1', '1:0:1'], count=6)
ok(check(up2, 'ceiling', 0, 0, 0, 1) == (True, None), '上の階の天井(屋根)も、上の階の床の上で、角に柱が 2 本あれば置ける')
ok(check(ctx(floors=['0:0'], decks=['0:0:0'], pillars=['0:0:0', '1:0:0'], count=6), 'ceiling', 0, 0, 0, 1) == (False, 'nopillar'), '上の階の天井: 上の階の柱が要る(下の階の柱は、数えない)')
ok(check(up2, 'ceiling', 0, 0, 0, 2) == (False, 'nofloor'), '2 階の天井(3 階の屋根): 1 階の天井(2 階の床)が無ければ置けない')
ok(Grid.slot('ceiling', 0, 0, 0, 0) == 'C:0:0' and Grid.slot('ceiling', 0, 0, 0, 1) == 'C:0:0:1' and Grid.slot('wall', 1, 2, 1, 0) == 'E:1:2:1' and Grid.slot('wall', 1, 2, 1, 2) == 'E:1:2:1:2', '場所の鍵: 1 階は、古い形のまま(保存済みの部品と同じ)・上の階は、階がつく')

# ---- 3d. 外したときに、支えを失う部品 ---------------------------------------------------------------------------------------
ok(orphans([mk('wall', 1, 0, 1, 0)], floors=['0:0', '1:0']) is False, '壁(床 2 枚の間のふち): 床が残っていれば、孤立しない')
ok(orphans([mk('wall', 1, 0, 1, 0)], floors=['0:0']) is False, '壁(2 枚の間のふち): 片方の床が残っていれば、孤立しない')
ok(orphans([mk('wall', 1, 0, 1, 0)]) is True, '壁: 両側の床が無くなれば、孤立する')
ok(orphans([mk('ceiling', 0, 0, 0, 0)], floors=['0:0'], pillars=['0:0:0', '1:0:0']) is False, '天井: 床と柱 2 本が残っていれば、孤立しない')
ok(orphans([mk('ceiling', 0, 0, 0, 0)], floors=['0:0'], pillars=['0:0:0']) is True, '天井: 柱が 1 本に減れば、孤立する(柱を外せない)')
ok(orphans([mk('ceiling', 0, 0, 0, 0)], floors=[], pillars=['0:0:0', '1:0:0']) is True, '天井: 下の床が無くなれば、孤立する')
ok(orphans([mk('pillar', 0, 0, 0, 1)], decks=[]) is True and orphans([mk('pillar', 0, 0, 0, 1)], decks=['0:0:0']) is False, '上の階の柱: 下の階の天井を外すと、孤立する')
ok(orphans([mk('floor', 1, 0, 0, 0)]) is False, '床どうしは、孤立の対象ではない')
# 規則を足す前に置いた部品(柱の無い天井)は、ほかの部品を外すのを邪魔しない
legacy = [mk('ceiling', 0, 0, 0, 0), mk('wall', 0, 0, 0, 0)]
ok(orphans(legacy, floors=['0:0']) is True, '(確認)柱の無い天井は、いまの規則では、支え不足')
ok(orphans(legacy, floors=['0:0'], before=(['0:0'], [], [])) is False, '外す前も支え不足だった物は、「孤立」と数えない(古い天井が、壁を外せなくしない)')
ok(orphans(legacy, floors=[], before=(['0:0'], [], [])) is True, 'ただし、外す前は支えられていた壁が、浮けば、孤立する')

# 建てられない円
zones = lua.table_from([lua.table_from({'x': 10.0, 'y': 10.0, 'radius': 5.0})])
ok(Grid.inForbidden(12.0, 12.0, zones) is True and Grid.inForbidden(20.0, 10.0, zones) is False and Grid.inForbidden(1.0, 1.0, lua.table_from([])) is False, '建てられない円の内外')

# ---- 3e. 骨組みの一覧 ---------------------------------------------------------------------------------------------------
lua.execute("Config.Build.Pieces.floor_test = { shape = 'floor', item = 'x', label = 'x', parts = {} }")
lst = lua.table_from([mk('floor', 0, 0, 0, 0), mk('floor_test', 1, 0, 0, 0), mk('ceiling', 0, 0, 0, 1), mk('pillar', 2, 3, 0, 1), mk('wall', 0, 0, 0, 0)])
sets = Grid.Sets.build(lst)
ok(sorted(sets['floors']) == ['0:0', '1:0'] and sorted(sets['decks']) == ['0:0:1'] and sorted(sets['pillars']) == ['2:3:1'], f'骨組みの一覧: 床(材質を問わず)・天井(階つき)・柱(階つき)だけ: {sorted(sets["floors"])} {sorted(sets["decks"])} {sorted(sets["pillars"])}')

# ---- 4. 材質の違い(種類)と形 ---------------------------------------------------------------------------------------
ok(all(Grid.shape(k) == s for k, s in (('floor', 'floor'), ('floor_test', 'floor'), ('wall', 'wall'), ('wall_card', 'wall'), ('ceiling', 'ceiling'), ('door', 'door'), ('pillar', 'pillar'), ('unknown', 'unknown'))), '種類 → 形(省略した種類は、名前と同じ)')
ok(Grid.slot('floor_test', 2, 3, 0) == Grid.slot('floor', 2, 3, 0) == 'F:2:3', '段ボールの床と、パレットの床は、同じ場所の鍵(同じマスに、どちらか 1 つ)')
ok(Grid.slot('wall_card', 2, 3, 1) == Grid.slot('wall', 2, 3, 1) == Grid.slot('door', 2, 3, 1) == 'E:2:3:1', '段ボールの壁・板の壁・ドアは、同じふちの鍵')
ok(Grid.isEdgeKind('wall_card') and not Grid.isEdgeKind('floor_test') and not Grid.isEdgeKind('pillar'), 'ふちに置くのは、壁(どの材質でも)')
ok(all(len(k) <= 12 for k in [kk for kk in CFG.Pieces]), '種類の名前は、データベースの列(12 文字)に収まる')
c = ctx(has_base=False)
ok(check(c, 'floor_test', 5, 5) == (True, None) and check(c, 'wall_card', 5, 5, 0) == (False, 'firstfloor'), '最初は、どの材質でも、床だけ')
c = ctx(occupied=['F:0:0'], floors=['0:0'], count=1)
ok(check(c, 'floor_test', 0, 0) == (False, 'occupied') and check(c, 'floor', 0, 0) == (False, 'occupied'), '同じマスに、材質違いの床は、重ねられない')
ok(check(c, 'floor_test', 1, 0) == (True, None) and check(c, 'wall_card', 0, 0, 1) == (True, None), 'どの材質の床にも、つなげて置ける・壁は床のふちに置ける')
ok(check(c, 'wall_card', 5, 5, 0) == (False, 'noconnect') and check(c, 'floor_test', 2, 2) == (False, 'noconnect'), '材質が違っても、つながっていなければ置けない')
c2 = ctx(occupied=['E:0:0:0', 'F:0:0'], floors=['0:0'], count=2)
ok(check(c2, 'wall_card', 0, 0, 0) == (False, 'occupied') and check(c2, 'door', 0, 0, 0) == (False, 'occupied'), '同じふちに、材質違いの壁やドアは重ねられない')
ok(orphans([mk('wall_card', 1, 0, 1, 0)]) is True and orphans([mk('wall_card', 1, 0, 1, 0)], floors=['0:0']) is False, '段ボールの壁も、床を失うと孤立する(支えの判定)')


# 段ボール箱の壁: 横 2 つ x 縦 3 段。ふちの幅をほぼ覆い、壁の高さに届く
for dir_, line_axis in ((0, 'y'), (1, 'x')):
    wc = [world_box('wall_card', 1, 2, dir_, p) for p in parts_of('wall_card')]
    ok(len(wc) == 6, '段ボールの壁: 箱 6 つ')
    ok(all(abs(b[4] - round(b[4] / 0.69) * 0.69) < 0.02 for b in wc) and len({round(b[4], 2) for b in wc}) == 3, f'段ボールの壁: 3 段に積む: {sorted({round(b[4], 2) for b in wc})}')
    top = max(b[5] for b in wc)
    ok(abs(top - CFG.WallHeight) < 0.06 and min(b[4] for b in wc) >= -0.001, f'段ボールの壁(dir {dir_}): 地面から壁の高さ(2.1 m)近くまで: 上端 {top:.3f}')
    if dir_ == 0:
        ok(min(b[0] for b in wc) <= 2.1 and max(b[1] for b in wc) >= 3.9, f'段ボールの壁 dir 0: ふち x 2..4 のほぼ全部を覆う: {min(b[0] for b in wc):.2f}..{max(b[1] for b in wc):.2f}')
        ok(abs((min(b[2] for b in wc) + max(b[3] for b in wc)) / 2 - 4.0) < 0.01, '段ボールの壁 dir 0: ふちの線(y = 4)の上に立つ')
    else:
        ok(min(b[2] for b in wc) <= 4.1 and max(b[3] for b in wc) >= 5.9, f'段ボールの壁 dir 1: ふち y 4..6 のほぼ全部を覆う: {min(b[2] for b in wc):.2f}..{max(b[3] for b in wc):.2f}')
        ok(abs((min(b[0] for b in wc) + max(b[1] for b in wc)) / 2 - 2.0) < 0.01, '段ボールの壁 dir 1: ふちの線(x = 2)の上に立つ')
ok(abs(parts_of('wall_card')[0].jz - 0.006) < 1e-9, '壁どうしが重なる所のちらつき避け(jz)がある')
za = Grid.partWorld(lua.eval("{ kind = 'wall_card', gx = 0, gy = 0, dir = 0 }"), parts_of('wall_card')[0], 0.0, CELL, False)[2]
zb = Grid.partWorld(lua.eval("{ kind = 'wall_card', gx = 1, gy = 0, dir = 0 }"), parts_of('wall_card')[0], 0.0, CELL, False)[2]
ok(abs(zb - za - 0.006) < 1e-9, '隣り合う段ボールの壁は、箱の高さを少しずらす(角の重なりのちらつきを避ける)')

# ---- 5. 柱・上の階の形 -----------------------------------------------------------------------------------------
LH = CFG.LevelHeight

# 天井(上の階の床): 上面が LevelHeight(2.4 m)= 上の階の歩ける面。2 階の天井は、その LevelHeight ぶん上
deck0 = [world_box('ceiling', 0, 0, 0, p) for p in parts_of('ceiling')]
ok(abs(max(b[5] for b in deck0) - LH) < 0.011, f'天井(1 階): 上面が LevelHeight({LH} m)= 上の階の床の面: {max(b[5] for b in deck0):.3f}')
deck1 = [world_box('ceiling', 0, 0, 0, p, z0=0.0) for p in parts_of('ceiling')]
lvl1 = lua.eval("{ kind = 'ceiling', gx = 0, gy = 0, dir = 0, lvl = 1 }")
z_l0 = Grid.partWorld(lua.eval("{ kind = 'ceiling', gx = 0, gy = 0, dir = 0, lvl = 0 }"), parts_of('ceiling')[0], 5.0, CELL, False)[2]
z_l1 = Grid.partWorld(lvl1, parts_of('ceiling')[0], 5.0, CELL, False)[2]
ok(abs((z_l1 - z_l0) - LH) < 1e-9, f'階が 1 つ上がると、部品は LevelHeight({LH} m)だけ高くなる(z0 = 5.0 の家): {z_l1 - z_l0:.3f}')
pw0 = Grid.partWorld(lua.eval("{ kind = 'wall', gx = 0, gy = 0, dir = 0, lvl = 0 }"), parts_of('wall')[0], 0.0, CELL, False)
pw1 = Grid.partWorld(lua.eval("{ kind = 'wall', gx = 0, gy = 0, dir = 0, lvl = 1 }"), parts_of('wall')[0], 0.0, CELL, False)
ok(abs(pw0[0] - pw1[0]) < 1e-9 and abs(pw0[1] - pw1[1]) < 1e-9 and abs(pw1[2] - pw0[2] - LH) < 1e-9, '上の階の壁: 位置(x, y)は同じで、高さだけ LevelHeight 上がる')
room = min(b[4] for b in deck0) - floor_top
ok(room >= 1.85, f'1 階の室内の高さ(床の面 → 天井の下面): {room:.2f} m')
wall_top = max(world_box('wall', 0, 0, 0, p)[5] for p in parts_of('wall'))
ok(min(b[4] for b in deck0) <= wall_top, '天井(上の階の床)は、壁の上端に、すき間なく載る(下面が壁の上端以下)')

# 柱: 4 枚の細い板で、一辺 0.2 m ほどの四角い柱。格子点(gx * 2, gy * 2)に立つ
pil = [world_box('pillar', 1, 2, 0, p) for p in parts_of('pillar')]
ok(len(pil) == 4, '柱: 細い板 4 枚')
px, py = 1 * CELL, 2 * CELL
ok(min(b[0] for b in pil) >= px - 0.2 and max(b[1] for b in pil) <= px + 0.2 and min(b[2] for b in pil) >= py - 0.2 and max(b[3] for b in pil) <= py + 0.2, f'柱: 格子点({px}, {py})のまわり 0.2 m 以内に収まる: x {min(b[0] for b in pil):.2f}..{max(b[1] for b in pil):.2f}, y {min(b[2] for b in pil):.2f}..{max(b[3] for b in pil):.2f}')
ok(max(b[1] for b in pil) - min(b[0] for b in pil) > 0.15 and max(b[3] for b in pil) - min(b[2] for b in pil) > 0.15, '柱: 太さが、一辺 15 cm 以上(細すぎない)')
ok(abs(max(b[5] for b in pil) - 2.14) < 0.02 and min(b[4] for b in pil) < 0.0, f'柱: 地面に埋まり、高さは天井の下面(約 2.14 m): {min(b[4] for b in pil):.2f}..{max(b[5] for b in pil):.2f}')
ok(max(b[5] for b in pil) >= min(b[4] for b in deck0) - 0.01, '柱の上端は、天井(上の階の床)の下面に届く')

# ---- 自由に置く物(Grid.Free)------------------------------------------------------------------------------------------------------
H = CFG.LevelHeight


def pl(*rows):
    return lua.eval('{' + ', '.join("{ kind = '%s', gx = %d, gy = %d, dir = %d, lvl = %d }" % r for r in rows) + '}')


def near(pieces, x, y, z, z0=0.0, env=1.5):
    return Grid.Free.near(pieces, x, y, z, z0, CELL, env)


one = pl(('floor', 0, 0, 0, 0))                           # 床 1 枚: x 0〜2・y 0〜2・面の高さ 0
ok(near(one, 1.0, 1.0, 0.0) and near(one, 1.0, 1.0, 1.0), '床の上は、近い')
ok(near(one, 3.49, 1.0, 0.0) and near(one, -1.49, 1.0, 0.0) and near(one, 1.0, 3.49, 0.0) and near(one, 1.0, -1.49, 0.0), '床の外側 1.49 m は、近い(四方)')
ok(not near(one, 3.51, 1.0, 0.0) and not near(one, -1.51, 1.0, 0.0) and not near(one, 1.0, 3.51, 0.0) and not near(one, 1.0, -1.51, 0.0), '床の外側 1.51 m は、遠い(四方)')
ok(near(one, 3.49, 3.49, 0.0) and not near(one, 3.6, 3.6, 0.0), '角の外側は、長方形(四角)で見る')
ok(near(one, 1.0, 1.0, -1.0) and not near(one, 1.0, 1.0, -1.01), '足場の面より 1 m 下までは、近い')
ok(near(one, 1.0, 1.0, H + 1.0) and not near(one, 1.0, 1.0, H + 1.01), '足場の面より 1 階ぶん + 1 m 上までは、近い')
ok(near(one, 1.0, 1.0, 5.0, z0=3.0) and not near(one, 1.0, 1.0, 5.0, z0=0.0), '家の地面の高さ(z0)から測る')
ok(near(one, 3.0, 1.0, 0.0, env=1.0) and not near(one, 3.1, 1.0, 0.0, env=1.0), '外側の距離は、引数(Envelope)で変わる')
ok(not near(lua.eval('{}'), 1.0, 1.0, 0.0), '骨組みが無ければ、どこも遠い')
ok(not near(pl(('pillar', 0, 0, 0, 0), ('wall', 0, 0, 0, 0), ('door', 0, 0, 1, 0)), 1.0, 1.0, 0.0), '柱・壁・ドアは、足場にならない')
ok(near(pl(('floor', 5, 5, 0, 0), ('floor', 0, 0, 0, 0)), 1.0, 1.0, 0.0), '何枚かあるうち、どれかに近ければよい')

deck = pl(('floor', 0, 0, 0, 0), ('ceiling', 0, 0, 0, 0))   # 天井 = 上の階の床: 面の高さ 2.4
ok(near(deck, 1.0, 1.0, 2.4) and near(deck, 1.0, 1.0, 2.4 + 1.0) and near(pl(('ceiling', 0, 0, 0, 0)), 1.0, 1.0, 2.4), '天井(上の階の床)の上にも置ける')
ok(near(pl(('ceiling', 0, 0, 0, 0)), 1.0, 1.0, 2.4 - 1.0) and not near(pl(('ceiling', 0, 0, 0, 0)), 1.0, 1.0, 2.4 - 1.01), '天井の面は、(lvl + 1)階ぶん上')
ok(near(pl(('ceiling', 0, 0, 0, 1)), 1.0, 1.0, 4.8) and not near(pl(('ceiling', 0, 0, 0, 1)), 1.0, 1.0, 2.4), '2 階の天井は、3 階の床の高さ')

anc = lua.eval("{ { x = 10.0, y = 10.0, z = 0.0, r = 2.2 } }")
ok(Grid.Free.near(lua.eval('{}'), 11.5, 10.0, 0.0, 0.0, CELL, 1.5, anc) and not Grid.Free.near(lua.eval('{}'), 12.5, 10.0, 0.0, 0.0, CELL, 1.5, anc), '足場(自由に置いた床)の中心から 2.2 m 以内は、近い(格子の部品が無くても)')
ok(Grid.Free.near(lua.eval('{}'), 10.0, 10.0, 3.0, 0.0, CELL, 1.5, anc) and not Grid.Free.near(lua.eval('{}'), 10.0, 10.0, 5.0, 0.0, CELL, 1.5, anc), '足場(自由に置いた床)の高さからも、下に 1 m・上に 1 階ぶん + 1 m まで')
ok(not Grid.Free.near(lua.eval('{}'), 10.0, 10.0, 0.0, 0.0, CELL, 1.5), '足場の指定が無ければ、骨組みの無い所は、遠い')
lx, ly, d, dist = Grid.Free.nearestLine(0.2, 1.0, CELL)
ok((lx, ly, d) == (0.0, 1.0, 1) and abs(dist - 0.2) < 1e-9, f'nearestLine: x = 0 の線(y 方向に伸びる): {(lx, ly, d, dist)}')
lx, ly, d, dist = Grid.Free.nearestLine(1.0, 0.3, CELL)
ok((lx, ly, d) == (1.0, 0.0, 0) and abs(dist - 0.3) < 1e-9, f'nearestLine: y = 0 の線(x 方向に伸びる): {(lx, ly, d, dist)}')
lx, ly, d, dist = Grid.Free.nearestLine(3.9, 2.2, CELL)
ok(((lx, ly, d) == (4.0, 2.2, 1) and abs(dist - 0.1) < 1e-9), f'nearestLine: x = 4 の線: {(lx, ly, d, dist)}')
lx, ly, d, dist = Grid.Free.nearestLine(-0.3, -1.9, CELL)
ok(((lx, ly, d) == (-0.3, -2.0, 0) and abs(dist - 0.1) < 1e-9), f'nearestLine: 負の座標(y = -2 の線): {(lx, ly, d, dist)}')

# ---- 柱の規則・段ボールの床と天井(自由配置)-------------------------------------------------------------------------------------------
def sets_of(*rows):
    return Grid.Sets.build(pl(*rows))


one = sets_of(('floor', 0, 0, 0, 0))
two = sets_of(('floor', 0, 0, 0, 0), ('floor', 1, 0, 0, 0))
ok(one.floorCount == 1 and two.floorCount == 2 and sets_of().floorCount == 0, 'floorCount: 床の数')
ok(sets_of(('floor', 0, 0, 0, 0), ('floor_test', 0, 0, 0, 0)).floorCount == 1, '同じマスの床は、1 枚と数える')
ok('ceiling_card' not in list(CFG.Pieces.keys()) and 'floor_card' not in list(CFG.Pieces.keys()), '段ボールの床・天井は、格子の部品ではない(自由に置く物)')
ok(Grid.Free.cells(1, 0) == 1 and Grid.Free.cells(0, 1) == 1 and Grid.Free.cells(0, 2) == 1 and Grid.Free.cells(0, 3) == 2 and Grid.Free.cells(1, 2) == 2, '拠点の大きさ(マス): 格子の床 + 自由に置いた床の半分(切り上げ。段ボール 2 枚 = 1 マス)')
ok(all(len(k) <= 12 for k in list(CFG.Materials.keys())), '壁材の種類の名前は、12 文字以内')

# 「見えないマス」(自由に置いた段ボールの床のマス): 床があるものとして、柱・天井・床のつながりに使う。床の数には数えない
def sup(sets, kind, gx, gy, dir_=0, lvl=0):
    r = Grid.Rules.supported(sets, CFG, kind, gx, gy, dir_, lvl)
    return tuple(r) if not isinstance(r, bool) else (r,)


virt = lua.eval("{ { gx = 0, gy = 0 } }")
vs = Grid.Sets.build(lua.eval('{}'), virt)
ok(vs.floors['0:0'] is True and vs.floorCount == 0, '見えないマスは、床の一覧に入る・床の数(floorCount)には数えない')
ok(sup(vs, 'pillar', 0, 0) == (True,) and sup(vs, 'pillar', 1, 1) == (True,) and sup(vs, 'pillar', 1, 0) == (True,), '見えないマス (0, 0) の 4 つの角のどこにも、柱を立てられる')
ok(sup(vs, 'pillar', 3, 3) == (False, 'nofloor'), '見えないマスから離れた角には、柱は立てられない')
vc = ctx(has_base=True, floors=['0:0'])           # (Sets.build に、見えないマスを渡すと、床の一覧には、こうなる)
ok(check(vc, 'pillar', 0, 0) == (True, None) and check(vc, 'floor', 0, 0) == (True, None) and check(vc, 'floor', 1, 0) == (True, None), '見えないマスの上に、柱・床(そのマス自身)を置ける・となりのマスの床も、つなげて置ける')
ok(check(vc, 'floor', 4, 4) == (False, 'noconnect'), '離れたマスの床は、つながらない')
vc2 = ctx(has_base=True, floors=['0:0'], pillars=['0:0:0', '1:0:0'])
ok(check(vc2, 'ceiling', 0, 0) == (True, None), '見えないマスの上にも、柱 2 本で、天井(パレット)を置ける')
ok(sup(Grid.Sets.build(pl(('pillar', 0, 0, 0, 0)), lua.eval('{}')), 'pillar', 0, 0) == (False, 'nofloor'), '(見えないマスが無ければ、柱は立てられない)')

pw = pl(('pillar', 0, 0, 0, 0), ('pillar', 3, 3, 0, 1))
PR = 2.2
ok(Grid.Free.pillarNear(pw, 1.0, 1.0, 0.0, 0.0, CELL, PR), '柱(0, 0)から 1.4 m: 近い')
ok(Grid.Free.pillarNear(pw, 2.19, 0.0, 0.0, 0.0, CELL, PR) and not Grid.Free.pillarNear(pw, 2.21, 0.0, 0.0, 0.0, CELL, PR), '2.2 m の境目')
ok(not Grid.Free.pillarNear(pw, 1.0, 1.0, 0.0, 0.0, CELL, 1.0), '距離は、引数(PillarReach)で変わる')
ok(Grid.Free.pillarNear(pw, 6.5, 6.5, 2.4 + 0.15, 0.0, CELL, PR) and not Grid.Free.pillarNear(pw, 6.5, 6.5, 0.15, 0.0, CELL, PR), '階が違う柱は、数えない(2 階の柱(3, 3)は、2 階の高さでだけ)')
ok(not Grid.Free.pillarNear(pl(('floor', 0, 0, 0, 0), ('wall', 0, 0, 0, 0)), 1.0, 1.0, 0.0, 0.0, CELL, PR), '柱でない部品は、柱ではない')

M = CFG.Materials
ok(Grid.Free.needsPillar(M.card, 1, CFG) is False, '段ボールの壁: 1 マスの拠点では、柱が要らない')
ok(Grid.Free.needsPillar(M.card, 2, CFG) is True, '段ボールの壁: 2 マスの拠点では、柱が要る')
ok(Grid.Free.needsPillar(M.board, 1, CFG) is True and Grid.Free.needsPillar(M.tin, 1, CFG) is True, '木・金属の壁は、いつも柱が要る')
ok(Grid.Free.needsPillar(M.board, 1, lua.eval('{ WallsNeedPillars = false }')) is False, 'WallsNeedPillars = false なら、柱の規則を使わない')
ok(Grid.Free.needsPillar(M.card, 3, lua.eval('{ PillarlessCells = 4 }')) is False, 'PillarlessCells で、柱が要らない大きさを変えられる')

# 強度(tier)は、段ボール < 木 < 金属
ok(M.card.tier < M.board.tier < M.tin.tier and M.card.hp < M.board.hp < M.tin.hp, f'強度: 段ボール({M.card.tier}・{M.card.hp}) < 木({M.board.tier}・{M.board.hp}) < 金属({M.tin.tier}・{M.tin.hp})')
ok(CFG.Materials.cardfloor.tier < CFG.Pieces.floor.tier and CFG.Materials.cardroof.tier < CFG.Pieces.ceiling.tier, '床・天井も、段ボールは、木より弱い')
for name, mat in ((k, M[k]) for k in ('card', 'board', 'tin')):
    vs = mat.variants
    ok(len(vs) >= 3 and len({vs[i].model for i in range(1, len(vs) + 1)}) == len(vs), f'[{name}] 見た目が 3 つ以上あり、重ならない: {len(vs)}')
    ok(len(name) <= 12 and mat.item and mat.label and mat.group, f'[{name}] 種類の名前は 12 文字以内・item / label / group がある')
piece_kinds, mat_kinds = list(CFG.Pieces.keys()), list(M.keys())
items = {M[k].item for k in mat_kinds} | {CFG.Pieces[k].item for k in piece_kinds}
ok(len(items) == len(mat_kinds) + len(piece_kinds) - 2, f'アイテムの名前は、壁(板・段ボール)が、格子の壁と同じアイテムを使う以外は、重ならない: {len(items)}')

print(f'{COUNT[0] - len(FAILS)} OK / {len(FAILS)} NG')
sys.exit(1 if FAILS else 0)
