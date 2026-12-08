-- scrap_shelter / shared / key.lua
-- 街に置いてある物(地図の物。サーバーには実体が無い)を、区別する「鍵」。モデルと、0.5 m に丸めた座標で決める。
-- クライアント(調べ終わった物を隠す)と、サーバー(取りすぎの防止)が、同じ鍵を作る。

-- モデルの番号は、符号の有無が環境で違うことがあるので、32 ビットの正の数にそろえる
function ScrapModelHash(model)
    local n = math.tointeger(model)
    return n and (n & 0xFFFFFFFF) or nil
end

function ScrapGatherKey(model, x, y, z)
    local function r(v)
        return math.floor(v * 2 + 0.5)
    end

    return ('%d:%d:%d:%d'):format(ScrapModelHash(model) or 0, r(x), r(y), r(z))
end
