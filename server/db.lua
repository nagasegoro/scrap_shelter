-- scrap_shelter / server / db.lua
-- データベース(oxmysql)。ここだけが SQL を知っている。
--
-- 表(名前の頭に Config.TablePrefix が付く。既定 scrap_。このリソースの表だけを作る・触る):
--   meta     設定の記録  (k, v)。k = 'schema_version' に、表の形の版を入れる(下の MIGRATIONS で、起動のたびに足りない分だけ順に進める)
--   gather   調べ終わった物 (k = ScrapGatherKey が作る鍵, until_at = また調べられるようになる時刻(Unix 秒))
--   bases    家(拠点)  (id, owner = キャラクターの識別子(Bridge.playerKey。画面・クライアントには出さない)。1 人に 1 軒, z0 = 家の地面の高さ(最初の床の高さ。全部品がこれに揃う), created)
--   pieces   部品      (id, base_id, kind = 部品の種類(Config.Build.Pieces のキー。12 文字まで), gx / gy / dir / lvl = 格子の位置と階(shared/grid.lua), state = ドアが開いているか(0 / 1),
--                       slot = 置いた場所の鍵(Grid.slot。階段が押さえる、ほかの場所は、メモリだけで持つ)。UNIQUE = 同じ場所に 2 つ置けない, created)
--   bags     寝袋(id, owner = キャラクターの識別子(1 人に 1 つ。UNIQUE), x / y / z = 位置(ミリメートル), rz = 向き(0.1 度), v = 見た目の番号, created)
--   objects  自由に置く物(壁材など) (id, base_id, kind = Config.Build.Materials のキー, x / y / z = 位置(ミリメートルの整数), rz = 向き(0.1 度の整数), v = 見た目の番号(1 から。Materials[kind].variants の何番目か), created)
-- ※ oxmysql の .await は、イベントやコールバックの中(コルーチン)か、CreateThread の中で呼ぶこと。
-- ※ SQL は MariaDB と MySQL の両方で動く書き方にする。SQL を手で流す必要は無い(起動時に自動で作る・版を進める)。

Store = {}

local prefix = tostring(Config.TablePrefix or 'scrap_')

if not prefix:match('^[%w_]*$') then
    error('Config.TablePrefix may contain only letters, digits and _', 0)
end

local T = {
    meta = prefix .. 'meta',
    gather = prefix .. 'gather',
    bases = prefix .. 'bases',
    pieces = prefix .. 'pieces',
    objects = prefix .. 'objects',
    bags = prefix .. 'bags',
}

function Store.tables()
    return T
end

local function sql(fmt, ...)
    return MySQL.query.await(fmt:format(...))
end

local function hasColumn(tbl, col)
    return (MySQL.scalar.await('SELECT COUNT(*) FROM information_schema.COLUMNS WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = ? AND COLUMN_NAME = ?', { tbl, col }) or 0) > 0
end

-- MIGRATIONS[n] = n 番目の版へ進める処理。何度実行しても壊れない書き方にする(途中で止まっても、次の起動でやり直せる)。
-- 一度配った版の処理は、書き換えない。表の形を変えるときは、新しい番号を足す。
local MIGRATIONS = {}

MIGRATIONS[1] = function()
    sql([[
        CREATE TABLE IF NOT EXISTS `%s` (
            k VARCHAR(64) NOT NULL PRIMARY KEY,
            until_at BIGINT NOT NULL,
            KEY idx_until (until_at)
        ) DEFAULT CHARSET=utf8mb4
    ]], T.gather)
end

MIGRATIONS[2] = function()
    sql([[
        CREATE TABLE IF NOT EXISTS `%s` (
            id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
            owner VARCHAR(64) NOT NULL,
            z0 DOUBLE NOT NULL,
            created TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE KEY uq_owner (owner)
        ) DEFAULT CHARSET=utf8mb4
    ]], T.bases)

    sql([[
        CREATE TABLE IF NOT EXISTS `%s` (
            id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
            base_id INT NOT NULL,
            kind VARCHAR(12) NOT NULL,
            gx INT NOT NULL,
            gy INT NOT NULL,
            dir TINYINT NOT NULL DEFAULT 0,
            state TINYINT NOT NULL DEFAULT 0,
            slot VARCHAR(40) NOT NULL,
            created TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE KEY uq_slot (slot),
            KEY idx_base (base_id)
        ) DEFAULT CHARSET=utf8mb4
    ]], T.pieces)
