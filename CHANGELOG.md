# Changelog

All notable changes to this resource. Format: [Keep a Changelog](https://keepachangelog.com/), versions follow [Semantic Versioning](https://semver.org/) (while 0.x, anything may change).

## [0.12.0] - 2026-12-07

### Added
- **Storage box** (item stash): the item `shelter_stash` (recipe: 4 scrap wood + 1 duct tape; icon `shelter_stash.png`) starts free placement of the new wall-material kind `stash` (`Build.Materials.stash`: wood, tier 2, three looks, group `stash`, limit `Build.Limits.stash` = 6, `noPillar`, `snap = false`, its bottom rests on the aimed surface). Aim at it and choose **Open storage**: the server checks that you own the shelter and are within `Build.Stash.Range` (3.5 m) and opens an `ox_inventory` stash named `scrap_shelter_stash_<object id>` (`Build.Stash`: 30 slots, 100 kg). Each box has its own storage, registered when it is placed, at every start and when `ox_inventory` restarts.
- A box with items in it cannot be taken down (`notempty`); when a box is destroyed (fire, later raids) or the shelter is cleared (`/scrap_clearbase`), its contents are cleared.
- Bridge: `Bridge.stashEmpty(id)` / `Bridge.clearStash(id)` (ox_inventory: `GetInventoryItems` / `ClearInventory`). Callback `scrap_shelter:objects:openStash`. New material flags `stash` and `snap = false`. 3 new locale keys.
- **Not done yet**: members' keys (only the owner can open it).

## [0.11.1] - 2026-12-07

### Fixed
- **Sleeping: the character was still not shown on the bag.** The bone-based fitting of 0.11.0 is gone (it could not be trusted: a frozen character's bones may not follow the clip). The **bag's position is the reference** again: the character origin goes to the bag's centre (x, y) and `Bag.Sleep.ZOffset` (now 1.0 m, standing height) above the bag's surface, which is what the lying clip expects (the body then lies on the surface; the old 0.3 m put it inside the bag / ground). The character is also forced visible (`SetEntityVisible`, `ResetEntityAlpha`).
- New `Bag.Sleep.Report` (default on): after you lie down, the body's position, bone offsets, visibility and whether the clip is playing are written to the server log (admins only), so a wrong height can be read off the log. `/scrap_sleeptune <height> [heading]` sets `ZOffset` in game.

## [0.11.0] - 2026-12-07

### Removed
- **Ladders are gone** (the piece `ladder`, the item `shelter_ladder` and its recipe and icon, `Build.LadderControl`, `Build.ClimbAnim`, `Build.ClimbTime`, `/scrap_laddermodel`, `/scrap_climbclip`, `/scrap_climbtest`, the `ladders` set of `/scrap_show`, the grid rules `nolanding` / `blocked`, slot keys `L:...`). A prop spawned by a script is not a real ladder, so it cannot be climbed like the game's own (grab with `F`, climb with `W` / `S`), and no clip we could find plays on its own without leaving the character in a T-pose (tested in game, twice). A ladder already placed in the database is ignored when loading (it is not listed or drawn, and it does not stop anything).
- Consequence: **there is no way up to an upper storey yet.** Pieces for upper storeys still exist (decks, upper pillars and walls), but nobody can reach them. Set `Build.MaxLevels = 1` for a single storey with a roof until another way up exists.
- If you installed 0.10.x into ox_inventory, you can delete `shelter_ladder` from `data/items.lua` and `data/crafting.lua` (and `web/images/shelter_ladder.png`); it does nothing now.

### Fixed
- **The character disappeared when sleeping** (the lying clip puts the body well below the character's origin, so it ended up inside the bag / under the ground). (0.11.0 tried to fit the body from the pelvis bone; replaced in 0.11.1.) You stand on the bag's surface when you get up.

### Changed
- **Open doors close by themselves** after `Build.DoorCloseDelay` (3 s; the server closes them, so it also happens with you standing next to the door, when the owner has left, or after a server restart: a door that was left open starts closed). The client no longer closes doors when you walk away. `0` keeps the old "stay open" behaviour.
- Building mode no longer uses `R` (it only turned ladders).

## [0.10.2] - 2026-12-07

### Changed
- **Doors are pushed open** (like a normal house door) instead of opening when you come near: walk into your own door (hold the forward key against it, `Build.DoorPush`) and it opens. It **swings away from you, so it opens from either side** (new door state 2 = open to the other side; 0 closed, 1 open to the side `Grid.doorSide` calls positive). It closes when you walk more than `CloseDistance` (3 m) away. Other players get "Only the owner can open this door" (at most every 5 s). The "Open / Close" ALT options are hidden while this is on.
- **Ladders work like the game's own**, with no automatic climbing: stand in front of a ladder (or at its edge on the upper floor, facing it) and a hint appears; `F` grabs it, `W` / `S` climb up / down at `Build.LadderControl.Speed` (0.9 m/s), you step off by yourself at the top or bottom, and `F` or jump lets go (you stay at that height and fall). The ALT "Climb up / down" options are hidden while this is on; `LadderControl.Enabled = false` brings back the ALT menu with the progress bar.
- `Build.ClimbAnim` now defaults to `nil`: the game's `laddersbase` clips left the character in a **T-pose** when played on their own (reported twice in game; restarting the clip did not help), so by default you stay upright and glide along the ladder. When a clip is set, it is played while you climb and paused (speed 0) while you hold still.
- The door callback `scrap_shelter:build:door` takes an optional wanted state (`0`, `1` or `2`): asking for the state it already has does nothing (no write, no broadcast), so automatic open / close requests cannot flip a door the wrong way. Without it, it still toggles.
- `Grid.partWorld` takes an opening ratio from -1 to 1 (negative = the other way); new `Grid.doorSide(piece, cell, x, y)`.

### Added
- `/scrap_climbtest` (client only): plays a list of candidate ladder clips one after another (3 s each; shows the number, dictionary, clip and whether it started; Backspace stops) so you can tell which one looks right. `/scrap_climbclip <dict> <up> [down]` tries one clip while climbing; put the one that works into `Build.ClimbAnim`.
- The sleeping animation is restarted if it stops while you sleep.

## [0.10.1] - 2026-12-07

### Changed
- (Replaced in 0.10.2.) Doors opened by themselves when you came near and ladders climbed by walking up to them; the climb restarted its clip whenever it stopped. Both were wrong: see 0.10.2.

## [0.10.0] - 2026-12-07

### Added
- **Sleeping**: choose **Sleep** on your own sleeping bag (aim with ALT; within `Bag.Sleep.Range`, the server checks the owner and the distance). The screen fades, you lie down on the bag (the game's `amb@world_human_sunbathe@male@back@base` animation; the `WORLD_HUMAN_SUNBATHE_BACK` scenario if it does not play) and your **health recovers little by little** (`Bag.Sleep.HealPerSecond`, default 2 per second, up to full). `E` gets you up; taking damage, dying or losing the bag also wakes you. While you sleep, ox_target, building and picking up are off. `Bag.Sleep.WakeWhenFull = true` makes you get up by yourself when health is full. `/scrap_sleeptune <height> [heading]` tries another lying height / heading in game (`Sleep.ZOffset` / `HeadingOffset` in the config). Event `scrap_shelter:client:woke` (reason) for other resources.
- New client file `client/sleep.lua`; server callback `scrap_shelter:bag:sleep`; 7 new locale keys.

### Changed
- **Ladders climb like normal ladders**: you face the ladder and play the game's ladder animation (`laddersbase` `climb_up` / `climb_down`) while moving up or down smoothly over `Build.ClimbTime` (now 3.6 s), then step onto the ceiling (or the ground). If the animation cannot play (dictionary missing, clip did not start, `Build.ClimbAnim = nil`) the old progress bar + move is used. Dying or entering a vehicle stops the climb.
- **Doors swing like normal doors**: the leaves turn smoothly around the hinge over `Build.DoorSwingTime` (700 ms, eased) instead of jumping. Reversing mid-swing turns back from the current angle. `0` makes it instant again. `Grid.partWorld` now also takes an opening ratio from 0 to 1 (`true` / `false` still work).

## [0.9.2] - 2026-12-07

### Changed
- **The look no longer changes by itself.** Before, a random look was picked each time and the next one always differed. Now it starts on look 1, never changes on its own (not even after placing), and only `R` moves to the next look. The look you chose is **remembered per kind** (also after reconnecting; client KVP `scrap_shelter:look:<kind>`) and used next time. A remembered number larger than the number of looks (after a config change) falls back to 1.

### Verified
- A shelter made only of cardboard floors can use every other piece: doors (south / west edges; not far edges), pillars (all four corners), pallet ceilings with pillars, ladders (to a ceiling over the invisible cell), upper-storey pillars and roofs, free walls (wood / tin near a pillar, cardboard up to one cell), grid floors on and next to the cell, taking pieces down in a safe order, restart, `/scrap_clearbase` (`test_objects` section 12, `test_client_free` section 12).

## [0.9.1] - 2026-12-07

### Fixed
- **Pillars could not be placed in a shelter made only of cardboard floors** (the grid rules saw no floor). A free cardboard floor now defines an **invisible cell**: the grid cell its centre is in counts as a floor for the grid rules, so pillars can stand at that cell's four corners, a (pallet) ceiling can go on it with pillars, a grid floor can be placed on it or next to it, and so on. Several sheets in the same cell make one invisible cell; it does not count towards the shelter's size (that is still two sheets = one cell). While you are in grid build mode the invisible cells are drawn as a faint white square. A cardboard floor cannot be taken down while pieces rely on its invisible cell.

## [0.9.0] - 2026-12-07

### Changed
- **Cardboard floors and ceilings are free-placed** (they looked odd tiled into grid cells): the grid pieces `floor_card` / `ceiling_card` are gone; the items `shelter_floor_card` / `shelter_ceiling_card` now start free placement (kinds `cardfloor` / `cardroof` in `Config.Build.Materials`). A sheet lies flat where you aim, any direction, overlapping allowed; `R` changes the look (two different sheets). The roof starts 2.1 m above the aimed point (`Ctrl` + wheel adjusts).
- **A cardboard floor can start a shelter**: with no shelter yet, the first free cardboard floor creates it (its ground height is the aimed point; same checks as the first grid floor, and not inside another player's range). A shelter made only of cardboard floors has no grid pieces: free floors are **anchors** (walls and roofs may be placed within `Build.AnchorRadius` = 2.2 m of a floor's centre), and a grid floor can still be added later as the "first" grid piece. Taking down a floor that other pieces rely on is refused; when the last piece is gone the shelter is removed (an empty shelter is not kept).
- **Shelter size for the pillar rule**: grid floors + half the free cardboard floors (rounded up): two cardboard sheets = one cell. A cardboard wall / roof needs no pillar up to one cell. Floors never need pillars.
- New limits `Build.Limits.floor` (40) and `roof` (30).
- **Door**: the default door is now a single fence panel (`prop_fncwood_07a`, hinged at its corner), fitted from its measured size. The real door props tried so far (24 candidates, all measured fine) were **not drawn** when placed, so they cannot be used; the two-board door remains as the fallback (`fit = nil`). `/scrap_show gates` lines up fence gates to try with `/scrap_doormodel`.
- Objects sent to clients carry `z0` (the shelter's ground height).

## [0.8.1] - 2026-12-07

### Fixed
- **Ladders could hardly be placed**: the lower cell was taken from the aimed point, so aiming at the wall / ceiling you wanted to climb (which lies in the *upper* cell) never worked, and aiming high on a wall picked the wrong storey. Now the ladder leans on the **nearest edge** to the aimed point; the upper cell is on the side the camera looks at (`R` = the other side); the storey is the one you stand on.

### Changed
- **`R` changes the look again** in free placement (wall / sleeping bag): the random pick was not always the one you wanted. The hint shows the look number (`2/5`). The pick is still random each time and the next one differs.

## [0.8.0] - 2026-12-07

Toughness and fire (the groundwork for raids).

### Added
- **`server/damage.lua`**: toughness (`hp`) per piece / wall and one entry point to hurt or destroy them (`Damage.hit`, `Damage.destroy`; fire uses it, raids will). Destroying skips the support checks and returns no item; when the last piece of a shelter is destroyed, the shelter and its walls are cleared. `hp` is kept in memory (a restart restores it).
- **Fire** (`server/fire.lua`, `client/fire.lua`): cardboard and wood (`Fire.BurnTime`: 20 s / 60 s from full toughness) burn; metal does not. Fire starts from explosion events the server sees (`explosionEvent`: molotov, petrol pump, car, flare, flame, gas...; `Fire.IgniteTypes`) near a flammable piece, spreads to flammable pieces within 2.5 m after 4 s (cardboard) / 12 s (wood), and is put out by water / extinguisher explosions. Clients show the game's script fire at the burning piece (at most `Fire.MaxVisual` per client, within `Fire.ShowDistance`); newly connected clients get the list of burning pieces. Clients never report fires.
- `/scrap_ignite` and `/scrap_ignite off` (admin): set the nearest flammable piece on fire / put out fires within 12 m.
- `Build.destroy` / `Objects.destroy`: removal without a player, item or support check.
- Tests: `test_fire` (55, real MariaDB), `test_client_fire` (18).

### Decided
- **Bullet penetration is not scripted**: whether a bullet goes through is left to the game's collision material of each model.

## [0.7.0] - 2026-12-07

### Changed
- **Stairs are gone; ladders instead** (the stairs were far too big: two cells, 4 m). The piece kind `stairs` / item `shelter_stairs` are replaced by `ladder` / `shelter_ladder`. A ladder leans on the edge between a lower cell and the next cell (the direction you face when placing: `R` turns it), whose ceiling (the floor of the next storey) it reaches. Rules: a ceiling on the upper cell (`nolanding`), no ceiling above the lower cell (`blocked`), the lower cell needs a walkable floor from the second storey up (`nofloor`); one ladder per edge per storey (slot `L:`). A cardboard roof does not count as the ceiling it leans on.
- **Climbing**: aim at a ladder and choose *Climb up* / *Climb down* (the one that fits your height is offered; a progress bar of `Build.ClimbTime` ms, then you are moved to the cell above / below). Anyone can use a ladder (locks come with M3d).
- **Looks**: `Config.Build.Pieces.ladder.fit = { model = 'prop_byard_ladder01' }` reads the model's size from the game and stands it in front of the edge (only a standing ladder, 1.8-4 m tall and at most 1.6 m wide, is used); otherwise two rails made of planks are shown. `/scrap_laddermodel <model>` (admin) swaps the model of the placed ladders on your client; `/scrap_show ladders` lines up candidates (their size goes to the server log).
- `Build.Envelope` no longer counts stairs; the `S:` slots and the `stairParts` helper are gone. Existing databases need no change (no stairs had been built).
- Tests: `test_grid` (2204), `test_build` (163), `test_client_build` (166) cover the ladder rules, the slots, placing, climbing and the model fit.

## [0.6.1] - 2026-12-07

### Changed
- **The key that changed the look (`R`) is gone**: the look is picked at random each time you place a wall or a sleeping bag, and the next one is always a different look. `R` does nothing in free placement (it still turns the stairs in the grid build mode). The on-screen hint no longer shows a look number.

## [0.6.0] - 2026-12-07

Materials of different strength, looks, the pillar rule, and the sleeping bag.

### Added
- **Three wall materials of rising strength**: cardboard (`tier` 1) < wood (2) < tin / metal (3, new: item `shelter_wall_tin`, kind `tin`). Every material, and the floors / ceilings, has `tier` and `hp` in `config.lua` (the toughness is not used yet: it is there for raids, which come later).
- **Looks (variants)**: each material has several (cardboard: two flat sheets, a box pile, two boxes; wood: five fence / plank looks; metal: metal sheets and scrap boards). The choice is stored (`scrap_objects.v`, migration 5) and shown to everyone. A prop can be stood up automatically (`stand = true`), and its facing, centre and bottom are measured from the game, so a prop whose origin is a corner still lands where you aim.
- **Pillar rule for walls**: a wall needs a pillar within `Build.PillarReach` (2.2 m, same storey). Cardboard walls need none in a shelter of one floor cell (`Build.PillarlessCells`); bigger shelters need pillars for cardboard too. Wood and metal always need one. `Build.WallsNeedPillars = false` turns it off.
- **Cardboard ceiling** (`ceiling_card`, item `shelter_ceiling_card`): a roof that needs no pillars in a one-cell shelter. It is only a roof (weak): it is not the floor of an upper storey and does not count as a stairs landing.
- **Sleeping bag** (`sleeping_bag`): place it anywhere (not in another player's shelter range or a no-build circle), one per character (a new one replaces the old; the row is stored in `scrap_bags`, migration 6). **After you die, press `E` to wake up at it** (`client/bag.lua`; the server checks the player's health, spaces respawns by `Respawn.Cooldown` and answers with the bag's position, or `Respawn.Fallback`). Aim at yours to pick it up (it returns as the item). Off automatically when `qbx_medical` is running.
- Items, recipes and icons: `shelter_ceiling_card`, `shelter_wall_tin`, `sleeping_bag` (`install/ox_inventory/`).
- Tests: `test_client_bag` (16), `test_bag` (56, real MariaDB), and more in `test_objects` (109), `test_client_free` (122), `test_grid` (2207).

### Changed
- Free placement puts the **centre** of the prop's box on the aimed point (the origin may be anywhere).
- `/scrap_give` also gives the wall items and the sleeping bag.

## [0.5.1] - 2026-12-07

Fixes after the first test in the game.

### Fixed
- **Switching build items**: using another building item (a floor, a pillar, a wall ...) while a build mode is open now switches to it quietly. Before, the first mode stayed (placing a pillar after a floor kept placing floors). The mode loops carry a token so a switch never leaves an old loop running (the wheel step could have doubled).
- **Placed pieces could be searched for materials**: ox_target's model option for gathering also attached to the pallets / cardboard pieces the resource itself placed. Entities the resource creates (pieces, free-placed walls, previews) are now excluded.
- **The house door was not shown** when `v_ilev_fa_frontdoor` was used: the door goes back to the board double door by default (`Config.Build.Pieces.door.fit = nil`). To try a real door model, `/scrap_doormodel <model>` (admin) swaps the model of the placed doors on your client only (`off` = board door, no name = show the current one) and sends the model's size to the server log. `/scrap_show doors` lines up many candidate door props (ordinary `prop_` models from a public list, which spawn reliably).

### Changed
- **Taking a piece or a wall down no longer returns the item** (it is destroyed).
- Tests: `test_client_build` (147), `test_client_free` (82), `test_build` (163), `test_objects` (77).

## [0.5.0] - 2026-12-07

Milestone M3b: **free-placed walls** (the "semi-free" building design: the frame stays on the 2 m grid, walls go anywhere around it).

### Added
- **Free placement of walls**: using a wall item (`shelter_wall` = boards, `shelter_wall_card` = cardboard) starts a free placement mode. A translucent wall follows your aim; mouse wheel turns it (`Shift` = 1 degree steps, otherwise 5), `Ctrl` + wheel changes the height (-0.5 to +2.4 m), `G` turns snapping to the grid lines on or off (on: within 0.6 m of a grid line the wall moves onto the line and lines up with it), `E` places, `Backspace` cancels. Walls may overlap. The tilt that stands a prop up is fixed per kind (the cardboard sheet is stood up by 90 degrees); only the yaw is chosen by the player. The bottom of the tilted prop is measured in the game, so it sits on the aimed point.
- Server checks (`server/objects.lua`): a shelter of your own; within `Build.Envelope` (1.5 m) of your floors / decks / stairs, on the right storey; outside every other player's range (the same distance); outside no-build circles; near you; at most `Build.Limits.wall` (150) per shelter; the item; the same rate limit and "one thing at a time" lock as the frame. Positions are stored as integer millimetres and yaw as integer tenths of a degree.
- Taking a wall down (owner only, ox_target): the item comes back. A frame piece cannot be taken down if it would leave a wall out of range.
- Database migration 4: table `scrap_objects` (`id`, `base_id`, `kind`, `x`, `y`, `z`, `rz`). `/scrap_clearbase` also clears them.
- Config: `Build.GridWalls`, `Build.Envelope`, `Build.Limits`, `Build.Materials` (kinds `board` and `card`).
- `Grid.Free.near` and `Grid.Free.nearestLine` in `shared/grid.lua` (the range rule is shared by client and server).
- Tests: `test_objects` (77, real MariaDB), `test_client_free` (75), `test_grid` (2174).

### Changed
- **New grid walls can no longer be placed** (`Build.GridWalls = false`, the S8 decision of the design): the `wall` / `wall_card` piece kinds are refused with a message; grid walls that are already placed stay and can be taken down. Set `Build.GridWalls = true` to go back to the old behaviour (the wall items then start grid build mode again). Doors, pillars, floors, ceilings and stairs stay on the grid.
- The wall item descriptions in `install/ox_inventory/` now describe free placement.

## [0.4.1] - 2026-12-07

### Changed
- **The door is now a real house door**: `Config.Build.Pieces.door.fit` names a leaf model (default `v_ilev_fa_frontdoor`, whose hash matches the front door of a house in a public door list). The client reads the model's size from the game (`GetModelDimensions`) and builds a double door from it at run time: hinges at both ends of the 1.92 m edge, leaf thickness centred on the edge, bottom at wall level; a leaf wider than about 1.15 m becomes a single leaf. The model's origin can be anywhere (the box is used) and a leaf whose width runs along the model's y axis is turned. If the model is missing, will not load or has odd dimensions, the old board door (`parts`) is used; `fit = nil` always uses it. The build-mode preview uses the same parts. The result is chosen once per client start and printed to the console.
- Tests: `test_client_build` (133) covers the fitting for three kinds of model origin, a single wide leaf, the fall-back cases, opening / closing, and the preview.

### Not verified in the game
- That `v_ilev_fa_frontdoor` can be created as a prop, how it looks and which side the handle is on. Run `/scrap_show doors` to compare candidates and change `fit.model`.

## [0.4.0] - 2026-12-06

Milestone M3a: **the frame** (pillars, storeys, stairs). First step of the semi-free building design: the frame (pillars, floors, ceilings) stays on the 2 m grid; free-placed walls and interior come next.

### Added
- **Pillars** (`pillar`, item `shelter_pillar`): a post made of lumber, placed on a grid *vertex* (a corner shared by four cells). It needs one of your floors around it (or a deck at that level) to stand on.
- **Storeys**: a ceiling is now also the **floor of the next storey** (the deck, made of pallets: its top is exactly one `LevelHeight` = 2.4 m above the floor below, so it can be walked on). Up to `Build.MaxLevels` (3) storeys. A deck needs at least `Build.MinPillars` (2) pillars at its corners and a walkable surface below it. Floors, walls, doors and pillars can be built on a deck. Aim from above to build on the upper storey; the preview shows the storey.
- **Stairs** (`stairs`, item `shelter_stairs`): pallet steps over two cells (2 x 4 m) that climb one storey. The upper end needs a deck (a landing) beyond it. Press `R` to turn the stairs (four directions); they otherwise face the way you look. The cells under the stairs are reserved (a ceiling cannot be put there).
- `Build.LevelHeight`, `Build.MaxLevels`, `Build.MinPillars` in `config.lua`.
- `/scrap_show doors`: lines up candidates for a house-style door (leaf-only models such as `v_ilev_fa_frontdoor`, whose hash matches the front door of a house in a public door list; the rest are by name from memory and reported as missing if they are not in the game), to pick a better door than the frame model.
- Database migration 3: a `lvl` column (storey, default 0) on `scrap_pieces`. Existing shelters keep working; old ceilings that have no pillars stay where they are.
- Items `shelter_pillar` and `shelter_stairs`, their recipes (the workbench now crafts eight pieces) and icons in `install/ox_inventory/`. The piece items `shelter_floor` (pallets), `shelter_wall` (boards) and `shelter_ceiling` (deck / upper floor) have better names and descriptions.
- Tests: `test_grid` (2154), `test_build` (164, real MariaDB), `test_client_build` (100) cover storeys, pillars, stairs and the migration.

### Changed
- Taking a piece down: a piece cannot be taken down while another piece still depends on it (a floor under a wall / pillar / deck, a deck under a pillar or the storey above, a pillar under a deck). Old ceilings built without pillars do not block anything.
- Slots of the pieces in the database now include the storey (storey 0 keeps the old format, so existing rows are unchanged).

## [0.3.1] - 2026-12-06

### Changed
- **The door is bigger**: it is now a double door (two board leaves, 0.96 m each) that opens almost the whole 2 m edge (1.92 m). The left leaf is hinged at the left end and swings clockwise, the right leaf at the right end and swings counter-clockwise, both to the same side. The frame model and the side boards are gone (the frame was too narrow).
- A part's `hinge` can now have an `angle` (degrees, default 90; negative = clockwise).

## [0.3.0] - 2026-12-06

### Added
- **Material variants**: cardboard can now be a floor and a wall. New piece kinds `floor_card` (flat cardboard sheets) and `wall_card` (cardboard boxes stacked 2 x 3), with items `shelter_floor_card` and `shelter_wall_card` (items, recipes and icons in `install/ox_inventory/`). Kinds have a `shape` (`floor` / `ceiling` / `wall` / `door`): placement rules, connection and the one-piece-per-slot rule follow the shape, so materials can be mixed freely and a cell still holds one floor.
- The door leaf (`prop_rub_planks_03`) swings on its hinge: parts can have `hinge` + `pivot`, and rotate around the pivot (position and heading), not only in place.
- `jz` on a part: a tiny height offset by position parity, so overlapping walls do not flicker at corners.

### Changed
- **The floor is now made of pallets** (was flat cardboard), sunk 12 cm into the ground: the surface is 14-16 cm above ground, so there is about 1.9 m of headroom under the ceiling and the doorway step is only a curb. Cardboard floors keep the flat-sheet look.
- **The door** is now a frame (`prop_bs_map_door_01`, a frame-only model that does not move) + a board leaf that swings + two side boards. Before, only the frame was visible.
- Piece names in the locale files: floor (pallets), wall (boards), floor (cardboard), wall (cardboard). Recipes changed: the pallet floor and the board wall are mostly scrap wood.
- Tests: `test_grid` (2093) covers the door geometry (the hinge does not move), the variants and the shapes; `test_client_build` (76) and `test_build` (117) cover the variants.

## [0.2.1] - 2026-12-06

### Added
- Admin command `/scrap_give <item> [count] [player id]` for testing: gives one of this resource's own items (the loot items and the four pieces) without gathering. There is no standard ox_inventory / Qbox command to give items in this setup.

## [0.2.0] - 2026-12-06

Milestone M2: **craft and build**.

### Added
- Building: use a piece item (`shelter_floor`, `shelter_wall`, `shelter_ceiling`, `shelter_door`) to enter build mode. A translucent preview follows your aim (green = allowed, red = not, with the reason); `E` places, `Backspace` cancels. Pieces snap to a 2 m world grid (floor / ceiling = cell, wall / door = cell edge). One shelter per character, up to `Build.MaxPieces`; the first floor sets the shelter's ground height.
- Server-side checks for every placement: piece kind, integer grid position, distance, ground height of the first floor, no-build circles, same-slot exclusion (also enforced by a `UNIQUE` key), connection to your own floors (first piece must be a floor; walls / doors need a floor beside the edge; a ceiling needs a floor), piece limit, and the item. Failed saves are rolled back; two actions cannot interleave.
- Take a piece down (owner only; returns the item; a floor that still supports a wall / door / ceiling cannot be taken down) and open / close doors (owner only; the door swings on its hinge; the state is saved).
- Pieces are made of several props each (`Config.Build.Pieces`, based on the sizes and origins measured in game): floor = 2 flat cardboard sheets, wall = a fence panel, ceiling = 2 pallets, door = a hinged door with two side boards. Shown only near the player; synced to all clients.
- Workbench: `install/ox_inventory/crafting.lua` (ox_inventory standard crafting) and a visible prop (`Config.Bench`). Admin `/scrap_benchpos` prints coordinates; admin `/scrap_clearbase` clears a shelter.
- Database migration 2: `scrap_bases` and `scrap_pieces`. `server/boot.lua` now starts everything in order after the database is ready.
- Part items and four new icons in `install/ox_inventory/`.
- Tests: `test_grid.py` (geometry with the measured sizes, placement rules), `test_build.py` (real MariaDB), `test_client_build.py`; the snippet check now also covers the part items and the crafting bench.

### Changed
- `server/gather.lua` no longer starts the database itself (`Gather.start()` is called from `server/boot.lua`).

## [0.1.1] - 2026-12-06

### Changed
- The dumpsters that ox_inventory already handles with its own *Search Dumpster* (`prop_dumpster_01a`, `02a`, `3a`) are no longer in `Config.Gather.Sources.trash`: they showed two options on the same prop. Use the standard `inventory:dumpsterloot` convar to add materials to them (example in `install/server.cfg.example`).
- The label of the `trash` source is now *Look for scrap in the trash* (ja: ゴミから資材を探す) so it cannot be mistaken for the standard option.
- `/scrap_show gather` no longer lines up the dumpsters.

### Added
- A test that none of the gatherable props is one of ox_inventory's standard dumpsters.

## [0.1.0] - 2026-12-06

First gameplay feature: **gathering** (milestone M1).

### Added
- Search cardboard piles, boxes, pallets, planks, bins and similar props with `ox_target`, get materials after a progress circle. Kinds, prop names, loot, chance and amounts are in `Config.Gather.Sources`.
- Server-side checks: prop kind and model, distance to the reported position, per-prop cooldown (model + position rounded to 0.5 m, shared by everyone, persisted in the database), per-character start limit, search time, inventory room (nothing is given or used up when the inventory is full).
- Database: tables are created and upgraded automatically on start (`Config.TablePrefix`, default `scrap_`; schema version kept in `scrap_meta`). First table: `scrap_gather`.
- `install/ox_inventory/`: items to paste (`cardboard`, `scrap_wood`, `duct_tape`; English and Japanese) with icons made by `tools/make_icons.py`.
- Tests: `test_gather.py` (real MariaDB), `test_client_gather.py`, and a check that the config's loot items match the pasted items.

### Changed
- `check_locale.py` also counts keys used as plain strings (config labels, message tables).

## [0.0.4] - 2026-12-06

### Added
- `/scrap_show cardboard` (flat cardboard and scrap candidates) and `/scrap_show misc` (planks, plywood, mattresses). Names that are not in the game are reported as such.

### Changed
- The usage text and the unknown-set message list all four sets.

## [0.0.3] - 2026-12-06

### Added
- Admin command `/scrap_show [pieces|gather]`: lines up candidate pieces or gatherable props in front of you (local objects, not saved) with name and size labels and a red dot at each model origin, so you can check looks, collision and pivot by walking around. Sizes and the model's min/max box are also written to the server log. Run it again to clear.
- `tools/test/test_showroom.py` (layout maths with the real measured sizes: no overlap at any heading, rows fit, clean-up).

### Changed
- Reports sent to the server log may be up to 160 characters per line (was 120).
- The report is accepted from admins who may use either `/scrap_modelcheck` or `/scrap_show`.

## [0.0.2] - 2026-12-06

Distribution-friendly foundation (no gameplay yet).

### Added
- `bridge/`: framework and inventory differences are isolated here. Qbox (`qbx_core`) is verified against the installed source; QBCore and ESX are experimental (untested); standalone works without a framework. Auto-detects what is started (waits up to 30 s).
- `bridge/inventory_ox_inventory.lua`: items, carry check, stash, "item used" event.
- Admin command `/scrap_modelcheck` is now registered with `lib.addCommand` (`restricted = Config.AdminPrincipal`, default `group.admin`): no extra `add_ace` line is needed.
- Startup check of dependencies (warns when `ox_lib` / `ox_inventory` / `oxmysql` / `ox_target` are missing or older than the tested versions).
- `install/server.cfg.example`, `tools/make_release.py` (release zip), `tools/test/` (mock-based server test, locale check), `CHANGELOG.md`.
- Japanese and English strings in `locales/*.json` (ox_lib standard, `setr ox:locale`).

### Changed
- Language is loaded by `ox_lib 'locale'` in `fxmanifest.lua` (the standard way) instead of calling `lib.locale()` in each script.
- `config.lua` holds only owner-facing settings; the model candidates moved into `client/modelcheck.lua`.
- `/scrap_modelcheck` is now a server command that asks the admin's client to run the check (permission checked on the server, again when the result comes back).

### Removed
- `Config.AdminAce = 'scrap_shelter.admin'` (replaced by the standard `group.admin`).

## [0.0.1] - 2026-12-06

- Kickoff: skeleton and the `/scrap_modelcheck` model check.
