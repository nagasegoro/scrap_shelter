-- scrap_shelter / server / boot.lua
-- 起動の順番を 1 か所にまとめる: データベースの用意(表の自動作成・版を進める)→ 集める・建てるの読み込み。
-- データベースの用意に失敗したら、原因をコンソールに出して、集める・建てるは始めない(どちらも「準備中」と断る)。

CreateThread(function()
    local ok, result = pcall(Store.init)

    if not ok then
        print(('^1[scrap_shelter] %s^0'):format(tostring(result)))
        return
    end

    print(locale('db_ready', result))

    if Gather then
        Gather.start()
    end

    if Build then
        Build.start()
    end
end)