end

-- 版 3: 階(lvl)。すでに保存してある部品は、1 階(0)になる。場所の鍵は、1 階のぶんは、いまのまま(Grid.slots)
MIGRATIONS[3] = function()
    if not hasColumn(T.pieces, 'lvl') then
        sql('ALTER TABLE `%s` ADD COLUMN lvl TINYINT NOT NULL DEFAULT 0 AFTER dir', T.pieces)
    end
end

-- 版 4: 自由に置く物(壁材・内装)。位置はミリメートル、向きは 0.1 度の整数で持つ(小数の誤差・異常な値を避ける)
MIGRATIONS[4] = function()
    sql([[
        CREATE TABLE IF NOT EXISTS `%s` (
            id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
            base_id INT NOT NULL,
            kind VARCHAR(12) NOT NULL,
            x INT NOT NULL,
            y INT NOT NULL,
            z INT NOT NULL,
            rz INT NOT NULL DEFAULT 0,
            created TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
            KEY idx_base (base_id)
        ) DEFAULT CHARSET=utf8mb4
    ]], T.objects)
end

-- 版 5: 壁材の見た目の違い(variant。1 から)。すでに置いた壁材は、1 番になる
MIGRATIONS[5] = function()
    if not hasColumn(T.objects, 'v') then
        sql('ALTER TABLE `%s` ADD COLUMN v TINYINT NOT NULL DEFAULT 1 AFTER rz', T.objects)
    end
end

-- 版 6: 寝袋(1 人に 1 つ)
MIGRATIONS[6] = function()
    sql([[
        CREATE TABLE IF NOT EXISTS `%s` (
            id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
            owner VARCHAR(64) NOT NULL,
            x INT NOT NULL,
            y INT NOT NULL,
            z INT NOT NULL,
            rz INT NOT NULL DEFAULT 0,
            v TINYINT NOT NULL DEFAULT 1,
            created TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE KEY uq_owner (owner)
        ) DEFAULT CHARSET=utf8mb4
    ]], T.bags)
end

Store.schemaVersion = #MIGRATIONS         -- このコードが期待する表の形の版

-- 表を用意する(起動のたびに呼ぶ)。足りない版だけ順に進める。limit = ここまでで止める(試験用)。失敗したら error(原因つき)。いまの版を返す
function Store.init(limit)
    sql([[
        CREATE TABLE IF NOT EXISTS `%s` (
            k VARCHAR(40) NOT NULL PRIMARY KEY,
            v VARCHAR(100) NOT NULL
        ) DEFAULT CHARSET=utf8mb4
    ]], T.meta)

    local current = tonumber(MySQL.scalar.await(('SELECT v FROM `%s` WHERE k = ?'):format(T.meta), { 'schema_version' })) or 0

    for n = current + 1, limit or #MIGRATIONS do
        local ok, err = pcall(MIGRATIONS[n])

        if not ok then
            error(locale('db_migration_failed', n, tostring(err)), 0)
        end

        MySQL.query.await(('INSERT INTO `%s` (k, v) VALUES (?, ?) ON DUPLICATE KEY UPDATE v = VALUES(v)'):format(T.meta), { 'schema_version', tostring(n) })
        current = n
    end

    return current
end

-- ---- 調べ終わった物 ----------------------------------------------------------------------------------------------

-- 期限が切れた分を消し、まだ続いている分を { [鍵] = 時刻 } で返す
function Store.gatherLoad(now)
    MySQL.query.await(('DELETE FROM `%s` WHERE until_at <= ?'):format(T.gather), { now })

    local out = {}

    for _, row in ipairs(MySQL.query.await(('SELECT k, until_at FROM `%s`'):format(T.gather)) or {}) do
        out[row.k] = tonumber(row.until_at)
    end

    return out
end

-- 保存する(待たない。メモリの値が正で、これは再起動に備えた控え)
function Store.gatherSet(key, untilAt)
    MySQL.query(('INSERT INTO `%s` (k, until_at) VALUES (?, ?) ON DUPLICATE KEY UPDATE until_at = VALUES(until_at)'):format(T.gather), { key, untilAt })
