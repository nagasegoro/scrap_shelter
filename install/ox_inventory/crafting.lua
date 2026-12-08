-- scrap_shelter: 作業台(部品を作るクラフト台)/ workbench that crafts the shelter pieces
-- ox_inventory/data/crafting.lua の、`return {` の中(ほかのクラフト台と並べて)に貼り付ける。/ Paste inside the `return { ... }` table of ox_inventory/data/crafting.lua, next to the other benches.
-- 形(items / points / zones)は、導入済みの ox_inventory の data/crafting.lua の既存の台と同じ。/ The format matches the existing benches in ox_inventory's data/crafting.lua.
--
-- ★ 場所: 座標(coords)は、scrap_shelter/config.lua の Config.Bench(見える物を置く場所)と、同じ場所にする。
--   置きたい所に立って /scrap_benchpos(管理者)を打つと、両方の座標が出る。下の座標は「仮」(未確認)。
-- ★ Location: keep these coordinates the same as Config.Bench in scrap_shelter/config.lua (where the visible prop stands).
--   Stand where you want the bench and run /scrap_benchpos (admin) to print both. The coordinates below are placeholders.
-- ★ 材料: 段ボール(cardboard)・廃木材(scrap_wood)・ガムテープ(duct_tape)は install/ox_inventory/items.lua のアイテム、金属くず(scrapmetal)は標準のアイテム。
--   個数・時間は、遊んで調整する。/ Ingredients: cardboard / scrap_wood / duct_tape come from items.lua here; scrapmetal is a standard item. Tune amounts and times by playing.
-- ★ ox_inventory は、起動のときにこのファイルを読む。貼り付けたら、ox_inventory(またはサーバー)を再起動する。/ ox_inventory reads this file at start: restart it after pasting.

	{
		name = 'scrap_workbench',
		label = 'Scrap workbench',
		items = {
			{
				name = 'shelter_floor',
				ingredients = { scrap_wood = 4, cardboard = 1 },
				duration = 5000,
				count = 1,
			},
			{
				name = 'shelter_floor_card',
				ingredients = { cardboard = 6 },
				duration = 4000,
				count = 1,
			},
			{
				name = 'shelter_wall',
				ingredients = { scrap_wood = 4, cardboard = 1, duct_tape = 1 },
				duration = 6000,
				count = 1,
			},
			{
				name = 'shelter_wall_card',
				ingredients = { cardboard = 8, duct_tape = 1 },
				duration = 6000,
				count = 1,
			},
			{
				name = 'shelter_ceiling',
				ingredients = { scrap_wood = 3, cardboard = 2, scrapmetal = 1 },
				duration = 6000,
				count = 1,
			},
			{
				name = 'shelter_pillar',
				ingredients = { scrap_wood = 3 },
				duration = 4000,
				count = 1,
			},
			{
				name = 'shelter_stash',
				ingredients = { scrap_wood = 4, duct_tape = 1 },
				duration = 5000,
				count = 1,
			},
			{
				name = 'shelter_ceiling_card',
				ingredients = { cardboard = 6, duct_tape = 1 },
				duration = 4000,
				count = 1,
			},
			{
				name = 'shelter_wall_tin',
				ingredients = { scrapmetal = 5, duct_tape = 1 },
				duration = 8000,
				count = 1,
			},
			{
				name = 'sleeping_bag',
				ingredients = { cardboard = 6, duct_tape = 2 },
				duration = 5000,
				count = 1,
			},
			{
				name = 'shelter_door',
				ingredients = { scrap_wood = 4, scrapmetal = 2, duct_tape = 1 },
				duration = 8000,
				count = 1,
			},
		},
		points = {
			vec3(-2584.0, 2848.0, 1.0),                 -- ★ 仮の座標(未確認)/ placeholder
		},
		zones = {
			{
				coords = vec3(-2584.0, 2848.0, 1.0),     -- ★ 仮の座標(未確認)/ placeholder
				size = vec3(2.4, 1.4, 1.6),
				distance = 2.0,
				rotation = 0.0,
			},
		},
	},
