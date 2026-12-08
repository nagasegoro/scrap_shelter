-- scrap_shelter: ox_inventory item definitions (English)
-- Paste into ox_inventory/data/items.lua, before the final `}`.
-- Icons: copy install/ox_inventory/images/*.png to ox_inventory/web/images/.
-- If you rename an item, change the same name in scrap_shelter/config.lua (Config.Gather.Sources[...].loot).
-- `scrapmetal` is a standard ox_inventory item: it needs no entry here.
-- ox_inventory reads items.lua when it starts: restart ox_inventory (or the server) after pasting.

	['cardboard'] = {
		label = 'Cardboard',
		description = 'Flat cardboard pulled from a pile. Material for a shelter.',
		weight = 60,
		client = {
			image = 'cardboard.png',
		}
	},

	['scrap_wood'] = {
		label = 'Scrap Wood',
		description = 'Planks and boards from old pallets. Material for a shelter.',
		weight = 250,
		client = {
			image = 'scrap_wood.png',
		}
	},

	['duct_tape'] = {
		label = 'Duct Tape',
		description = 'Holds almost anything together.',
		weight = 90,
		client = {
			image = 'duct_tape.png',
		}
	},

	-- ---- Pieces (crafted; use one to enter build mode; placing it uses it up) ----

	['shelter_floor'] = {
		label = 'Floor (pallets)',
		description = 'A floor of pallets. Use it to enter build mode and place it on a cell.',
		weight = 800,
		consume = 0,
		client = {
			image = 'shelter_floor.png',
		}
	},

	['shelter_floor_card'] = {
		label = 'Floor (cardboard)',
		description = 'A flat sheet of cardboard for the ground. Use it and place it anywhere (wheel = turn, R = look). Without a shelter, the first one starts your shelter. Two sheets count as one cell.',
		weight = 600,
		consume = 0,
		client = {
			image = 'shelter_floor_card.png',
		}
	},

	['shelter_wall'] = {
		label = 'Wall (boards)',
		description = 'A wall of nailed boards. Use it, aim beside your frame (within about 1.5 m of your floors) and place it freely: wheel = turn, Ctrl + wheel = height, G = snap to the frame.',
		weight = 1500,
		consume = 0,
		client = {
			image = 'shelter_wall.png',
		}
	},

	['shelter_wall_card'] = {
		label = 'Wall (cardboard)',
		description = 'A big flat sheet of cardboard, stood up as a wall. Use it, aim beside your frame (within about 1.5 m of your floors) and place it freely: wheel = turn, Ctrl + wheel = height, G = snap to the frame.',
		weight = 1200,
		consume = 0,
		client = {
			image = 'shelter_wall_card.png',
		}
	},

	['shelter_ceiling'] = {
		label = 'Ceiling (pallets)',
		description = 'A ceiling of pallets. Use it to enter build mode and place it on top of a floor.',
		weight = 900,
		consume = 0,
		client = {
			image = 'shelter_ceiling.png',
		}
	},

	['shelter_door'] = {
		label = 'Door (scrap)',
		description = 'A door made of boards. Use it to enter build mode and place it on the edge of a floor. Only the owner can open it.',
		weight = 1500,
		consume = 0,
		client = {
			image = 'shelter_door.png',
		}
	},
	['shelter_pillar'] = {
		label = 'Pillar (scrap wood)',
		description = 'A pillar of thin timbers. Use it to enter build mode and put it on a cell corner. It holds up a ceiling (the floor above).',
		weight = 600,
		consume = 0,
		client = {
			image = 'shelter_pillar.png',
		}
	},

	['shelter_stash'] = {
		label = 'Storage box',
		description = 'A wooden storage box. Use it, place it freely inside your shelter (it stands on the surface you aim at), then aim at it (ALT) and choose Open storage. Each box has its own storage. A box with items in it cannot be taken down.',
		weight = 3000,
		consume = 0,
		client = {
			image = 'shelter_stash.png',
		}
	},

	['shelter_ceiling_card'] = {
		label = 'Ceiling (cardboard)',
		description = 'A flat sheet of cardboard for a roof. Use it, place it freely (Ctrl + wheel = height, wheel = turn, R = look) over your shelter. A one-cell shelter needs no pillar for it; a bigger one does. Weak.',
		weight = 600,
		consume = 0,
		client = {
			image = 'shelter_ceiling_card.png',
		}
	},

	['shelter_wall_tin'] = {
		label = 'Wall (tin)',
		description = 'A wall of corrugated metal sheets, the strongest of the three. Use it, aim beside your frame (a pillar within about 2 m is needed) and place it freely: wheel = turn, Ctrl + wheel = height, G = snap.',
		weight = 2200,
		consume = 0,
		client = {
			image = 'shelter_wall_tin.png',
		}
	},

	['sleeping_bag'] = {
		label = 'Sleeping bag',
		description = 'Use it to put it down anywhere (not near a shelter that belongs to somebody else). After you die you can wake up here. One per person: a new one replaces the old. Pick it up to take it with you.',
		weight = 1500,
		consume = 0,
		client = {
			image = 'sleeping_bag.png',
		}
	},
