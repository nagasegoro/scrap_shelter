# scrap_shelter

A FiveM resource: gather **cardboard and scrap** in town, craft **floors, walls, ceilings and doors**, and build a **shelter** that players can use as their base (storage, a place to rest).

Written for **Qbox** (`qbx_core`) with `ox_lib`, `ox_target`, `ox_inventory` and `oxmysql`. It uses their standard features (commands, notifications, locales, items, crafting, stashes) and only implements what they do not provide: the building system.

> **Status: gather, craft and build work (v0.12.0).** Search props in town for materials, craft floors / walls / ceilings / doors / pillars at a workbench, and build a shelter of up to three storeys. The frame (floors, pillars, ceilings, doors) is on a 2 m grid; **walls are placed freely** around it (the "semi-free" design). The owner can open and close doors and take pieces down. Interior (furniture, storage, lights), locks and members come next. Admin tools to inspect props are included. See `CHANGELOG.md` and the roadmap below.

## Goal
1. **Gather**: search cardboard piles, boxes, pallets, planks, bins and similar props in town for materials (cardboard, scrap wood, scrap metal, duct tape). **(works)**
2. **Craft**: turn materials into pieces at an `ox_inventory` crafting bench. Floors come in two materials (a **pallet floor** on the grid, a **cardboard floor** placed freely) and walls in three (**cardboard / wood / tin**, placed freely); there are also **pillars**, **ceilings (= the floor of the next storey)** and doors. **(works)**
3. **Build**: use a piece, look where you want it, see a translucent preview (green = OK, red = not allowed), and place it on a 2 m grid. The server validates every placement. Up to three storeys. **(works)**
4. **Live**: only you can open your door and take pieces down (friends and storage come in M3).

## Requirements
| Resource | Needed | Tested with |
|---|---|---|
| `oxmysql` | yes | 2.14.4 |
| `ox_lib` | yes | 3.43.0 |
| `ox_inventory` | yes | 2.48.1 |
| `ox_target` | yes | 1.18.1 |
| OneSync | yes | |
| `qbx_core` (Qbox) | recommended | 1.24.1 |

Older versions are not tested; the resource prints a warning at start when a dependency is older than the tested version.
QBCore and ESX are supported **experimentally** (written from documentation, never run). Without a framework it runs as `standalone`.

## Install
1. Put this folder in `resources/[local]/scrap_shelter` (the folder name must be `scrap_shelter`).
2. **Add the items and the workbench** to ox_inventory (materials, the eight pieces, and a crafting bench): see `install/ox_inventory/README.md`. scrap_shelter never edits your ox_inventory files. Without the items, nothing works.
3. Add `ensure scrap_shelter` to `server.cfg` after `ox_inventory` and `ox_target` (see `install/server.cfg.example`).
4. Restart the server (or `ensure scrap_shelter`). The console prints the version, the framework/inventory it found, and the database schema version.

No SQL file is needed: the tables (prefix `scrap_`) are created and upgraded automatically on start.
No extra ACE line is needed: admin commands are granted to `group.admin` (the Qbox / ox_lib standard) by `ox_lib` when the resource starts.

## How players gather
Look at a cardboard pile, a pallet, a bin... and use the `ox_target` option (ALT): *Search cardboard / Search for scrap wood / Look for scrap in the trash*. A progress circle runs, then the materials go into your inventory. A prop that has been searched is empty for a while (default 30 minutes, for everyone).

