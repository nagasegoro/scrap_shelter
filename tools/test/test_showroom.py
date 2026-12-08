"""scrap_shelter の展示場(client/showroom.lua)の、並べ方の計算を、ゲームの関数の偽物(モック)で試験する。
物の寸法は、実機の /scrap_modelcheck の結果(2026-12-06)をそのまま使う。
確かめること: 物が重ならない(どの向きでも)/ 向きは自分と同じ / 列が幅を超えない / 片付け(もう一度・リソース停止)/ 無い物・読めない物でも落ちない / 報告の行。
ゲームの見た目・当たり判定・原点の位置は、ここでは確かめられない(実機で)。

使い方(lupa が入った Python で):
    python -X utf8 tools/test/test_showroom.py <リソースのフォルダ>
"""
import json
import math
import re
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


LOCALE_EN = json.loads((ROOT / 'locales' / 'en.json').read_text(encoding='utf-8'))
SRC = (ROOT / 'client' / 'showroom.lua').read_text(encoding='utf-8')

# 実機の /scrap_modelcheck の結果(幅 x 奥行き)。箱の最小・最大は、原点が中心にないものも混ぜる(原点のずれの計算を確かめるため)
DIMS = {
    'prop_fncwood_07a': (1.95, 0.09, 1.92), 'prop_fncwood_16a': (2.15, 0.28, 2.12), 'prop_fncwood_01a': (1.86, 0.12, 1.58),
    'prop_fncwood_01c': (1.97, 0.12, 1.58), 'prop_fncwood_01b': (3.68, 0.12, 1.58), 'prop_fncwood_04a': (1.48, 0.07, 1.35),
    'prop_fncwood_11a': (1.56, 0.09, 1.08), 'prop_bs_map_door_01': (1.25, 0.18, 2.30), 'prop_pallet_01a': (1.85, 1.55, 0.26),
    'prop_pallet_02a': (1.85, 1.55, 0.26), 'prop_cons_plank': (0.03, 0.20, 2.42), 'prop_boxpile_07d': (2.98, 1.57, 1.55),
    'prop_cardbordbox_05a': (0.67, 0.87, 0.47),
}
# 原点のずれ(箱の中心 - 原点)。0 でないものを混ぜる
SHIFT = {'prop_bs_map_door_01': (0.625, 0.0), 'prop_pallet_01a': (0.3, -0.2), 'prop_fncwood_01b': (-1.0, 0.05)}

PRELUDE = r'''
OBJ, NEXT, NOTIFIED, SERVER_EVENTS, HANDLERS, NET, THREADS = {}, 0, {}, {}, {}, {}, 0
PLAYER = { x = 100.0, y = 200.0, z = 30.0 }
HEADING = 0.0
MODELS = {}
UNLOADABLE = {}
PRINTED = {}

cache = { ped = 1 }
function print(...) local t = {} for i = 1, select('#', ...) do t[#t + 1] = tostring((select(i, ...))) end PRINTED[#PRINTED + 1] = table.concat(t, '\t') end
function locale(k, ...) local s = LOCALE_EN[k] if not s then return k end if select('#', ...) > 0 then return s:format(...) end return s end
function joaat(s) return s end
lib = {
    requestModel = function(h) if UNLOADABLE[h] then error('timeout') end return h end,
    notify = function(d) NOTIFIED[#NOTIFIED + 1] = d end,
}
function IsModelInCdimage(h) return MODELS[h] ~= nil end
function GetModelDimensions(h) local m = MODELS[h] return m.min, m.max end
function GetEntityCoords(e) if e == 1 then return PLAYER end local o = OBJ[e] return { x = o.x, y = o.y, z = o.z } end
function GetEntityHeading() return HEADING end
function CreateObjectNoOffset(hash, x, y, z) NEXT = NEXT + 1 OBJ[NEXT] = { hash = hash, x = x, y = y, z = z } return NEXT end
function SetEntityHeading(e, h) OBJ[e].heading = h end
function PlaceObjectOnGroundProperly(e) OBJ[e].z = OBJ[e].z - 1.0 end
function FreezeEntityPosition(e, f) OBJ[e].frozen = f end
function SetEntityCollision(e, a, b) OBJ[e].collision = a end
function SetModelAsNoLongerNeeded() end
function DoesEntityExist(e) return OBJ[e] ~= nil end
function DeleteEntity(e) OBJ[e] = nil end
function RegisterNetEvent(n, cb) NET[n] = cb end
function AddEventHandler(n, cb) HANDLERS[n] = cb end
function TriggerServerEvent(n, ...) SERVER_EVENTS[#SERVER_EVENTS + 1] = { n, ... } end
function GetCurrentResourceName() return 'scrap_shelter' end
function CreateThread(fn) THREADS = THREADS + 1 end     -- 描画のループは回さない(ゲームの関数だけで、計算は無い)
function Wait() end
'''


