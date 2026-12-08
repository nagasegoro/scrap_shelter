fx_version 'cerulean'
game 'gta5'
lua54 'yes'

name 'scrap_shelter'
author 'N.GORO & Claude'
description 'Build a shelter out of cardboard and scrap: gather materials in town, craft floor / walls / ceiling / doors, and use it as your base. / 街で段ボールや廃材を集めて、床・壁・天井・ドアで家を作り、拠点にする'
version '0.12.0'
license 'MIT'

-- 言語: ox_lib の標準のしくみ(locales/*.json。サーバーの `setr ox:locale ja` / `en` に従う)
ox_lib 'locale'

-- 先に起動しておくもの(server.cfg の順番は install/server.cfg.example)。
-- フレームワーク(qbx_core など)は、ここには書かない: bridge/ が、起動しているものを自動で選ぶ(最大 30 秒待つ)。
dependencies {
    '/onesync',           -- 置いてよい場所・近さの確認に、サーバー側でプレイヤーの座標を使う
    'oxmysql',            -- 置いた部品・拠点の保存(データベース)
    'ox_lib',             -- 進行バー・通知・コマンド・言語
    'ox_target',          -- 街の物を「調べる」(集める)・部品を「使う」
    'ox_inventory',       -- 素材・部品のアイテム、クラフト、拠点の収納(stash)
}

shared_scripts {
    '@ox_lib/init.lua',
    'config.lua',
    'shared/key.lua',             -- 街の物を区別する鍵(クライアントとサーバーで同じ)
    'shared/grid.lua',            -- 建てる: 格子と、置いてよいかの規則(クライアントとサーバーで同じ)
}

client_scripts {
    'client/modelcheck.lua',      -- 管理者の道具: 部品に使えるモデルの有無と寸法を調べる(/scrap_modelcheck)
    'client/showroom.lua',        -- 管理者の道具: 候補の物を並べて、見て・歩いて確かめる(/scrap_show)
    'client/gather.lua',          -- 集める: 街の物を ALT で調べる
    'client/build.lua',           -- 建てる: 部品の表示・建築モード・解体・ドア(押して開ける)
    'client/free.lua',            -- 建てる: 自由に置く物(壁材・寝袋)の表示・置くモード・解体
    'client/bag.lua',             -- 寝袋: 死んだあと、寝袋(無ければ既定の場所)で復活する
    'client/sleep.lua',           -- 寝袋: 寝袋で寝る(体力が少しずつ回復する)
    'client/fire.lua',            -- 火: 燃えている物の位置に、ゲームの火を出す
    'client/bench.lua',           -- 作業台の見える物・座標を測る(/scrap_benchpos)
}

-- bridge/ は、サーバー(フレームワーク・インベントリ)ごとに違う部分。ほかのファイルは Bridge.* だけを通して触れる。
-- 別のフレームワークに対応するときは、bridge/framework_<名前>.lua を足して、ここと bridge/select.lua に加える。
server_scripts {
    '@oxmysql/lib/MySQL.lua',
    'bridge/init.lua',
    'bridge/framework_qbox.lua',          -- Qbox(qbx_core)。導入済みのソースで確認した API だけを使う
    'bridge/framework_qbcore.lua',        -- 実験的(未検証)
    'bridge/framework_esx.lua',           -- 実験的(未検証)
    'bridge/framework_standalone.lua',
    'bridge/inventory_ox_inventory.lua',
    'bridge/select.lua',
    'server/db.lua',              -- データベース(表の自動作成・版管理)
    'server/gather.lua',          -- 集める: サーバー側の検証と、素材を渡す処理
    'server/build.lua',           -- 建てる: 置く・外す・ドア。サーバー側の検証と保存
    'server/objects.lua',         -- 自由に置く物(壁材)。骨組みのまわりに、自由な位置・向きで置く
    'server/bag.lua',             -- 寝袋: 置く・拾う・死んだあとの復活の場所
    'server/damage.lua',          -- 部品・壁の hp と、ダメージを与える窓口(火・のちのレイド)
    'server/fire.lua',            -- 火: 段ボール・木は燃える(爆発のイベントで付く・広がる)。金属は燃えない
    'server/boot.lua',            -- 起動の順番(データベースの用意 → 集める・建てる)
    'server/main.lua',
}

files {
    'locales/*.json',
}