## How players build
1. Collect materials (see above) and go to the workbench (a wooden crate with a crafting option). Craft pieces: floor, wall, ceiling, door, pillar.
2. **Use** a piece from your inventory to enter build mode. A translucent piece follows where you look. **Green** = you can place it, **red** = you cannot (the reason is shown). `E` places it, `Backspace` cancels.
3. Start with a **floor**. Floors go next to each other (up, down, left, right). Walls and doors go on the edge of a floor cell; a **pillar** goes on a corner (a vertex shared by four cells) next to one of your floors; a ceiling goes on a floor cell. Everything snaps to a 2 m grid, aligned to the world. Materials can be mixed freely: a cell holds one floor and an edge holds one wall or door, whatever they are made of.
4. **Upper storeys**: a ceiling is also the floor of the next storey (a deck of pallets). It needs at least two pillars at its corners (`Build.MinPillars`). Stand on it (or aim at it) to build the next storey's floor, walls, doors and pillars; up to three storeys (`Build.MaxLevels`). **There is no way up to an upper storey yet** (ladders were removed in 0.11.0: a script-spawned prop is not a real ladder, so it cannot be climbed like the game's own; see the CHANGELOG). Until another way exists, set `Build.MaxLevels = 1`: a single storey with a roof. Your own doors are **pushed open by walking into them** (hold the forward key against the door): they swing away from you, so they open from either side, and close by themselves a few seconds later (`Build.DoorCloseDelay`); other players get "only the owner can open this door" (`Build.DoorPush`; set `Enabled = false` to use the ALT menu instead).
5. **Walls are free-placed**, in three materials of rising strength: **cardboard** (tier 1) < **wood** (2) < **tin / metal** (3). Use a wall item (the same goes for the **cardboard floor** and **cardboard roof**: sheets placed freely, the roof 2.1 m up; the first cardboard floor can start a shelter, and free floors act as anchors for walls and roofs within 2.2 m): a translucent wall follows your aim anywhere near your frame (within `Build.Envelope` = 1.5 m of your floors, on any storey). `Mouse wheel` turns it (`Shift`: fine), `Ctrl + wheel` changes the height, `G` switches snapping to the grid lines on or off, `E` places it, `Backspace` cancels. Walls may overlap. Every material has several looks (different cardboard sheets and boxes, different fence boards, different metal sheets): `R` changes the look; it never changes by itself and your choice is remembered per kind. Up to `Build.Limits.wall` (150) per shelter. Grid walls (`wall`, `wall_card` pieces) can no longer be placed (`Build.GridWalls = false`); the ones already placed stay.
6. **Pillars hold the walls up.** A wall needs a pillar within `Build.PillarReach` (2.2 m, same storey). The exception is **cardboard** (walls and the cardboard ceiling): in a shelter of **one floor cell** (`Build.PillarlessCells`) it needs no pillar at all; a bigger shelter needs pillars for cardboard too. Wood and metal always need one. The cardboard ceiling is only a roof (weak: it is not the floor of an upper storey).
7. **Using another building item switches to it** (a floor, then a pillar...), no need to cancel first.
8. Aim at one of **your** pieces (ALT): *Take down* destroys the piece or wall (**the item does not come back**); on a door, *Open / Close the door* (only if `Build.DoorPush` is off). A piece cannot be taken down while another piece still needs it (a floor under a wall, a pillar under a deck, a deck under the storey above...).

One shelter per character (default up to 60 pieces). The first floor sets the ground height of the whole shelter, so build it on flat ground.

## Fire and toughness
Every piece and wall has a **toughness** (`hp`) and a **strength** (`tier`: 1 cardboard, 2 wood, 3 metal) in `config.lua`. **Cardboard and wood burn; metal does not.** Fire starts when an **explosion the server sees** (a molotov, a petrol pump, a burning car, ... `Fire.IgniteTypes`) happens within `Fire.IgniteRadius` (3.5 m) of a flammable piece: the client cannot report fires, so it cannot be faked. A burning piece loses toughness steadily and is destroyed (the item does not come back): cardboard in 20 s, wood in 60 s (3 times slower: `Fire.BurnTime`). After a few seconds the fire spreads to flammable pieces within 2.5 m (`Fire.SpreadDelay` / `SpreadRadius`). Water or a fire extinguisher explosion puts nearby fire out. The fire you see is the game's own fire at the piece's position (`client/fire.lua`). When the last piece of a shelter burns down, the shelter and the walls left on it are removed. Burning is kept in memory only: a restart puts the fires out and restores the toughness. Bullets are **not** handled: whether a bullet goes through is up to the game's collision material of each model.
Admin test: `/scrap_ignite` sets the nearest flammable piece (within 4 m) on fire; `/scrap_ignite off` puts out the fires within 12 m.

## Storage box (item stash)
Craft a **storage box** (`shelter_stash`: 4 scrap wood + 1 duct tape) and **use** it: place it freely inside your shelter like a wall piece (it stands on the surface you aim at, nothing to snap to, no pillar needed; `R` changes the look). Aim at it (ALT) and choose **Open storage**: it opens an `ox_inventory` stash (`Build.Stash`: 30 slots, 100 kg). **Every box has its own storage**; the contents survive restarts. Only the owner can open it for now (locks and members come later). **A box with items in it cannot be taken down** (take them out first). If a box burns down, its items are lost. Up to `Build.Limits.stash` (6) boxes per shelter.