def fresh(heading=0.0, unloadable=()):
    lua = LuaRuntime(unpack_returned_tuples=True, encoding='utf-8')
    g = lua.globals()
    g.LOCALE_EN = lua.table_from(LOCALE_EN)
    lua.execute(PRELUDE)
    for name, (w, d, h) in DIMS.items():
        sx, sy = SHIFT.get(name, (0.0, 0.0))
        # 箱: x は [sx - w/2, sx + w/2]、y は [sy - d/2, sy + d/2]、z は 0〜h(底が原点)
        lua.execute(f"MODELS['{name}'] = {{ min = {{ x = {sx - w / 2}, y = {sy - d / 2}, z = 0.0 }}, max = {{ x = {sx + w / 2}, y = {sy + d / 2}, z = {h} }} }}")
    for name in unloadable:
        lua.execute(f"UNLOADABLE['{name}'] = true")
    lua.execute(f'HEADING = {heading}')
    lua.execute(SRC)
    return lua


def objects(lua):
    """出ている物を、[{name, ox, oy, heading}] にする"""
    out = []
    n = int(lua.eval('NEXT'))
    for i in range(1, n + 1):
        o = lua.eval(f'OBJ[{i}]')
        if o is not None:
            out.append({'name': o.hash, 'x': o.x, 'y': o.y, 'z': o.z, 'heading': o.heading, 'frozen': o.frozen, 'collision': o.collision})
    return out


def world_box(o, h_deg):
    """物の箱を、自分の向き(右 R・前 F)の座標に直す: (R の範囲, F の範囲)"""
    rad = math.radians(h_deg)
    rx, ry = math.cos(rad), math.sin(rad)
    fx, fy = -math.sin(rad), math.cos(rad)
    w, d, _ = DIMS[o['name']]
    sx, sy = SHIFT.get(o['name'], (0.0, 0.0))
    # 原点の (R, F) 座標 + 箱の中心のずれ ± 半分の大きさ
    r0 = (o['x'] - 100.0) * rx + (o['y'] - 200.0) * ry
    f0 = (o['x'] - 100.0) * fx + (o['y'] - 200.0) * fy
    return (r0 + sx - w / 2, r0 + sx + w / 2), (f0 + sy - d / 2, f0 + sy + d / 2)


def overlap(a, b, gap=0.0):
    return a[0] < b[1] + gap and b[0] < a[1] + gap


pieces = re.search(r"pieces = \{(.*?)\n    \},", SRC, re.S).group(1)
PIECE_NAMES = re.findall(r"'([^']+)'", pieces)
ok(set(PIECE_NAMES) == set(DIMS), f'試験に使う物と、展示場の pieces の一覧が同じ: {set(PIECE_NAMES) ^ set(DIMS)}')

