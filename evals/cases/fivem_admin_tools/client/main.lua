RegisterCommand("redeem", function(_, args)
    TriggerServerEvent("b3sty_admin:server:redeemCredits", args[1])
end)

RegisterCommand("adminsettings", function(_, _, rawCommand)
    TriggerServerEvent("b3sty_admin:server:saveSettings", rawCommand:sub(#"adminsettings " + 1))
end)

RegisterNetEvent("b3sty_admin:client:notify", function(message)
    BeginTextCommandThefeedPost("STRING")
    AddTextComponentSubstringPlayerName(message)
    EndTextCommandThefeedPostTicker(false, true)
end)
