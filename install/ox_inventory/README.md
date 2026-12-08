# ox_inventory setup for scrap_shelter / scrap_shelter 用の ox_inventory の設定

scrap_shelter never edits your ox_inventory files. Add the items and the workbench yourself:
scrap_shelter は、あなたの ox_inventory のファイルを自動で書き換えません。次の手順で、自分で足してください。

Back up the two files first (`data/items.lua`, `data/crafting.lua`). / 編集の前に、2 つのファイル(`data/items.lua`・`data/crafting.lua`)のバックアップを取ってください。

1. **Items / アイテム**: paste `items.lua` (English) or `items.ja.lua` (日本語) into `ox_inventory/data/items.lua`, before the final `}`.
   `items.lua`(English)か `items.ja.lua`(日本語)を、`ox_inventory/data/items.lua` の最後の `}` の前に貼り付ける。
2. **Icons / アイコン**: copy `images/*.png` to `ox_inventory/web/images/`.
   `images/*.png` を `ox_inventory/web/images/` にコピーする。
3. **Workbench / 作業台**: paste `crafting.lua` inside the `return { ... }` of `ox_inventory/data/crafting.lua`. The coordinates are placeholders: stand where you want the bench, run `/scrap_benchpos` (admin), and use the printed coordinates in both `crafting.lua` and `scrap_shelter/config.lua` (`Config.Bench`).
   `crafting.lua` を、`ox_inventory/data/crafting.lua` の `return { ... }` の中に貼り付ける。座標は仮です。置きたい所に立って `/scrap_benchpos`(管理者)を打ち、出た座標を、`crafting.lua` と `scrap_shelter/config.lua`(`Config.Bench`)の両方に使う。
4. Restart ox_inventory (or the server). ox_inventory reads its items and benches at start.
   ox_inventory(またはサーバー)を再起動する。ox_inventory は、起動のときにアイテムとクラフト台を読む。

| Item | Kind | Notes |
|---|---|---|
| `cardboard`, `scrap_wood`, `duct_tape` | material / 素材 | gathered in town / 街で集める |
| `shelter_floor` (pallets), `shelter_floor_card` (cardboard), `shelter_wall` (boards), `shelter_wall_card` (cardboard boxes), `shelter_ceiling` (deck = upper floor), `shelter_door`, `shelter_pillar`, `shelter_stash` (storage box) | piece / 部品 | crafted at the workbench; **use** one to enter build mode / 作業台で作る。**使う**と建築モード |
| `scrapmetal` | material / 素材 | a standard ox_inventory item (no entry needed) / ox_inventory の標準のアイテム(貼らなくてよい) |

The icons were drawn for this project (MIT) by `tools/make_icons.py`. No game (Rockstar) images are used.
アイコンは、このプロジェクトのために描いたもの(MIT。`tools/make_icons.py`)。ゲーム(Rockstar)の画像は使っていません。