for heading in (0.0, 90.0, 37.0, 180.0, 270.0):
    lua = fresh(heading)
    lua.execute("NET['scrap_shelter:client:show']('pieces')")
    objs = objects(lua)
    ok(len(objs) == len(PIECE_NAMES), f'[向き {heading}] 全部出る: {len(objs)}')
    ok(all(abs(o['heading'] - heading) < 1e-9 for o in objs), f'[向き {heading}] 物の向きは、自分と同じ')
    ok(all(o['frozen'] is True and o['collision'] is True for o in objs), f'[向き {heading}] 固定して、当たり判定あり')

    boxes = [world_box(o, heading) for o in objs]
    bad = [(objs[i]['name'], objs[j]['name']) for i in range(len(objs)) for j in range(i + 1, len(objs))
           if overlap(boxes[i][0], boxes[j][0]) and overlap(boxes[i][1], boxes[j][1])]
    ok(not bad, f'[向き {heading}] 物どうしが重ならない: {bad}')

    # 列の幅(右方向)が、28 m を超えない。最初の列は、自分の前 4 m から
    rmin = min(b[0][0] for b in boxes)
    rmax = max(b[0][1] for b in boxes)
    fmin = min(b[1][0] for b in boxes)
    ok(rmin >= -14.0 - 1e-6 and rmax <= 14.0 + 1e-6, f'[向き {heading}] 列が 28 m に収まる: {rmin:.2f}..{rmax:.2f}')
    ok(fmin >= 4.0 - 1e-6, f'[向き {heading}] 自分の前 4 m より手前には置かない: {fmin:.2f}')

    # 報告
    ev = lua.eval('SERVER_EVENTS[#SERVER_EVENTS]')
    lines = [ev[2][i] for i in range(1, len(ev[2]) + 1)]
    ok(ev[1] == 'scrap_shelter:server:modelReport' and lines[0] == '[show:pieces]' and len(lines) == len(PIECE_NAMES) + 1, f'[向き {heading}] 報告の行: {len(lines)}')

    if heading == 0.0:
        door = next(l for l in lines if 'prop_bs_map_door_01' in l)
        ok('1.25 x 0.18 x 2.30' in door and 'min(0.00, -0.09, 0.00)' in door and 'max(1.25, 0.09, 2.30)' in door, f'報告に、寸法と min/max が入る: {door.strip()}')
        n = lua.eval('#NOTIFIED')
        ok(n == 1 and lua.eval('NOTIFIED[1].description') == LOCALE_EN['show_started'].replace('%s', str(len(PIECE_NAMES))), '「並べました」の通知')
        ok(lua.eval('THREADS') == 1, '名前を描くループを 1 つ始める')

        # もう一度で片付け
        lua.execute("NET['scrap_shelter:client:show']('pieces')")
        ok(objects(lua) == [], 'もう一度打つと、全部片付く')
        ok(lua.eval('NOTIFIED[#NOTIFIED].description') == LOCALE_EN['show_cleared'], '「片付けました」の通知')
        # 片付けたあとは、また並べられる
        lua.execute("NET['scrap_shelter:client:show']()")
        ok(len(objects(lua)) == len(PIECE_NAMES), '引数なしは pieces')
        # リソースを止めたら、片付く
        lua.execute("HANDLERS['onResourceStop']('some_other')")
        ok(len(objects(lua)) == len(PIECE_NAMES), '他のリソースの停止では、片付けない')
        lua.execute("HANDLERS['onResourceStop']('scrap_shelter')")
        ok(objects(lua) == [], 'このリソースの停止で、片付く')

# 知らない組
lua = fresh()
lua.execute("NET['scrap_shelter:client:show']('nothing')")
ok(objects(lua) == [] and lua.eval('NOTIFIED[1].type') == 'error' and "'nothing'" in lua.eval('NOTIFIED[1].description'), '知らない組は、何も出さずに、エラーを知らせる')
ok(lua.eval('#SERVER_EVENTS') == 0, '知らない組では、報告を送らない')

# ゲームに無い物・読み込めない物が混ざっていても落ちない(gather の一覧は、この試験では一つも無い扱い → 出ない)
lua = fresh(unloadable=('prop_pallet_01a',))
lua.execute("NET['scrap_shelter:client:show']('pieces')")
objs = objects(lua)
ok(len(objs) == len(PIECE_NAMES) - 1 and all(o['name'] != 'prop_pallet_01a' for o in objs), '読み込めない物は、飛ばして続ける')
ev = lua.eval('SERVER_EVENTS[#SERVER_EVENTS]')
lines = [ev[2][i] for i in range(1, len(ev[2]) + 1)]
ok(any('prop_pallet_01a' in l and LOCALE_EN['model_load_failed'] in l for l in lines), '読み込めなかったことを報告に書く')

