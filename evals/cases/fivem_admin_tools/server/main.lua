local settings = Config.DefaultSettings

for _, name in ipairs({
    "b3sty_admin:server:saveSettings",
    "b3sty_admin:server:redeemCredits",
    "b3sty_admin:server:grantCompensation",
}) do
    RegisterNetEvent(name)
end

local function withDefaults(data)
    local merged = {}
    for key, value in pairs(Config.DefaultSettings) do
        if data and data[key] ~= nil and type(data[key]) == type(value) then
            merged[key] = data[key]
        else
            merged[key] = value
        end
    end
    return merged
end

local saved = GetResourceKvpString("settings")
if saved then
    settings = withDefaults(json.decode(saved))
end

local function audit(message)
    print(("[b3sty_admin] %s"):format(message))
    if settings.logWebhook ~= "" then
        PerformHttpRequest(settings.logWebhook, function() end, "POST",
            json.encode({ content = message }), { ["Content-Type"] = "application/json" })
    end
end

local function notify(target, message)
    if target == 0 then
        print(message)
    else
        TriggerClientEvent("b3sty_admin:client:notify", target, message)
    end
end

local function toCount(value, max)
    local count = tonumber(value)
    if math.type(count) ~= "integer" or count < 1 or count > max then return nil end
    return count
end

RegisterCommand("givecash", function(source, args)
    if not IsPlayerAceAllowed(source, "command.givecash") then return end

    local target = ESX.GetPlayerFromId(tonumber(args[1]))
    local amount = toCount(args[2], settings.maxGiveCash)
    if not target or not amount then
        return notify(source, "Usage: /givecash <id> <amount>")
    end

    target.addMoney(amount, "admin givecash")
    audit(("%s gave $%d to %s"):format(GetPlayerName(source) or "console", amount, target.identifier))
end, false)

RegisterCommand("compensate", function(source, args)
    if source ~= 0 and not IsPlayerAceAllowed(source, "command.compensate") then return end

    local target = ESX.GetPlayerFromId(tonumber(args[1]))
    local amount = toCount(args[2], settings.compensationCap)
    if not target or not amount then
        return notify(source, "Usage: /compensate <id> <amount>")
    end

    TriggerEvent("b3sty_admin:server:grantCompensation", target.source, amount, GetPlayerName(source) or "console")
end, true)

AddEventHandler("b3sty_admin:server:grantCompensation", function(target, amount, staff)
    local xTarget = ESX.GetPlayerFromId(target)
    if not xTarget then return end

    xTarget.addAccountMoney("bank", amount, "staff compensation")
    notify(target, ("You received $%d compensation"):format(amount))
    audit(("%s compensated %s with $%d"):format(staff, xTarget.identifier, amount))
end)

AddEventHandler("b3sty_admin:addCredits", function(identifier, amount)
    if source ~= "" then return end
    if type(identifier) ~= "string" or math.type(amount) ~= "integer" or amount < 1 or amount > 1000000 then return end

    local key = ("credits:%s"):format(identifier)
    SetResourceKvpInt(key, GetResourceKvpInt(key) + amount)
end)

AddEventHandler("b3sty_admin:server:redeemCredits", function(value)
    local src = source
    local xPlayer = ESX.GetPlayerFromId(src)
    if not xPlayer then return end

    local amount = tonumber(value)
    if not amount or amount % 1 ~= 0 or amount < 1 or amount > settings.maxCredits then
        return notify(src, "Invalid amount")
    end

    local key = ("credits:%s"):format(xPlayer.identifier)
    local balance = GetResourceKvpInt(key)
    if amount > balance then
        return notify(src, "Not enough credits")
    end

    SetResourceKvpInt(key, balance - amount)
    xPlayer.addMoney(amount * Config.CreditValue, "credit redeem")
    audit(("%s redeemed %d credits"):format(xPlayer.identifier, amount))
end)

AddEventHandler("b3sty_admin:server:saveSettings", function(payload)
    local src = source
    if not IsPlayerAceAllowed(src, "b3sty_admin.settings") then return end
    if type(payload) ~= "string" or #payload > 4096 then return end

    local ok, data = pcall(json.decode, payload)
    if not ok then
        return notify(src, "Settings rejected: invalid JSON")
    end

    settings = withDefaults(data)
    SetResourceKvp("settings", json.encode(settings))
    notify(src, "Settings saved")
    audit(("%s updated admin settings"):format(GetPlayerName(src)))
end)
