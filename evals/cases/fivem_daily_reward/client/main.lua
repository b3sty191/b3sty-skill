RegisterCommand("daily", function()
    TriggerServerEvent("b3sty_rewards:server:claimDaily")
end)

RegisterCommand("weekly", function()
    TriggerServerEvent("b3sty_rewards:server:claimWeekly")
end)

RegisterNetEvent("b3sty_rewards:client:notify", function(key)
    BeginTextCommandThefeedPost("STRING")
    AddTextComponentSubstringPlayerName(key == "claimed" and "Reward claimed" or "Come back tomorrow")
    EndTextCommandThefeedPostTicker(false, true)
end)