lua = fresh()
lua.execute('MODELS = {}')        # ゲームに、どの物も無い状況
lua.execute("NET['scrap_shelter:client:show']('gather')")
ok(objects(lua) == [] and lua.eval('THREADS') == 0, 'gather の物が全部ゲームに無ければ、何も出さず、描画も始めない(落ちない)')
ev = lua.eval('SERVER_EVENTS[#SERVER_EVENTS]')
lines = [ev[2][i] for i in range(1, len(ev[2]) + 1)]
ok(lines[0] == '[show:gather]' and all(LOCALE_EN['model_missing'] in l for l in lines[1:]), '無い物は「ゲームに無い」と報告に書く')

# gather の一覧のうち、ゲームにあるのが一部だけ(ここでは pieces と重なる 2 つ)でも、ある物だけ並べる
lua = fresh()
lua.execute("NET['scrap_shelter:client:show']('gather')")
names = sorted(o['name'] for o in objects(lua))
ok(names == ['prop_boxpile_07d', 'prop_cardbordbox_05a'], f'一部だけある組: ある物だけ並べる: {names}')
ok(lua.eval('THREADS') == 1, '一つでも並べたら、描画を始める')

# 新しい組(cardboard / misc): 名前をソースから読み、寸法は仮(実機の結果で置き換える)。半分はゲームに無い扱い
for set_name in ('cardboard', 'misc', 'doors'):
    block = SRC.split(f"{set_name} = {{", 1)[1].split('}', 1)[0]      # 名前に { } は入らない
    names = re.findall(r"'([^']+)'", re.sub(r'--[^\n]*', '', block))
    ok(len(names) >= 10 and len(set(names)) == len(names), f'[{set_name}] 名前の一覧(重複なし): {len(names)}')
    for heading in (0.0, 123.0):
        lua = fresh(heading)
        lua.execute('MODELS = {}')
        present = names[::2]          # 1 つおきに「ゲームにある」
        for i, n in enumerate(present):
            w, d, h = 0.6 + (i % 5) * 0.5, 0.3 + (i % 3) * 0.7, 0.05 + (i % 4) * 0.4
            lua.execute(f"MODELS['{n}'] = {{ min = {{ x = {-w / 2}, y = {-d / 2}, z = 0.0 }}, max = {{ x = {w / 2}, y = {d / 2}, z = {h} }} }}")
            DIMS[n] = (w, d, h)
        lua.execute(f"NET['scrap_shelter:client:show']('{set_name}')")
        objs = objects(lua)
        ok(sorted(o['name'] for o in objs) == sorted(present), f'[{set_name} / 向き {heading}] ある物だけ並ぶ: {len(objs)}/{len(present)}')
        boxes = [world_box(o, heading) for o in objs]
        bad = [(objs[i]['name'], objs[j]['name']) for i in range(len(objs)) for j in range(i + 1, len(objs))
               if overlap(boxes[i][0], boxes[j][0]) and overlap(boxes[i][1], boxes[j][1])]
        ok(not bad, f'[{set_name} / 向き {heading}] 重ならない: {bad}')
        ev = lua.eval('SERVER_EVENTS[#SERVER_EVENTS]')
        lines = [ev[2][i] for i in range(1, len(ev[2]) + 1)]
        missing = [l for l in lines[1:] if LOCALE_EN['model_missing'] in l]
        ok(lines[0] == f'[show:{set_name}]' and len(missing) == len(names) - len(present), f'[{set_name} / 向き {heading}] 無い物は「ゲームに無い」と報告: {len(missing)}')

print(f'{COUNT[0] - len(FAILS)} OK / {len(FAILS)} NG')
sys.exit(1 if FAILS else 0)
