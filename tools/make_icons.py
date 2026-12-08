"""scrap_shelter 用の、ox_inventory アイコン(100x100 PNG)を作る。25x25 のドット絵を 4 倍に拡大して保存する。

使い方(Pillow が入った Python で):  python tools/make_icons.py
出力: install/ox_inventory/images/ の cardboard / scrap_wood / duct_tape(素材)と、shelter_floor / shelter_wall / shelter_ceiling / shelter_door(部品)の .png
(ox_inventory の web/images/ に、コピーして使う。install/ox_inventory/README.md を参照)
これらの絵は、このプロジェクトのために描いたもの(MIT)。ゲーム(Rockstar)の画像は使っていない。
"""
import math
import os

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, '..', 'install', 'ox_inventory', 'images')

T = (0, 0, 0, 0)
LINE = (58, 40, 24, 255)
BROWN = (181, 137, 84, 255)
BROWN_D = (148, 106, 60, 255)
BROWN_L = (212, 172, 118, 255)
TAPE = (236, 222, 176, 255)
WOOD = (176, 126, 70, 255)
WOOD_D = (122, 84, 46, 255)
WOOD_L = (206, 160, 100, 255)
NAIL = (150, 154, 160, 255)
SILVER = (170, 174, 180, 255)
SILVER_D = (118, 122, 130, 255)
SILVER_L = (214, 218, 224, 255)
SLINE = (52, 56, 64, 255)


def canvas():
    return Image.new('RGBA', (25, 25), T)


def rect(img, x0, y0, x1, y1, col):
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            img.putpixel((x, y), col)


def box(img, x0, y0, x1, y1, fill, line=LINE):
    rect(img, x0, y0, x1, y1, line)
    rect(img, x0 + 1, y0 + 1, x1 - 1, y1 - 1, fill)


def save(img, name):
    os.makedirs(OUT, exist_ok=True)
    img.resize((100, 100), Image.NEAREST).save(os.path.join(OUT, name))


def cardboard():
    """段ボール: 重ねた 2 枚(うしろ 1 枚・まえ 1 枚)。波打つ断面の線と、ガムテープ"""
    img = canvas()
    box(img, 3, 4, 18, 16, BROWN_D)
    box(img, 6, 8, 21, 20, BROWN)
    for y in range(10, 20, 2):                 # 段ボールの波(まえの板)
        rect(img, 7, y, 20, y, BROWN_L)
    rect(img, 6, 20, 21, 20, LINE)
    rect(img, 12, 8, 14, 20, TAPE)             # ガムテープ
    rect(img, 12, 8, 12, 20, BROWN_L)
    rect(img, 12, 8, 14, 8, LINE)
    return img