end

function Store.gatherPurge(now)
    MySQL.query(('DELETE FROM `%s` WHERE until_at <= ?'):format(T.gather), { now })
end

-- ---- 家と部品 ----------------------------------------------------------------------------------------------------

-- 全部。bases = { { id, owner, z0 } ... }、pieces = { { id, base_id, kind, gx, gy, dir, lvl, state } ... }
function Store.buildLoad()
    local bases = MySQL.query.await(('SELECT id, owner, z0 FROM `%s` ORDER BY id'):format(T.bases)) or {}
    local pieces = MySQL.query.await(('SELECT id, base_id, kind, gx, gy, dir, lvl, state FROM `%s` ORDER BY id'):format(T.pieces)) or {}
    return bases, pieces
end

-- 家を作る。id を返す(同じ人の家が、すでにあれば nil)
function Store.baseInsert(owner, z0)
    return MySQL.insert.await(('INSERT INTO `%s` (owner, z0) VALUES (?, ?)'):format(T.bases), { owner, z0 })
end

-- 部品を足す。id を返す(同じ場所に、すでにあれば、データベースが断る = error)
function Store.pieceInsert(baseId, kind, gx, gy, dir, lvl, slot)
    return MySQL.insert.await(('INSERT INTO `%s` (base_id, kind, gx, gy, dir, lvl, slot) VALUES (?, ?, ?, ?, ?, ?, ?)'):format(T.pieces), { baseId, kind, gx, gy, dir, lvl, slot })
end

function Store.pieceDelete(id)
    MySQL.update.await(('DELETE FROM `%s` WHERE id = ?'):format(T.pieces), { id })
end

function Store.pieceState(id, state)
    MySQL.update.await(('UPDATE `%s` SET state = ? WHERE id = ?'):format(T.pieces), { state, id })
end

-- ---- 自由に置く物(壁材・内装)-------------------------------------------------------------------------------------------

-- 全部。{ id, base_id, kind, x, y, z, rz, v }(x / y / z = ミリメートル、rz = 0.1 度、v = 見た目の番号)
function Store.objectsLoad()
    return MySQL.query.await(('SELECT id, base_id, kind, x, y, z, rz, v FROM `%s` ORDER BY id'):format(T.objects)) or {}
end

function Store.objectInsert(baseId, kind, x, y, z, rz, v)
    return MySQL.insert.await(('INSERT INTO `%s` (base_id, kind, x, y, z, rz, v) VALUES (?, ?, ?, ?, ?, ?, ?)'):format(T.objects), { baseId, kind, x, y, z, rz, v or 1 })
end

function Store.objectDelete(id)
    MySQL.update.await(('DELETE FROM `%s` WHERE id = ?'):format(T.objects), { id })
end

-- ---- 寝袋(1 人に 1 つ)-------------------------------------------------------------------------------------------------

function Store.bagsLoad()
    return MySQL.query.await(('SELECT id, owner, x, y, z, rz, v FROM `%s` ORDER BY id'):format(T.bags)) or {}
end

-- 足す。同じ人の古い寝袋の行があると、データベースが断る(UNIQUE)ので、古い行を先に消してから足す(server/bag.lua は、置き換えのとき、新しい行を足す前に、古い行を、この関数で消す)
function Store.bagInsert(owner, x, y, z, rz, v)
    MySQL.update.await(('DELETE FROM `%s` WHERE owner = ?'):format(T.bags), { owner })
    return MySQL.insert.await(('INSERT INTO `%s` (owner, x, y, z, rz, v) VALUES (?, ?, ?, ?, ?, ?)'):format(T.bags), { owner, x, y, z, rz, v or 1 })
end

function Store.bagDelete(id)
    MySQL.update.await(('DELETE FROM `%s` WHERE id = ?'):format(T.bags), { id })
end

-- 家と、その部品(と、自由に置いた物)を全部消す
function Store.baseDelete(id)
    MySQL.update.await(('DELETE FROM `%s` WHERE base_id = ?'):format(T.objects), { id })
    MySQL.update.await(('DELETE FROM `%s` WHERE base_id = ?'):format(T.pieces), { id })
    MySQL.update.await(('DELETE FROM `%s` WHERE id = ?'):format(T.bases), { id })
end
