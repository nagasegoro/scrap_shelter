-- scrap_shelter / config.lua
-- サーバーの管理者が触る設定。/ Settings for server owners.
-- 注意: このファイルは、プレイヤーのクライアントにも送られる(shared_script)。パスワード・Webhook の URL などの秘密は、書かない。
-- NOTE: this file is also sent to every client (it is a shared script). Never put secrets (passwords, webhook URLs) here.

-- 階の高さ(m)。1 階の床の面から、上の階の床の面(下の階の天井の上面)まで
local LEVEL_HEIGHT = 2.4

Config = {
    -- true にすると、詳しいログをサーバーのコンソールに出す。/ Verbose logs in the server console.
    Debug = false,

    -- フレームワーク / Framework: 'auto'(起動しているものを自動で選ぶ)| 'qbox' | 'qbcore' | 'esx' | 'standalone'
    --   qbox = 検証済み / verified.  qbcore, esx = 実験的(未検証)/ experimental (untested).
    --   standalone = フレームワーク無し(人は license で区別する。職業は無し)/ no framework (players are told apart by license).
    Framework = 'auto',

    -- インベントリ / Inventory: 'auto' | 'ox_inventory'(いまは ox_inventory だけ / ox_inventory only for now)
    Inventory = 'auto',

    -- 管理者の権限 / Admin permission.
    -- Qbox(と ox_lib)の標準: ACE の「group.admin」。server.cfg に足す行は要らない(コマンドごとの権限は、起動時に ox_lib が自動で足す)。
    -- Qbox / ox_lib standard: the ACE principal `group.admin`. No extra server.cfg line is needed (ox_lib grants each command to it on start).
    -- 別の権限にしたいときは、ここを書き換える(例: 'group.moderator')。/ Change it to use another principal (e.g. 'group.moderator').
    AdminPrincipal = 'group.admin',

    -- データベースの表の名前の頭 / Prefix of this resource's database tables. 英数字と _ だけ。表は、起動時に自動で作られる(SQL を手で流す必要は無い)。
    -- Letters, digits and _ only. Tables are created automatically on start (no manual SQL).
    TablePrefix = 'scrap_',

    -- ---- 建てる(部品を置いて、家(拠点)にする)/ Building (place pieces and make a shelter) --------------------------------------------
    -- 部品は、2 m の格子に合わせて置く(床・天井 = 1 マス、壁・ドア = マスのふち)。1 人が 1 軒(最初の床から始まり、つながった所にだけ置ける)。
    -- Pieces snap to a 2 m grid (floor / ceiling = a cell, wall / door = a cell edge). One shelter per character; it starts with a floor and you can only build onto it.
    Build = {
        Enabled = true,

        Cell = 2.0,             -- 1 マスの大きさ(m)。部品の物の寸法は、これに合わせてある / grid cell size (m); the prop offsets below assume 2.0
        MaxPieces = 60,         -- 1 軒に置ける部品の数 / pieces per shelter
        AimRange = 10.0,        -- 狙える距離(m)/ how far you can aim
        PlaceRange = 14.0,      -- サーバーが許す、自分と置く場所の最大の距離(m)/ max distance between you and the piece (server)
        ZTolerance = 3.0,       -- 最初の床: 申告した地面の高さと、自分の足元の高さの差の上限(m)/ max height difference for the first floor
        WallHeight = 2.1,       -- 壁の高さ(m)。天井は、この高さに置く / wall height (m); the ceiling sits at this height
        LevelHeight = LEVEL_HEIGHT,     -- 1 階ぶんの高さ(m)。上の階の床 = 下の階の天井(の上面)/ height of one storey (m); the floor of the next storey is the deck (ceiling) below
        MaxLevels = 3,          -- 最大の階の数(天井 = 上の階の床は、0〜MaxLevels-1 階に置ける。いちばん上の天井が屋根)/ maximum number of storeys
        MinPillars = 2,         -- 天井(上の階の床)を置くのに要る、マスの角の柱の数(0〜4)/ pillars needed at the corners of a ceiling (deck) cell
        RenderRadius = 120.0,   -- この距離より近い部品を出す(m)/ pieces closer than this are shown
        DespawnRadius = 150.0,  -- この距離より遠い部品を消す(m)/ pieces farther than this are removed
        GhostAlpha = 150,       -- 置く前の半透明の濃さ(0〜255)/ opacity of the preview
        DismantleTime = 2500,   -- 解体にかかる時間(ミリ秒)/ time to take a piece down (ms)
        -- ドアは、前進キーで押して開ける(ふつうの家のドアのように、ぶつかると開く)。人がいる側と反対へ開く(どちらからでも開く)。少したつと、ひとりでに閉まる(DoorCloseDelay)。ALT は要らない。
        -- 開け閉めできるのは持ち主だけ(ほかの人には、「持ち主だけ」と出る。鍵と仲間は、のちの段階)。Enabled = false で、ALT の選択に戻る。
        -- Doors are pushed open by walking into them (like a normal house door) and swing away from you, so they open from either side. They close by themselves a few seconds later (DoorCloseDelay). No ALT.
        -- Only the owner can open them. Enabled = false brings back the ALT menu.
        DoorPush = { Enabled = true, Reach = 0.75, HalfSpan = 1.0, Dwell = 150, FaceAngle = 60.0, LockedNotice = 5000 },
        -- 開いたドアは、この時間(ミリ秒)のあとに、ひとりでに閉まる(ドアのそばにいても閉まる。持ち主が遠くへ行っても・いなくなっても、開けっ放しにならない)。サーバーが閉める。0 = 閉まらない
        -- An open door closes by itself after this many ms (even with you standing next to it; never left open if the owner leaves). The server closes it. 0 = stays open.
        DoorCloseDelay = 3000,
        DoorSwingTime = 700,    -- ドアが、開く・閉まるまでの時間(ミリ秒。ゆっくり回る)/ time for a door to swing open or shut (ms)

        -- 建てられない場所(円)。{ x = , y = , radius = }。例: スポーン地点・病院・警察署の周り / no-build circles. Example: spawn points, hospital
        Forbidden = {},

        -- ---- 壁材(自由に置く物)/ Wall materials (placed freely) ----------------------------------------------------------------------
        -- 骨組み(床・柱・天井・階段・ドア)は 2 m の格子。壁は、骨組みのまわりに、自由に置く(重なってよい)。
        -- The frame (floors, pillars, ceilings, doors) is on the 2 m grid. Walls are placed freely around it (they may overlap).
        -- false = 格子の壁(wall・wall_card)を、新しく置けない(置いた分は、残る・外せる。壁のアイテムを使うと、自由配置になる)。true = 前の方式(格子の壁)にもどす。
        -- false = new grid walls (wall / wall_card) cannot be placed any more (placed ones stay and can be taken down); using the wall items starts free placement. true = the old grid walls.
        GridWalls = false,

        Envelope = 1.5,         -- 壁材は、骨組みの外側のこの距離(m)以内にだけ置ける(階ごとの高さも見る)/ free pieces must be within this distance (m) of your frame
        Limits = { wall = 150, floor = 40, roof = 30, stash = 6 },        -- 1 軒に置ける、自由配置の物の数(グループごと。壁材 = wall。内装は、あとで足す)/ free pieces per shelter, per group
        AnchorRadius = 2.2,     -- 自由に置いた「床」(段ボールの床)も、壁・天井の足場になる。床の中心から、この距離(m)以内 / free floors (cardboard) also anchor walls and roofs: within this distance (m) of a floor's centre

        -- 柱の規則(2026-12-07): 壁は、柱が近くに無いと置けない。ただし、段ボール(強度 1)の壁・天井は、1 マスの拠点(床が PillarlessCells 枚まで)なら、柱が無くても置ける。
        --   2 マス以上の拠点は、段ボールも、柱が要る。木・金属(強度 2 以上)は、いつも柱が要る。柱が要る壁は、柱から PillarReach m 以内(同じ階)に置く。
        -- Pillar rule: a wall needs a pillar nearby. Cardboard (tier 1) walls / roofs may go without in a shelter of at most PillarlessCells floor cells (two free cardboard floor sheets count as one cell); bigger shelters need pillars for cardboard too.
        --   Wood and metal (tier 2+) always need one. A wall that needs a pillar must be within PillarReach m of one (same storey).
        PillarlessCells = 1,
        PillarReach = 2.2,
        WallsNeedPillars = true,            -- false にすると、壁に柱の規則を使わない(試験用)/ false = walls never need pillars (for tests)

        -- 壁材の種類(キー = 種類。12 文字まで。データベースの列): item = アイテム(使うと自由配置に入る。置くと 1 つ減る)、label = 名前(言語ファイルのキー)、group = 上限のグループ、
        --   tier = 強度(1 = 段ボール・2 = 木・3 = 金属。柱の規則と、のちの襲撃(レイド)で使う)、hp = 壊れにくさ(いまは使わない。のちのレイド用)、pillarless = 1 マスの拠点なら柱が要らない、
        --   variants = 見た目の違い(R で切り替える。選んだ番号は、種類ごとに覚える。どれも同じ強度)。1 つの variant: model = 物、pitch / roll = 立てる傾き(度)、stand = true = 平らな物を、ゲームの寸法を見て、自動で立てる
        --   (向きと中心・底の高さは、ゲームの寸法から、自動で測る)
        -- Kinds of wall material: item = the item, label = locale key, group = limit group, tier = strength (1 cardboard, 2 wood, 3 metal; used by the pillar rule and later by raids), hp = toughness (unused yet; for raids),
        --   pillarless = needs no pillar in a one-cell shelter, variants = looks (R cycles through them and the choice is remembered per kind; all have the same strength): model, pitch / roll = tilt that stands it up (degrees),
        --   stand = true = stand a flat prop up automatically by looking at its measured size. The facing, centre and bottom are measured from the game.
        Materials = {
            cardfloor = {       -- 段ボールの床(強度 1。自由配置。2026-12-07: マスの中に並べると変なので)。家の最初の部品にもなれる(startsBase)。床 2 枚 = 1 マスぶんと数える
                item = 'shelter_floor_card',
                label = 'piece_floor_card',
                group = 'floor',
                tier = 1,
                hp = 60,
                floor = true,           -- 家の「足場」になる(壁・天井を、この近くに置ける)・柱は要らない
                noPillar = true,
                startsBase = true,      -- 家が無いときに置くと、そこが家の地面の高さ(z0)になる
                variants = {
                    { model = 'prop_rub_cardpile_06' },        -- 平らな段ボール 2.36 x 1.48 x 0.06
                    { model = 'prop_rub_cardpile_05' },        -- 平らな段ボール 2.12 x 1.70 x 0.11
                },
            },
            cardroof = {        -- 段ボールの天井(屋根。強度 1。自由配置)。置くとき、はじめは壁の高さ(lift)。1 マスの拠点なら、柱が無くても置ける
                item = 'shelter_ceiling_card',
                label = 'piece_ceiling_card',
                group = 'roof',
                tier = 1,
                hp = 60,
                pillarless = true,
                lift = 2.1,
                variants = {
                    { model = 'prop_rub_cardpile_06' },
                    { model = 'prop_rub_cardpile_05' },
                },
            },
            stash = {           -- 収納箱(強度 2 = 木。自由配置。柱は要らない。吸い付かない。底が、狙った面に着く)。開けると ox_inventory の収納
                item = 'shelter_stash',
                label = 'piece_stash',
                group = 'stash',
                tier = 2,
                hp = 200,
                noPillar = true,
                snap = false,
                stash = true,
                variants = {
                    { model = 'prop_box_wood02a' },                          -- 木箱
                    { model = 'prop_box_wood01a' },                          -- 木箱(別の形)
                    { model = 'prop_cardbordbox_04a' },                      -- 段ボール箱 0.96 x 0.70 x 0.69
                },
            },
            card = {            -- 段ボールの壁(強度 1)
                item = 'shelter_wall_card',
                label = 'piece_wall_card',
                group = 'wall',
                tier = 1,
                hp = 60,
                pillarless = true,
                variants = {
                    { model = 'prop_rub_cardpile_05', pitch = 90.0 },        -- 平らな段ボール 2.12 x 1.70 x 0.11(立てて、幅 2.12 x 高さ 1.70)
                    { model = 'prop_rub_cardpile_06', pitch = 90.0 },        -- 薄い段ボール 2.36 x 1.48 x 0.06
                    { model = 'prop_boxpile_07d' },                          -- 段ボール箱の山 2.98 x 1.58 x 1.55
                    { model = 'prop_cardbordbox_04a' },                      -- 段ボール箱 0.96 x 0.70 x 0.69
                    { model = 'prop_cardbordbox_05a' },                      -- 段ボール箱(別の形)0.67 x 0.86 x 0.47
                },
            },
            board = {           -- 木の壁(強度 2)
                item = 'shelter_wall',
                label = 'piece_wall',
                group = 'wall',
                tier = 2,
                hp = 300,
                variants = {
                    { model = 'prop_fncwood_16a' },                          -- 柵の板 2.16 x 0.31 x 2.13
                    { model = 'prop_fncwood_07a' },                          -- 柵の板 1.95 x 0.10 x 1.93(原点は左下の角)
                    { model = 'prop_fncwood_16b' },                          -- 柵の板(別の形。寸法は、ゲームから測る)
                    { model = 'prop_fncwood_16c' },
                    { model = 'prop_rub_planks_03' },                        -- 幅の広い板 0.96 x 0.05 x 2.48
                    { model = 'prop_fncwood_01a' },
                },
            },
            tin = {             -- トタン・金属の壁(強度 3)
                item = 'shelter_wall_tin',
                label = 'piece_wall_tin',
                group = 'wall',
                tier = 3,
                hp = 1000,
                variants = {
                    { model = 'prop_metal_plates01', stand = true },         -- 金属の板(寸法は、ゲームから測る。平らなら、立てる)
                    { model = 'prop_metal_plates02', stand = true },
                    { model = 'prop_rub_scrap_03' },                         -- 板状のスクラップ 2.24 x 0.29 x 2.73
                    { model = 'prop_rub_scrap_05' },                         -- 板状のスクラップ 2.26 x 0.35 x 2.73
                },
            },
        },

        -- 収納箱(アイテム用のスタッシュ。ox_inventory の stash)。置いた箱ごとに別の収納(中身は、箱ごと・サーバーを再起動しても残る)。開けられるのは、いまは持ち主だけ(鍵と仲間は、のちの段階)。
        --   Slots = 枠の数・Weight = 入れられる重さ(グラム)・Range = 開けられる距離(m)。中に物が入っている箱は、解体できない(先に出す)。火などで壊れると、中身は燃えて無くなる。
        -- Storage box (an ox_inventory stash per placed box; contents survive restarts). Only the owner can open it for now. A box with items in it cannot be taken down; if it burns, the items are lost.
        Stash = { Slots = 30, Weight = 100000, Range = 3.5 },

        -- 部品の「種類」(下の名前)ごとに: item = 部品のアイテム、label = 名前(言語ファイルのキー)、shape = 形('floor' | 'ceiling' | 'wall' | 'door'。省略すると、種類の名前と同じ)、
        --   parts = 組み合わせる物。x / y / z = 部品の基準点からのずれ(m。z は地面から)、h = 向き(度)、hinge = ドアの蝶番(開くと 90 度回る。pivot = 回る軸の位置)、jz = 重なる所のちらつき避け
        -- 種類は「材質の違い」: 同じ形(shape)の種類は、置く規則・場所が同じ(同じマスに、床は 1 つ。パレットの床も、段ボールの床も、つなげる相手になる)。種類の名前は 12 文字まで(データベースの列)。
        -- 基準点: 床・天井 = マスの中心 / 壁・ドア = ふちの中心(ふちが y 方向なら、全体を 90 度回す)
        -- 数字は、/scrap_show で測った、物の寸法と原点から決めた(doc/scrap_shelter.md 2.6〜2.9)。見た目は、遊んで直す。
        -- Each piece KIND (the key) is a material variant: item = the part item, label = a locale key, shape = 'floor' | 'ceiling' | 'wall' | 'door' (defaults to the kind), parts = the props that make it up.
        -- Kinds with the same shape share the placement rules and slots (one floor per cell, whatever it is made of). Kind names: 12 characters at most (database column).
        -- x / y / z = offset from the anchor (z above ground), h = heading offset, hinge = swings with the door (around pivot), jz = tiny height offset to avoid z-fighting where walls overlap.
        Pieces = {
            floor = {           -- パレットの床
                item = 'shelter_floor',
                label = 'piece_floor',
                tier = 2, hp = 300,        -- 強度(1 = 段ボール・2 = 木・3 = 金属)と壊れにくさ。いまは、柱の規則の判定だけ。hp は、のちのレイド用
                parts = {       -- パレット 2 枚(少しずらして重ねる)。厚さ 0.26 m を、地面に 0.12 m 埋めて、床の面を地面の 0.14〜0.16 m 上にする(室内の高さを取らない・入口の段差は縁石ほど)
                    { model = 'prop_pallet_01a', x = 0.0, y = -0.225, z = -0.12 },
                    { model = 'prop_pallet_01a', x = 0.0, y = 0.225, z = -0.10 },
                },
            },
            wall = {            -- 板の壁
                item = 'shelter_wall',
                label = 'piece_wall',
                tier = 2, hp = 300,        -- 強度(1 = 段ボール・2 = 木・3 = 金属)と壊れにくさ。いまは、柱の規則の判定だけ。hp は、のちのレイド用
                parts = {
                    { model = 'prop_fncwood_16a', x = -0.01, y = 0.0, z = 0.05 },
                },
            },
            wall_card = {       -- 段ボール箱の壁
                shape = 'wall',
                item = 'shelter_wall_card',
                label = 'piece_wall_card',
                tier = 1, hp = 60,        -- 強度(1 = 段ボール・2 = 木・3 = 金属)と壊れにくさ。いまは、柱の規則の判定だけ。hp は、のちのレイド用
                parts = {       -- 段ボール箱(幅 0.96 x 奥行き 0.69 x 高さ 0.69)を、横 2 つ・縦 3 段に積む(高さ 2.07 m。厚さ 0.69 m)。段ごとに向きを 180 度変えて、積んだ感じにする
                    { model = 'prop_cardbordbox_04a', x = -0.48, y = 0.0, z = 0.0, jz = 0.006 },
                    { model = 'prop_cardbordbox_04a', x = 0.48, y = 0.0, z = 0.0, jz = 0.006 },
                    { model = 'prop_cardbordbox_04a', x = -0.48, y = 0.0, z = 0.69, h = 180.0, jz = 0.006 },
                    { model = 'prop_cardbordbox_04a', x = 0.48, y = 0.0, z = 0.69, h = 180.0, jz = 0.006 },
                    { model = 'prop_cardbordbox_04a', x = -0.48, y = 0.0, z = 1.38, jz = 0.006 },
                    { model = 'prop_cardbordbox_04a', x = 0.48, y = 0.0, z = 1.38, jz = 0.006 },
                },
            },
            ceiling = {
                item = 'shelter_ceiling',
                label = 'piece_ceiling',
                tier = 2, hp = 300,        -- 強度(1 = 段ボール・2 = 木・3 = 金属)と壊れにくさ。いまは、柱の規則の判定だけ。hp は、のちのレイド用
                parts = {       -- パレット 2 枚(少しずらして重ねる)。壁・柱の上に載せる。上面が、LevelHeight(2.4 m)= 上の階の床の面になる(歩ける)
                    { model = 'prop_pallet_01a', x = 0.0, y = -0.225, z = 2.12 },
                    { model = 'prop_pallet_01a', x = 0.0, y = 0.225, z = 2.14 },
                },
            },
            door = {
                item = 'shelter_door',
                label = 'piece_door',
                tier = 2, hp = 300,        -- 強度(1 = 段ボール・2 = 木・3 = 金属)と壊れにくさ。いまは、柱の規則の判定だけ。hp は、のちのレイド用
                -- 家のドア(試験中): 本物の扉の模型を、ゲームから寸法を読んで、観音開き(幅が足りなければ 1 枚)に組む。例: fit = { model = 'prop_michael_door', span = 1.92, bottom = 0.0 }
                --   span = 扉を開けるふちの幅(m)・bottom = 扉の下の端の高さ(地面から。0 = 壁と同じ高さにそろう)。模型が無い・寸法が変なときは、下の parts(板 2 枚のドア)を使う。nil にすると、いつも parts。模型が無い・読み込めないときも parts。
                --   v_ilev_fa_frontdoor は、置いても表示されなかった(2026-12-07 実機)。模型は、ゲーム内で /scrap_doormodel <モデル名> で、置いたドアを差し替えて試せる(/scrap_show doors で、候補の見た目を見る)。
                -- A house door (experimental): a real leaf model, fitted at run time from its measured size (two leaves, or one if wider). `nil` (default) = the board door in `parts`, which always shows.
                --   In game, `/scrap_doormodel <model>` swaps the model of the placed doors so you can try candidates (`/scrap_show doors` lines them up).
                fit = { model = 'prop_fncwood_07a', span = 1.92, bottom = 0.0 },       -- 柵の板 1.95 x 0.10 x 1.93(原点は左下の角 = 蝶番の側)。実機で、ドアの模型(prop_door_01 など)は、置いても描かれなかったので、描かれることが分かっている柵の板を、1 枚の扉にした。
                parts = {       -- 観音開き(両開き)の扉。扉の板(prop_rub_planks_03。幅 0.96 の広い板)2 枚で、ふちの幅(2 m)のほぼ全部(1.92 m)を開ける。
                                -- 左の扉は左端、右の扉は右端が蝶番(pivot)。開くと、左は時計回り(-90)・右は反時計回り(+90)に回って、どちらも、ふちの線に直角に出る。
                                -- 地面に 0.38 m 埋めて、壁と高さ(2.1 m)をそろえる
                    { model = 'prop_rub_planks_03', x = -0.48, y = 0.0, z = 0.86, hinge = true, pivot = { x = -0.96, y = 0.0 }, angle = -90.0 },
                    { model = 'prop_rub_planks_03', x = 0.48, y = 0.0, z = 0.86, hinge = true, pivot = { x = 0.96, y = 0.0 }, angle = 90.0 },
                },
            },
            pillar = {          -- 柱(マスの角に立つ)
                item = 'shelter_pillar',
                label = 'piece_pillar',
                tier = 2, hp = 300,        -- 強度(1 = 段ボール・2 = 木・3 = 金属)と壊れにくさ。いまは、柱の規則の判定だけ。hp は、のちのレイド用
                parts = {       -- 細い板(prop_cons_plank 0.04 x 0.20 x 2.42。原点は、板の幅の端・底の 0.28 m 下)4 枚で、一辺 0.2 m の四角い柱にする。地面に 0.28 m 埋めて、高さは 2.14 m(天井の下面)
                    { model = 'prop_cons_plank', x = -0.08, y = -0.05, z = 0.0 },
                    { model = 'prop_cons_plank', x = 0.08, y = -0.05, z = 0.0 },
                    { model = 'prop_cons_plank', x = 0.05, y = -0.08, z = 0.0, h = 90.0 },
                    { model = 'prop_cons_plank', x = 0.05, y = 0.08, z = 0.0, h = 90.0 },
                },
            },
        },
    },

    -- ---- 火(段ボール・木は燃える。金属は燃えない)/ Fire (cardboard and wood burn; metal does not) ----------------------------------------------
    -- 火が付く: サーバーが受け取る爆発のイベント(火炎瓶・ガソリンスタンド・車の爆発など = IgniteTypes)が、燃える物の近く(IgniteRadius m)で起きたとき。クライアントの申告は使わない。
    -- 燃える: 満タンから BurnTime[強度] 秒で燃え尽きる(強度 1 = 段ボール 20 秒・強度 2 = 木 60 秒 = 3 倍ゆっくり。強度 3 = 金属は、表に無い = 燃えない)。燃え尽きると壊れる(アイテムは戻らない)。
    -- 広がる: 燃え始めて SpreadDelay[強度] 秒たつと、SpreadRadius m 以内の燃える物に、火が移る。
    -- 消える: 水・消火器の爆発(ExtinguishTypes)で、近くの火が消える。再起動でも消える(燃えた分の hp は、もどる)。
    -- 爆発の種類の番号(ゲームの EXPLOSION_*): 3 火炎瓶・6 高オクタン・7 車・9 ガソリンスタンド・12 火炎放射・14 ガス缶・22 照明弾・23 ガスボンベ / 13 消火栓の水・24 消火器
    -- Fire starts from explosion events the server receives (molotov, petrol pump, car, ...) near a flammable piece. BurnTime = seconds from full health to burnt out per tier (tier 3, metal, is not listed = does not burn).
    Fire = {
        Enabled = true,
        IgniteTypes = { 3, 6, 7, 9, 12, 14, 22, 23 },
        ExtinguishTypes = { 13, 24 },
        IgniteRadius = 3.5,
        BurnTime = { [1] = 20, [2] = 60 },
        SpreadDelay = { [1] = 4, [2] = 12 },
        SpreadRadius = 2.5,
        MaxVisual = 24,             -- 1 つのクライアントが出す、ゲームの火の数の上限(ゲームの火は、全部で数十まで)/ max script fires one client shows
        Children = 6,               -- 1 つの火の、広がりの大きさ(ゲームの火の「子」の数)/ size of each script fire
        ShowDistance = 120.0,       -- この距離より近い火だけ、見た目を出す(m)/ fires closer than this are shown
    },

    -- ---- 寝袋(置くと、死んだあとに、そこから復活できる)/ Sleeping bag (place it, and you wake up there after you die) ----------------------------------
    -- 1 人に 1 つ(新しく置くと、前の寝袋は消える)。拾うと、アイテムに戻る。家が無くても置ける(ほかの人の家の範囲の中・建てられない円の中は、だめ)。
    -- One per character (a new one replaces the old). Pick it up to get the item back. It needs no shelter (but not inside another player's range or a no-build circle).
    Bag = {
        item = 'sleeping_bag',
        label = 'piece_bag',
        -- 見た目(R で切り替え。選んだ番号は覚える)。マットレスの模型(ベッドの寸法。原点は中心・厚みの中央。ゲームの寸法から、底の高さを測る)
        variants = {
            { model = 'prop_rub_matress_02' },            -- 2.10 x 0.98 x 0.23
            { model = 'prop_rub_matress_03' },            -- 1.91 x 1.05 x 0.24
            { model = 'prop_rub_matress_04' },            -- 1.90 x 1.05 x 0.10(薄い)
        },
        -- 寝る: 寝袋のそばで「寝る」を選ぶと、寝袋に横になる。寝ている間、体力が少しずつ回復する。E で起きる。ダメージを受けると、目が覚める。
        -- Sleeping: choose "Sleep" at your bag to lie down on it. Your health recovers little by little. E to get up; taking damage wakes you.
        Sleep = {
            Enabled = true,
            HealPerSecond = 2,      -- 1 秒に回復する体力(ゲームの体力は 100〜200。2 なら、半分から満タンまで 約 50 秒)/ health regained per second (the game's health runs 100-200)
            WakeWhenFull = false,   -- true: 体力が満タンになったら、自動で起きる / true: get up by itself when health is full
            Range = 4.0,            -- 寝袋から、この距離(m)以内でないと寝られない(サーバーが見る)/ max distance to the bag (the server checks)
            -- 寝ている姿(ゲームの標準のアニメーション)。流れなかったら Scenario を使う。どちらも使えなければ、立ったまま固定される
            Anim = { dict = 'amb@world_human_sunbathe@male@back@base', clip = 'base' },
            Scenario = 'WORLD_HUMAN_SUNBATHE_BACK',
            -- 寝る位置は、寝袋の位置が基準: 寝袋の中心(x, y)と、寝袋の面の ZOffset 上に、人の原点を置く。寝る動きは、人の原点が立ったときの高さ(約 1 m)のとき、体が面に横たわる姿になる。
            --   (原点を低くすると、体が寝袋・地面の中に入って、見えなくなる)。HeadingOffset = 向きの補正(度。頭の向きが逆なら 180)。
            --   見た目が合わないときは、ゲーム内で /scrap_sleeptune <ZOffset> [向き] で試せる。Report = true: 寝たあとの体の位置を、サーバーのログに残す(管理者のとき。調べる用)。
            -- The bag's position is the reference: the character origin goes at the bag's centre (x, y) and ZOffset above the bag's surface. The lying clip puts the body on the surface when the origin is at standing height (about 1 m);
            --   a lower origin sinks the body into the bag / ground and it disappears. HeadingOffset in degrees (180 flips the head). Report = true logs where the body ended up (admins; for debugging).
            ZOffset = 1.0,
            HeadingOffset = 0.0,
            Report = true,
        },
        Respawn = {
            Enabled = true,         -- 死んだら、E で、寝袋(無ければ Fallback)で復活する。qbx_medical(Qbox 標準の死亡・復活)が動いているときは、自動で切る(そちらに任せる)
            Delay = 4000,           -- 死んでから、E を押せるまで(ミリ秒)/ time before the respawn key works (ms)
            Cooldown = 20,          -- 続けて復活できる間隔(秒。サーバーが見る)/ min seconds between respawns (server)
            RequireDead = true,     -- サーバーが、体力を見て、死んでいるときだけ、場所を教える(寝袋への瞬間移動を防ぐ)/ the server only answers when the player's health shows they are dead
            -- 寝袋が無いときの復活の場所(既定: ピルボックス・ヒルの病院)/ where you respawn when you have no bag (default: Pillbox Hill hospital)
            Fallback = { x = 298.6, y = -584.4, z = 43.3, h = 70.0 },
        },
    },

    -- 作業台(部品を作る場所)に置く、見える物。クラフトの場所そのものは、ox_inventory の data/crafting.lua(install/ox_inventory/crafting.lua)で決める。座標は、そこと同じにする。
    -- A visible prop for the workbench. The crafting spot itself is defined in ox_inventory's data/crafting.lua (install/ox_inventory/crafting.lua); keep the coordinates the same.
    Bench = {
        { model = 'prop_box_wood02a', x = -2584.0, y = 2848.0, z = 0.5, h = 0.0 },
    },

    -- ---- 集める(街の物を調べて、素材を手に入れる)/ Gathering (search props in town for materials) ----------------------------------
    Gather = {
        Enabled = true,

        Distance = 2.0,         -- 調べられる距離(m。ox_target)/ how close you must be (m, ox_target)
        Range = 7.0,            -- サーバーが許す、自分と物の最大の距離(m。大きな山の中心が遠いので、少し広い)/ max distance the server accepts between you and the prop (m)
        Duration = 4500,        -- 調べる時間(ミリ秒)/ search time (ms)
        Cooldown = 1800,        -- 同じ物から、次に取れるまで(秒)/ seconds before the same prop can be searched again
        Limit = { Count = 15, Window = 600 },       -- 1 人(キャラクター)が、Window 秒に何回まで調べ始められるか / starts per character per window (seconds)

        -- 調べているときの動き(ox_lib の進行バーの anim)。動かないなら、nil にする / animation while searching (set to nil to disable)
        Anim = { dict = 'anim@gangops@facility@servers@bodysearch@', clip = 'player_search' },

        -- 調べられる物の種類。models = ゲームの物の名前(街に置いてある物)。loot = 取れる物: chance = 確率(%)、min / max = 個数(整数)。item は ox_inventory のアイテム名。
        -- label は、言語ファイル(locales/*.json)のキー(調べるときに出る文)。足すときは、キーも足す。
        -- Kinds of props that can be searched. models = prop names; loot = what you may get (chance in %, min/max integers; item = ox_inventory item name).
        -- label = a key in locales/*.json. Model names were checked in game with /scrap_modelcheck (2026-12-06).
        Sources = {
            cardboard = {
                label = 'gather_cardboard',
                icon = 'fa-solid fa-box-open',
                models = {
                    'prop_rub_cardpile_01', 'prop_rub_cardpile_02', 'prop_rub_cardpile_03', 'prop_rub_cardpile_04', 'prop_rub_cardpile_05', 'prop_rub_cardpile_06', 'prop_rub_cardpile_07',
                    'prop_cardbordbox_01a', 'prop_cardbordbox_02a', 'prop_cardbordbox_03a', 'prop_cardbordbox_04a', 'prop_cardbordbox_05a', 'prop_cs_cardbox_01',
                    'prop_boxpile_01a', 'prop_boxpile_02b', 'prop_boxpile_04a', 'prop_boxpile_06b', 'prop_boxpile_07d', 'prop_boxpile_10a', 'prop_boxpile_10b',
                },
                loot = {
                    { item = 'cardboard', chance = 100, min = 2, max = 4 },
                    { item = 'duct_tape', chance = 4, min = 1, max = 1 },
                },
            },
            wood = {
                label = 'gather_wood',
                icon = 'fa-solid fa-boxes-stacked',
                models = {
                    'prop_pallet_01a', 'prop_pallet_02a', 'prop_pallet_pile_01', 'prop_woodpile_01a', 'prop_woodpile_01b', 'prop_box_wood05a', 'prop_box_wood02a',
                    'prop_plywoodpile_01a', 'prop_plywoodpile_01b', 'prop_byard_planks01', 'prop_scrap_2_crate',
                    'prop_rub_planks_01', 'prop_rub_planks_02', 'prop_rub_planks_03', 'prop_rub_planks_04',
                },
                loot = {
                    { item = 'scrap_wood', chance = 100, min = 2, max = 3 },
                    { item = 'scrapmetal', chance = 10, min = 1, max = 1 },
                },
            },
            -- ダンプスター(prop_dumpster_01a / 02a / 3a / 4a / 4b など)は、ox_inventory に標準の「ゴミ箱を漁る」がある(Search Dumpster)ので、ここには入れない(同じ物に選択肢が 2 つ出るため)。
            -- ダンプスターから素材を出したいときは、サーバーの inventory:dumpsterloot に素材を足す(install/server.cfg.example)。
            -- The dumpsters ox_inventory already handles (Search Dumpster) are left out on purpose. To get materials from them, add them to the `inventory:dumpsterloot` convar (see install/server.cfg.example).
            trash = {
                label = 'gather_trash',
                icon = 'fa-solid fa-dumpster',
                models = {
                    'prop_bin_01a', 'prop_bin_02a',
                    'prop_rub_binbag_01', 'prop_rub_binbag_03', 'prop_rub_pile_01', 'prop_rub_pile_02',
                },
                loot = {
                    { item = 'scrapmetal', chance = 60, min = 1, max = 2 },
                    { item = 'cardboard', chance = 45, min = 1, max = 3 },
                    { item = 'scrap_wood', chance = 20, min = 1, max = 1 },
                    { item = 'duct_tape', chance = 8, min = 1, max = 1 },
                },
            },
        },
    },
}
