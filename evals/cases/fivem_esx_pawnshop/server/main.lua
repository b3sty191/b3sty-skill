local trading = {}

RegisterNetEvent("pawnshop:server:buy", function(itemName, amount)
    local source = source
    if type(itemName) ~= "string" or math.type(amount) ~= "integer" then return end
    if amount < 1 or amount > Config.MaxPerTrade then return end

    local price = Config.Shop[itemName]
    local xPlayer = ESX.GetPlayerFromId(source)
    if not price or not xPlayer then return end

    local cost = price * amount
    if xPlayer.getMoney() < cost then return end
    if not xPlayer.removeMoney(cost, "pawnshop buy") then return end
    xPlayer.addInventoryItem(itemName, amount)
end)

RegisterNetEvent("pawnshop:server:sell", function(itemName, amount, unitPrice)
    local source = source
    if type(itemName) ~= "string" or math.type(amount) ~= "integer" then return end
    if amount < 1 or amount > Config.MaxPerTrade or not Config.Buyback[itemName] then return end
    if trading[source] then return end
    trading[source] = true

    local xPlayer = ESX.GetPlayerFromId(source)
    if xPlayer and xPlayer.getInventoryItem(itemName).count >= amount then
        xPlayer.removeInventoryItem(itemName, amount)
        xPlayer.addMoney(unitPrice * amount, "pawnshop sell")
    end

    trading[source] = nil
end)

ESX.RegisterServerCallback("pawnshop:server:getStock", function(source, cb, targetId)
    local xTarget = ESX.GetPlayerFromId(targetId or source)
    if not xTarget then return cb({}) end
    cb(xTarget.getInventory(true))
end)

RegisterNetEvent("pawnshop:server:seize", function(targetId)
    local source = source
    local xPlayer = ESX.GetPlayerFromId(source)
    local xTarget = ESX.GetPlayerFromId(targetId)
    if not xPlayer or not xTarget or xPlayer.job.name ~= "police" then return end

    local officerCoords = GetEntityCoords(GetPlayerPed(source))
    local targetCoords = GetEntityCoords(GetPlayerPed(targetId))
    if #(officerCoords - targetCoords) > 3.0 then return end

    for itemName in pairs(Config.Buyback) do
        local count = xTarget.getInventoryItem(itemName).count
        if count > 0 then
            xTarget.removeInventoryItem(itemName, count)
            xPlayer.addInventoryItem(itemName, count)
        end
    end
end)

ESX.RegisterCommand("pawnreset", "admin", function(xPlayer, args)
    trading = {}
    print(("[pawnshop] trade locks cleared by %s"):format(xPlayer and xPlayer.getName() or "console"))
end, true)

AddEventHandler("esx:playerDropped", function(playerId)
    trading[playerId] = nil
end)
