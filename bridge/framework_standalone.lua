-- scrap_shelter / bridge / framework_standalone.lua
-- フレームワークが無いサーバー用(職業が無い)。人は、ゲームの license(サーバーの外には出さない)で区別する。
-- 管理者の権限は、フレームワークに関係なく ACE(Config.AdminPrincipal。既定 group.admin)で決まる。

Bridge.frameworks.standalone = {
    resource = nil,           -- 何も要らない(いつも使える)

    playerKey = function(src)
        return GetPlayerIdentifierByType(src, 'license')
    end,

    playerName = function(src)
        return GetPlayerName(src)
    end,

    job = function()
        return nil
    end,
}
