local shopCoords = vector3(182.4, -1319.6, 29.3)

CreateThread(function()
    while true do
        local sleep = 1000
        local distance = #(GetEntityCoords(PlayerPedId()) - shopCoords)
        if distance < 20.0 then
            sleep = 0
            DrawMarker(2, shopCoords.x, shopCoords.y, shopCoords.z, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.3, 0.3, 0.3, 255, 200, 0, 150, false, true, 2, false, nil, nil, false)
        end
        Wait(sleep)
    end
end)

RegisterCommand("pawnsell", function(_, args)
    local itemName = args[1]
    local amount = tonumber(args[2])
    TriggerServerEvent("pawnshop:server:sell", itemName, amount, Config.Buyback[itemName])
end)
