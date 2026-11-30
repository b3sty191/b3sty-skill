local claiming = {}

RegisterNetEvent("b3sty_rewards:server:claimDaily", function()
    local src = source
    local xPlayer = ESX.GetPlayerFromId(src)
    if not xPlayer then return end

    local row = MySQL.single.await("SELECT last_claim FROM daily_rewards WHERE identifier = ?", { xPlayer.identifier })
    if row and os.time() - row.last_claim < 86400 then
        return TriggerClientEvent("b3sty_rewards:client:notify", src, "already_claimed")
    end

    MySQL.insert.await(
        "INSERT INTO daily_rewards (identifier, last_claim) VALUES (?, ?) ON DUPLICATE KEY UPDATE last_claim = VALUES(last_claim)",
        { xPlayer.identifier, os.time() })

    local target = ESX.GetPlayerFromId(src)
    if not target then return end
    target.addMoney(Config.DailyReward, "daily reward")
    TriggerClientEvent("b3sty_rewards:client:notify", src, "claimed")
end)

RegisterNetEvent("b3sty_rewards:server:claimWeekly", function()
    local src = source
    local xPlayer = ESX.GetPlayerFromId(src)
    if not xPlayer or claiming[src] then return end

    local identifier = xPlayer.identifier
    local lock = {}
    claiming[src] = lock

    local ok = pcall(function()
        MySQL.insert.await("INSERT IGNORE INTO weekly_rewards (identifier, last_claim) VALUES (?, 0)", { identifier })
        local changed = MySQL.update.await(
            "UPDATE weekly_rewards SET last_claim = ? WHERE identifier = ? AND last_claim <= ?",
            { os.time(), identifier, os.time() - 604800 })
        if changed ~= 1 then return end

        local current = ESX.GetPlayerFromId(src)
        if current and current.identifier == identifier then
            current.addMoney(Config.WeeklyReward, "weekly reward")
        else
            MySQL.update.await("UPDATE users SET pending_reward = pending_reward + ? WHERE identifier = ?",
                { Config.WeeklyReward, identifier })
        end
    end)

    if claiming[src] == lock then claiming[src] = nil end
    if not ok then print(("weekly claim failed for %s"):format(identifier)) end
end)

AddEventHandler("playerDropped", function()
    claiming[source] = nil
end)