## Sleeping bag (respawn point)
Use a **sleeping bag** to put it down anywhere (not inside another player's shelter range, not in a no-build circle): the same aim / turn / height / look controls as walls. **After you die, press `E` and you wake up at your bag** (the server checks that you are really dead, and spaces respawns `Bag.Respawn.Cooldown` seconds apart). One bag per character: a new one replaces the old. Aim at yours (ALT) to **pick it up** (it comes back as the item). Without a bag you respawn at `Bag.Respawn.Fallback` (a hospital by default). The respawn is switched off automatically when `qbx_medical` (Qbox's standard death / respawn resource) is running.

**Sleeping:** aim at your bag (ALT) and choose **Sleep**: the screen fades, you lie down on the bag and your **health recovers little by little** (`Bag.Sleep.HealPerSecond`, 2 per second by default). Press `E` to get up; taking damage, dying or losing the bag wakes you too. The bag's position is the reference: you lie at the bag's centre, with the character at standing height above its surface (`Bag.Sleep.ZOffset` = 1.0; the lying clip then puts the body on the surface). If the head points the wrong way, set `Bag.Sleep.HeadingOffset = 180`; try values in game with `/scrap_sleeptune <height> [heading]`. `Bag.Sleep.Report` writes where the body ended up to the server log (admins).

