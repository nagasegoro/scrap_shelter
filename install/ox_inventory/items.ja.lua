-- scrap_shelter: ox_inventory のアイテム定義(日本語版。English は items.lua)
-- ox_inventory/data/items.lua の、最後の `}` の前に貼り付けてください。
-- 画像: install/ox_inventory/images/*.png を ox_inventory/web/images/ にコピー。
-- アイテム名を変えるときは、scrap_shelter/config.lua の Config.Gather.Sources[...].loot も、同じ名前にしてください。
-- `scrapmetal`(金属くず)は、ox_inventory の標準のアイテムなので、ここには書きません。
-- ox_inventory は、起動のときに items.lua を読みます。貼り付けたあと、ox_inventory(またはサーバー)を再起動してください。

	['cardboard'] = {
		label = '段ボール',
		description = '山から引き抜いた平らな段ボール。家の材料になる。',
		weight = 60,
		client = {
			image = 'cardboard.png',
		}
	},

	['scrap_wood'] = {
		label = '廃木材',
		description = '古いパレットや板きれ。家の材料になる。',
		weight = 250,
		client = {
			image = 'scrap_wood.png',
		}
	},

	['duct_tape'] = {
		label = 'ガムテープ',
		description = 'たいていの物は、これでくっつく。',
		weight = 90,
		client = {
			image = 'duct_tape.png',
		}
	},

	-- ---- 部品(クラフトで作り、「使う」と建築モードに入る。置くと 1 つ減る)----

	['shelter_floor'] = {
		label = '床(パレット)',
		description = 'パレットを並べた床。「使う」と建築モードに入り、置きたいマスに置く。',
		weight = 800,
		consume = 0,
		client = {
			image = 'shelter_floor.png',
		}
	},

	['shelter_floor_card'] = {
		label = '床(段ボール)',
		description = '地面に敷く、平らな段ボール。「使う」と、好きな所に置ける(ホイール = 向き・R = 見た目)。家が無ければ、最初の 1 枚が、家の始まりになる。2 枚 = 1 マスぶん。',
		weight = 600,
		consume = 0,
		client = {
			image = 'shelter_floor_card.png',
		}
	},

	['shelter_wall'] = {
		label = '壁(板)',
		description = '板を打ち付けた壁。「使う」と、骨組みのそば(床の外側 1.5 m くらいまで)に、自由に置ける: ホイール = 向き・Ctrl + ホイール = 高さ・G = 骨組みに吸い付く。',
		weight = 1500,
		consume = 0,
		client = {
			image = 'shelter_wall.png',
		}
	},

	['shelter_wall_card'] = {
		label = '壁(段ボール)',
		description = '大きな平らな段ボールを立てた壁。「使う」と、骨組みのそば(床の外側 1.5 m くらいまで)に、自由に置ける: ホイール = 向き・Ctrl + ホイール = 高さ・G = 骨組みに吸い付く。',
		weight = 1200,
		consume = 0,
		client = {
			image = 'shelter_wall_card.png',
		}
	},

	['shelter_ceiling'] = {
		label = '天井(パレット)',
		description = 'パレットを並べた天井。「使う」と建築モードに入り、床の上に置く。',
		weight = 900,
		consume = 0,
		client = {
			image = 'shelter_ceiling.png',
		}
	},

	['shelter_door'] = {
		label = 'ドア(廃材)',
		description = '板で作ったドア。「使う」と建築モードに入り、床のふちに置く。持ち主だけが開けられる。',
		weight = 1500,
		consume = 0,
		client = {
			image = 'shelter_door.png',
		}
	},
	['shelter_pillar'] = {
		label = '柱(廃木材)',
		description = '細い木を組んだ柱。「使う」と建築モードに入り、マスの角に立てる。天井(上の階の床)を支える。',
		weight = 600,
		consume = 0,
		client = {
			image = 'shelter_pillar.png',
		}
	},

	['shelter_stash'] = {
		label = '収納箱',
		description = '木の収納箱。「使う」と、家の中の好きな所に置ける(狙った面の上に立つ)。狙って(ALT)「収納を開ける」で、物を出し入れできる。箱ごとに、別の収納。中に物が入っている箱は、解体できない。',
		weight = 3000,
		consume = 0,
		client = {
			image = 'shelter_stash.png',
		}
	},

	['shelter_ceiling_card'] = {
		label = '天井(段ボール)',
		description = '屋根にする、平らな段ボール。「使う」と、家の上に、自由に置ける(Ctrl + ホイール = 高さ・ホイール = 向き・R = 見た目)。1 マスの拠点なら、柱は要らない(それ以上は要る)。弱い。',
		weight = 600,
		consume = 0,
		client = {
			image = 'shelter_ceiling_card.png',
		}
	},

	['shelter_wall_tin'] = {
		label = '壁(トタン)',
		description = '波打つ金属板の壁(3 種類でいちばん強い)。「使う」と、骨組みのそば(約 2 m 以内に柱が要る)に自由に置ける: ホイール = 向き・Ctrl + ホイール = 高さ・G = 吸い付き。',
		weight = 2200,
		consume = 0,
		client = {
			image = 'shelter_wall_tin.png',
		}
	},

	['sleeping_bag'] = {
		label = '寝袋',
		description = '「使う」と、好きな所(ほかの人の家の中は、だめ)に置ける。死んだあと、ここで目覚められる。1 人に 1 つ(新しく置くと、前のは消える)。拾うと、持ち帰れる。',
		weight = 1500,
		consume = 0,
		client = {
			image = 'sleeping_bag.png',
		}
	},