def scrap_wood():
    """廃木材: 長さの違う板が 3 枚。木目と、釘"""
    img = canvas()
    for (x0, x1, y0, y1) in ((3, 20, 3, 8), (6, 23, 9, 14), (2, 18, 15, 20)):
        box(img, x0, y0, x1, y1, WOOD)
        rect(img, x0 + 1, y0 + 1, x1 - 1, y0 + 1, WOOD_L)         # 上の明るい線
        for x in range(x0 + 3, x1 - 2, 5):                         # 木目
            img.putpixel((x, (y0 + y1) // 2), WOOD_D)
            img.putpixel((x + 1, (y0 + y1) // 2 + 1), WOOD_D)
        img.putpixel((x0 + 1, (y0 + y1) // 2), NAIL)               # 釘
        img.putpixel((x1 - 1, (y0 + y1) // 2), NAIL)
    return img


def duct_tape():
    """ガムテープ: 銀色の輪(ロール)と、はがした端"""
    img = canvas()
    cx, cy = 11.5, 11.5

    for y in range(25):
        for x in range(25):
            d = math.hypot(x - cx, y - cy)
            if d <= 9.6:
                img.putpixel((x, y), SLINE if d > 8.6 else SILVER)
            if d <= 4.6:
                img.putpixel((x, y), SLINE if d > 3.6 else T)
            if 5.2 < d < 8.4 and x + y < 20:           # 光の当たる側
                img.putpixel((x, y), SILVER_L)
            if 5.2 < d < 8.4 and x + y > 26:           # 影の側
                img.putpixel((x, y), SILVER_D)

    box(img, 17, 18, 24, 21, SILVER)                  # はがした端
    rect(img, 18, 19, 23, 19, SILVER_L)
    return img


def shelter_floor_card():
    """段ボールの床: 平らな段ボールを 2 枚重ねた、上から見た絵(波打つ線)"""
    img = canvas()
    box(img, 2, 4, 21, 13, BROWN_D)
    box(img, 3, 11, 22, 20, BROWN)
    for x in range(5, 21, 2):                  # うしろの板の波
        rect(img, x, 5, x, 12, BROWN)
    for x in range(6, 22, 2):                  # まえの板の波
        rect(img, x, 12, x, 19, BROWN_L)
    return img


def shelter_floor():
    """パレットの床: パレットの横から見た絵(上の板・3 つの脚・下の板)"""
    img = canvas()
    box(img, 1, 6, 23, 10, WOOD)
    rect(img, 2, 7, 22, 7, WOOD_L)
    for x in (4, 12, 20):                      # 板の継ぎ目
        img.putpixel((x, 9), WOOD_D)
    for x0 in (2, 10, 18):                     # 脚(ブロック)
        box(img, x0, 11, x0 + 4, 16, WOOD_D)
    box(img, 1, 17, 23, 20, WOOD)
    rect(img, 2, 18, 22, 18, WOOD_L)
    return img


def shelter_wall_card():
    """段ボールの壁: 段ボール箱を、横 2 つ・縦 3 段に積んだ絵(ガムテープの線)"""
    img = canvas()
    for row in range(3):
        y0 = 2 + row * 7
        for col in range(2):
            x0 = 2 + col * 10
            box(img, x0, y0, x0 + 9, y0 + 6, BROWN if (row + col) % 2 == 0 else BROWN_L)
            rect(img, x0 + 4, y0 + 1, x0 + 5, y0 + 5, TAPE)
    return img


def shelter_pillar():
    """柱: 細い木を組んだ、縦の柱(上の端と下の端に、金具)"""
    img = canvas()
    box(img, 9, 1, 15, 23, WOOD)
    rect(img, 12, 2, 12, 22, WOOD_D)
    rect(img, 10, 2, 10, 22, WOOD_L)
    for y in (3, 20):
        rect(img, 8, y, 16, y + 1, NAIL)
        rect(img, 8, y, 16, y, SILVER_L)
    for y in (8, 14):
        img.putpixel((11, y), WOOD_D)
        img.putpixel((14, y + 1), WOOD_D)
    return img


def shelter_stash():
    """収納箱: 木の箱(ふた・板・金具)"""
    img = canvas()
    box(img, 3, 8, 21, 21, WOOD)
    box(img, 3, 8, 21, 11, WOOD_L)             # ふた
    for y in (14, 18):                         # 板の継ぎ目
        rect(img, 4, y, 20, y, WOOD_D)
    for x in (5, 19):                          # 金具
        rect(img, x, 8, x, 21, NAIL)
    box(img, 10, 11, 14, 14, SILVER, SLINE)    # かぎ
    return img


def shelter_wall():
    """壁: 縦に板を並べた壁(釘つき)"""
    img = canvas()
    box(img, 4, 1, 20, 23, WOOD)
    for x in (8, 12, 16):                      # 板のすき間
        rect(img, x, 2, x, 22, WOOD_D)
    for y in (4, 19):                          # 横木と釘
        rect(img, 5, y, 19, y, WOOD_D)
        for x in (6, 10, 14, 18):
            img.putpixel((x, y), NAIL)
    for x in (6, 10, 14, 18):                  # 木目
        img.putpixel((x, 10), WOOD_L)
        img.putpixel((x, 14), WOOD_L)
    return img


def shelter_ceiling():
    """天井: パレット(上から見た、板 5 枚と、下の桁 3 本)"""
    img = canvas()
    for x in (3, 11, 19):                      # 桁
        box(img, x, 2, x + 2, 22, WOOD_D)
    for y0 in (3, 7, 11, 15, 19):              # 板
        box(img, 2, y0, 22, y0 + 2, WOOD)
        rect(img, 3, y0 + 1, 21, y0 + 1, WOOD_L)
    return img


def shelter_door():
    """ドア: 板のドアと、蝶番と、取っ手"""
    img = canvas()
    box(img, 5, 1, 19, 23, WOOD)
    rect(img, 7, 3, 17, 21, WOOD_L)
    rect(img, 7, 3, 17, 3, LINE)
    rect(img, 7, 21, 17, 21, LINE)
    rect(img, 7, 3, 7, 21, LINE)
    rect(img, 17, 3, 17, 21, LINE)
    rect(img, 12, 3, 12, 21, WOOD_D)
    for y in (5, 18):                          # 蝶番
        rect(img, 5, y, 6, y + 1, NAIL)
    rect(img, 15, 12, 16, 13, SILVER)          # 取っ手
    img.putpixel((15, 12), SILVER_L)
    return img


def shelter_ceiling_card():
    """段ボールの天井(屋根): 平らな段ボールを、上から見た絵(2 枚重ね。ガムテープの帯)"""
    img = canvas()
    box(img, 2, 3, 20, 12, BROWN_D)
    box(img, 4, 11, 22, 20, BROWN)
    for x in range(5, 21, 2):
        rect(img, x, 4, x, 11, BROWN)
    for x in range(6, 22, 2):
        rect(img, x, 12, x, 19, BROWN_L)
    rect(img, 4, 14, 22, 15, TAPE)
    return img


TIN = (150, 156, 164, 255)
TIN_D = (104, 110, 120, 255)
TIN_L = (206, 212, 220, 255)
RUST = (150, 96, 64, 255)


def shelter_wall_tin():
    """トタンの壁: 波打つ金属板(縦の波・ビス・さび)"""
    img = canvas()
    box(img, 3, 1, 21, 23, TIN, SLINE)
    for x in range(4, 21, 2):                  # 波(明るい筋と暗い筋)
        rect(img, x, 2, x, 22, TIN_L if (x // 2) % 2 == 0 else TIN_D)
    for y in (4, 19):                          # ビス
        for x in (5, 11, 17):
            img.putpixel((x, y), SLINE)
    for x, y in ((7, 12), (8, 12), (8, 13), (16, 8), (17, 8), (14, 20), (15, 20)):     # さび
        img.putpixel((x, y), RUST)
    return img


def sleeping_bag():
    """寝袋: 丸めた寝袋(上から見た、袋の筒と、ひも)"""
    img = canvas()
    BAG = (92, 126, 150, 255)
    BAG_D = (62, 90, 112, 255)
    BAG_L = (132, 168, 192, 255)
    box(img, 2, 7, 22, 18, BAG, LINE)
    rect(img, 3, 8, 21, 9, BAG_L)
    rect(img, 3, 16, 21, 17, BAG_D)
    for x in (7, 17):                          # ひも
        rect(img, x, 6, x + 1, 19, TAPE)
        rect(img, x, 6, x + 1, 6, LINE)
        rect(img, x, 19, x + 1, 19, LINE)
    rect(img, 22, 10, 23, 15, BAG_D)           # 筒の口
    return img


for name, make in (('cardboard.png', cardboard), ('scrap_wood.png', scrap_wood), ('duct_tape.png', duct_tape),
                   ('shelter_floor.png', shelter_floor), ('shelter_floor_card.png', shelter_floor_card), ('shelter_wall.png', shelter_wall), ('shelter_wall_card.png', shelter_wall_card), ('shelter_ceiling.png', shelter_ceiling), ('shelter_door.png', shelter_door), ('shelter_pillar.png', shelter_pillar), ('shelter_ceiling_card.png', shelter_ceiling_card), ('shelter_stash.png', shelter_stash), ('shelter_wall_tin.png', shelter_wall_tin), ('sleeping_bag.png', sleeping_bag)):
    save(make(), name)
    print('書き出し:', os.path.normpath(os.path.join(OUT, name)))