## Configuration (`config.lua`)
| Setting | Default | Meaning |
|---|---|---|
| `Debug` | `false` | Verbose console logs |
| `Framework` | `'auto'` | `'auto'`, `'qbox'`, `'qbcore'`, `'esx'`, `'standalone'` |
| `Inventory` | `'auto'` | `'auto'` or `'ox_inventory'` |
| `AdminPrincipal` | `'group.admin'` | Principal that may use admin commands |
| `TablePrefix` | `'scrap_'` | Prefix of the database tables (letters, digits, `_`) |
| `Build.Enabled` | `true` | Turn building on or off |
| `Build.Cell` | `2.0` | Grid cell size (m). The prop offsets in `Build.Pieces` assume 2.0 |
| `Build.MaxPieces` | `60` | Pieces per shelter |
| `Build.AimRange` / `PlaceRange` | `10.0` / `14.0` | How far you can aim / the farthest the server accepts between you and the piece (m) |
| `Build.ZTolerance` | `3.0` | How far the first floor's ground height may differ from your feet (m) |
| `Build.WallHeight` | `2.1` | Wall height (m) |
| `Build.LevelHeight` | `2.4` | Height of one storey (m). The top of a deck (ceiling) is this high above the floor below; the pillars in `Build.Pieces` assume 2.4 |
| `Build.MaxLevels` | `3` | Most storeys in a shelter |
| `Build.MinPillars` | `2` | Pillars (0-4) a ceiling / deck needs at its corners |
| `Build.GridWalls` | `false` | `false`: walls are free-placed (the wall items start free placement) and new grid walls are refused; `true`: the old grid walls |
| `Build.Envelope` | `1.5` | Free-placed pieces must be within this distance (m) of your floors / decks (height checked too), and not within another player's |
| `Build.Limits` | `{ wall = 150 }` | Free-placed pieces per shelter, per group |
| `Build.PillarlessCells` | `1` | Cardboard walls / ceilings need no pillar in a shelter with at most this many floor cells |
| `Build.PillarReach` | `2.2` | A wall must be within this distance (m) of a pillar of the same storey |
| `Build.WallsNeedPillars` | `true` | `false` turns the pillar rule for walls off |
| `Build.Stash` | `{ Slots = 30, Weight = 100000, Range = 3.5 }` | The storage box's stash: slots, weight (g), how close you must be to open it |
| `Build.DoorPush` | `{ Enabled = true, Reach = 0.75, HalfSpan = 1.0, Dwell = 150, FaceAngle = 60 }` | Push your door open by walking into it (forward key); it swings away from you, so it opens from either side. Only the owner can open it. `Enabled = false` brings back the ALT menu |
| `Build.DoorCloseDelay` | `3000` | An open door closes by itself after this many ms (the server closes it, even with you standing next to it). `0` = stays open |
| `Build.DoorSwingTime` | `700` | How long a door takes to swing open or shut (ms) |
| `Build.Materials` | card, board, tin | Kinds of free-placed wall: `item`, `label`, `group`, `tier` (strength: 1 cardboard, 2 wood, 3 metal), `hp` (toughness, for raids later), `pillarless`, and `variants` (looks, changed with `R`; each `model`, `pitch` / `roll`, or `stand = true` to stand a flat prop up automatically; the facing, centre and bottom are measured from the game). Kind names: 12 characters at most |
| `Bag` | see `config.lua` | The sleeping bag: `item`, `variants` (looks) and `Sleep` (`Enabled`, `HealPerSecond`, `WakeWhenFull`, `Range`, `Anim`, `Scenario`, `ZOffset`, `HeadingOffset`, `Report`) and `Respawn` (`Enabled`, `Delay` ms, `Cooldown` s, `RequireDead`, `Fallback` = where you wake up without a bag) |
| `Build.Forbidden` | `{}` | No-build circles: `{ x =, y =, radius = }` (spawn points, hospitals...) |
| `Build.RenderRadius` / `DespawnRadius` | `120.0` / `150.0` | Pieces closer than this are shown, farther than this are removed (m) |
| `Build.DismantleTime` | `2500` | Time to take a piece down (ms) |
| `Build.Pieces.door.fit` | `{ model = 'v_ilev_fa_frontdoor', span = 1.92, bottom = 0.0 }` | A real door leaf model, fitted at run time from its measured size into a double door (hinges at both ends of the `span` m edge; `bottom` = height of the leaf's lower end). If the model is missing or looks wrong, the board door in `parts` is used; `fit = nil` always uses it. Compare candidates with `/scrap_show doors` |
| `Build.Pieces` | floor, floor_card, wall, wall_card, ceiling, door, pillar | Each piece kind (a material variant): its `item`, `label`, `shape` (floor / ceiling / wall / door / pillar; defaults to the kind) and the props it is made of (`model`, `x` / `y` / `z` offset, `h` heading, `hinge` + `pivot` for the door leaf, `jz`). Add a variant by adding a kind, a locale key and an item |
| `Bench` | one crate | Visible workbench props; keep the coordinates the same as the crafting zone in ox_inventory |
| `Gather.Enabled` | `true` | Turn gathering on or off |
| `Gather.Distance` / `Range` | `2.0` / `7.0` | ox_target distance / the farthest the server accepts between you and the prop (m) |
| `Gather.Duration` | `4500` | Search time (ms) |
| `Gather.Cooldown` | `1800` | Seconds before the same prop can be searched again (by anyone) |
| `Gather.Limit` | `{ Count = 15, Window = 600 }` | How many searches a character may start per window (seconds) |
| `Gather.Anim` | search animation | Animation while searching (`nil` for none) |
| `Gather.Sources` | cardboard / wood / trash | Which props can be searched and what they give: `models` (prop names), `loot` (`item`, `chance` %, `min`, `max`), `label` (a key in `locales/*.json`) |

`config.lua` is a shared script (it is sent to every client). Never put secrets in it.

## Dumpsters belong to ox_inventory
ox_inventory already has its own *Search Dumpster* on dumpsters (`prop_dumpster_01a`, `02a`, `3a`, `4a`, `4b`...). scrap_shelter does **not** add a second option there. To make dumpsters give building materials, add them to ox_inventory's standard loot list with the `inventory:dumpsterloot` convar: see the example in `install/server.cfg.example`. Smaller bins, bin bags and rubbish heaps (which ox_inventory does not handle) are searched by scrap_shelter.

## Fairness and security notes
- The server decides everything: it checks the prop kind, that you are near the coordinates you report, the cooldown of that exact prop (model + position rounded to 0.5 m, kept in the database so a restart does not reset it), your search rate, the search time, and that your inventory has room. Nothing is given if the inventory is full.
- **Limit:** map props have no server-side entity, so the server cannot prove that a prop really stands at the coordinates a client reports. A modified client can invent positions near itself. The per-character rate limit (and the cooldown) bound the damage; tune `Gather.Limit` and `Gather.Cooldown` for your server.

## Languages
English and Japanese (`locales/en.json`, `locales/ja.json`), loaded by `ox_lib`. Choose with `setr ox:locale "ja"` or `"en"`. To add a language, copy `en.json` to `<code>.json` and translate the values.

## Admin
- `/scrap_modelcheck` (admin): checks which candidate props exist in the game and their size (width x depth x height, metres). The result is shown in the F8 console and written to the server log. GTA V props cannot be scaled, so this decides which props can be used as pieces.
- `/scrap_doormodel <model>` (admin): swaps the model of the placed doors on your client to try a real door prop (`off` = the board door; no name = show the current one). `/scrap_show doors` lines the candidates up. The model's size goes to the server log.
- `/scrap_show [pieces|doors|cardboard|misc|gather]` (admin): lines up candidate pieces (`pieces`, default), house door candidates (`doors`), flat cardboard / scrap (`cardboard`), planks and mattresses (`misc`) or gatherable props (`gather`) in front of you, with name and size labels and a red dot at each model's origin. Walk around and into them to judge looks and collision. Sizes and each model's min/max box also go to the server log. Run it again to clear. The props are local to you and are not saved. Use it on wide flat ground.

- `/scrap_give <item> [count] [player id]` (admin, for testing): gives one of this resource's items (materials and pieces, e.g. `shelter_floor`) to yourself or the given player. Up to 100 at a time.
- `/scrap_clearbase [player id]` (admin): removes all of a player's shelter (yours if omitted). The pieces are **not** returned.
- `/scrap_benchpos` (admin): prints your position in the `Config.Bench` and `crafting.lua` formats (F8 and the server log).

## Layout / extending
```
fxmanifest.lua      dependencies, scripts, locales (ox_lib 'locale')
config.lua          owner-facing settings
shared/             code shared by client and server (the key that tells map props apart; the grid and the placement rules)
bridge/             framework / inventory differences (add framework_<name>.lua to support another framework)
client/ server/     the resource itself (server/db.lua = database, gather.lua = gathering, build.lua = the grid frame, objects.lua = free-placed walls, boot.lua = start order; client/free.lua = free placement)
locales/            en.json, ja.json
install/            server.cfg example and the ox_inventory items to paste (with icons)
tools/              tests, icon maker and the release script (not part of the release zip)
```
Other files use only `Bridge.*` (`bridge/init.lua`) to touch the framework or the inventory.

## Known issues (development is paused at v0.12.0)
- **Not checked in game yet** (only by automated tests with mocks): the sleeping pose (the character may not be shown on the bag: tune `Bag.Sleep.ZOffset` / `HeadingOffset`, `/scrap_sleeptune`; with `Bag.Sleep.Report` the server log shows where the body ended up), the feel of pushing a door open, the storage box props, fire from molotovs, and whether the game's own climbing reaches an upper storey.
- **No ladders or stairs.** A prop spawned by a script is not a real ladder, and the game's ladder clips left the character in a T-pose. Upper storeys exist (decks, upper pillars and walls) but there is no built-in way up: rely on the game's climbing, or set `Build.MaxLevels = 1`.
- While a weapon is equipped, `ox_inventory` refuses to use the build items ("You can not perform this action"): holster it, or add `allowArmed = true` to the items.
- Restarting `ox_inventory` also stops the resources that depend on it (this one included) and does not start them again: `ensure scrap_shelter` afterwards.
- Only the owner can open doors and storage boxes (locks and members are not built), and there are no raids yet.
- The full to-do list is in the roadmap below and in the maintainer's development notes.

## Roadmap
M0 foundation -> M1 gather materials -> M2 craft and build -> M3a frame: pillars, storeys -> **M3b free-placed walls, three materials, sleeping bag (v0.12.0, now)** -> M3c interior (**storage box done**; furniture, generator + lights next) -> M3d locks and members -> **raids** (destroying; fire is done) (attack and defend shelters; the material strength `tier` / `hp` is already in the config for it) -> M4 limits, no-build zones, admin tools.
Items and crafting recipes are shipped as copy-paste snippets in `install/` (your `ox_inventory` files are never edited automatically).

## Development
- Tests (no game needed; `lupa` required, `pymysql` and a MariaDB for the database test): `python -X utf8 tools/test/test_server.py <resource folder>`, `test_grid.py`, `test_showroom.py`, `test_client_gather.py`, `test_client_build.py`, `test_client_free.py`, `test_client_bag.py`, `check_locale.py`, and, with a credentials file, `test_gather.py`, `test_build.py`, `test_objects.py` and `test_bag.py` (`<resource folder> <credentials file>`; they use test tables `sst_*` and remove them).
- Icons: `python tools/make_icons.py` (needs Pillow).
- Release zip: `python -I -X utf8 tools/make_release.py` -> `work/scrap_shelter-<version>.zip`.
- This repository contains no Rockstar game data; prop names are only referenced by name.

## License
MIT (`LICENSE`). Copyright (c) 2026 N.GORO & Claude.
