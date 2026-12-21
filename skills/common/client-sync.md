# Client-Side Sync Rules

Use for client scripts that handle networked entities, other players, state bags or key mappings: handles that turn `0`, a wrong owner, players out of scope, state bag handlers that miss or repeat, mapped keys that do nothing. Server side: `skills/common/networking.md`; bag cost: `skills/common/network-performance.md`; control loops and prompts: `skills/common/input.md`.

Read from the open-source (Legacy) code; differences on Enhanced: `skills/fivem/rules.md`.

## Players And Scope

- Check `GetPlayerFromServerId(serverId)` for `-1` before using it: it is `-1` for every player outside your scope, and `GetPlayerPed(-1)` is your own ped, so the unchecked chain acts on yourself. (verified: `PlayerScriptFunctions.cpp`, citizenfx/fivem 7ed0acb0, as all sources below)
- Send and store server IDs, never player indexes. With `onesync on` the local player is index `128` on every FiveM client and `16` on RedM; other players get free slots from `127` (RedM `30`) downward, and a slot is reused when its player leaves scope. (verified: `ServerGameState.cpp`, `GameServer.cpp`)
- `onPlayerJoining(serverId, name, slot)` and `onPlayerDropped(serverId, name, slot)` on the client mean "entered / left my scope", not "joined / left the server". Subscribe with `RegisterNetEvent`. In `onPlayerDropped` the player index and `Player(serverId).state` are already gone, so clean up by server ID. (verified: `ServerGameState.cpp`, `CloneExperiments.cpp`)

## Entities And Net IDs

- Wait for a net ID by polling `NetworkDoesEntityExistWithNetworkId(netId)`, with a timeout. `NetToVeh`, `NetToPed`, `NetToObj` and `NetworkGetEntityFromNetworkId` return `0` and print a warning on every miss, and `NetworkDoesNetworkIdExist` can be true while the handle is still `0`. (verified: `EntityDeletionNatives.cpp`, `EntityDeletionHacks.cpp`)
- The server learns of a client-created entity only from the next sync packet and may still reject it (lockdown, cancelled `entityCreating`), which deletes it on the creator too. A net ID sent right after creation can be unknown on the server (inferred from the send order): wait there, bounded, then validate type, model, owner and distance. (verified: `CloneManager.cpp`, `ServerGameState.cpp`)
  ```lua
  -- Server
  local function WaitForNetEntity(netId, timeoutMs)
      local deadline = GetGameTimer() + timeoutMs
      repeat
          local entity = NetworkGetEntityFromNetworkId(netId)
          if entity ~= 0 and DoesEntityExist(entity) then return entity end
          Wait(50)
      until GetGameTimer() >= deadline
      return nil
  end
  ```
- Spread client-side creation of networked entities over frames and check each handle for `0`. With `onesync on` a client holds about 4 to 9 spare object IDs and gets 6 more per server round trip (that running out yields `0` is inferred). (verified: `ObjectIdManager.cpp`, `RequestObjectIdsPacketHandler.cpp`)
- Keep the net ID of a client-created vehicle or prop, not only the handle. It stays on its owner's client beyond the culling radius while nobody else is near, but once another client in range takes it over, the creator's copy is deleted: `DoesEntityExist(handle)` turning false does not prove it was destroyed. (verified: `ServerGameState.cpp`)

## Ownership

- On a client `NetworkGetEntityOwner(entity)` returns a player index: compare it with `PlayerId()` or pass it to `GetPlayerServerId`. `-1` means no such entity or not networked; an owner outside your scope reads `31` on FiveM and `255` on RedM. (verified: `CloneExperiments.cpp`)
- Give every `NetworkRequestControlOfEntity` loop a timeout and a failure path. The request is one game event, sent only to players this client currently knows and dropped after 5 s without an answer: with the owner out of scope nobody receives it, and `sv_filterRequestControl` may block it. (verified: `netGameEvent.cpp`)

## State Bags On The Client

- A change handler can run before the entity or player exists on this client, and it does not run again when it appears: `GetEntityFromStateBagName` / `GetPlayerFromStateBagName` return `0`. Wait, bounded, and drop the result if a newer value came in meanwhile. (verified: `StateBagComponent.cpp`, `CloneManager.cpp`)
  ```lua
  local latest = {}   -- [bagName] = token of the newest change

  AddStateBagChangeHandler("alpha", nil, function(bagName, _, value)
      local token = {}
      latest[bagName] = token

      local entity = GetEntityFromStateBagName(bagName)
      local deadline = GetGameTimer() + 5000
      while entity == 0 and GetGameTimer() < deadline do
          Wait(100)
          entity = GetEntityFromStateBagName(bagName)
      end

      if latest[bagName] ~= token then return end   -- a newer value took over
      latest[bagName] = nil
      if entity == 0 then return end

      SetEntityAlpha(entity, value or 255, false)
  end)
  ```
- Leaving scope drops the bag on this client without a handler call: no `nil` arrives and reads return `nil`. On return every key is sent again, so handlers fire for unchanged values. Make handlers idempotent, and remove local props when the entity is gone, not when the key changes. (verified: `ServerGameState.cpp`, `CloneManager.cpp`)
- The handler's `replicated` argument is true only for this client's own `state:set(key, value, true)`; server values arrive with `false`, so `if not replicated then return end` discards them. The server also echoes your changed value back: the handler runs twice and quick writes step back to older values for a round trip, so keep a counter in a local variable. (verified: `StateBagComponent.cpp`)
- On an entity this client just created, write each replicated key once, with its final value. Until the server acknowledges the entity, writes are queued and the queue keeps the first value per key: default `100`, then the real `40`, leaves the server on `100`. (verified: `StateBagComponent.cpp`, `CloneManager.cpp`)
- Reading a key back does not prove a replicated write worked. A write the server refuses (not the owner, rate limit) stays on the writer only; under `setr sv_stateBagStrictMode true` it is not even stored locally. (verified: `ResourceScriptFunctions.cpp`)
- Re-create a stored `Entity(entity).state` whenever you resolve the entity again: the proxy holds only `entity:<netId>`, and freed net IDs are reused soon, so an old proxy ends up on another entity. (verified: `scheduler.lua`, `ServerGameState.cpp`)

## Client Events

- `gameEventTriggered(name, args)`, `entityDamaged(victim, culprit, weapon, baseDamage)` and the `CEvent...` events are FiveM only and arrive a tick after the game acted: `CancelEvent()` changes nothing. `args` holds signed 32-bit integers, never floats. (verified: `GameEventFunctions.cpp`, `GameEventHooks.cpp`)
- `entityDamaged` always passes `0.0` as `baseDamage`; compare entity health instead.
- In `populationPedCreating(x, y, z, model, setters)` call `setters.setModel`, `setters.setPosition` or `CancelEvent()` before any `Wait`. Load the replacement model beforehand: with an unloaded one no ped is created. (verified: `PopulationCreationHooks.cpp`)
- Clean up in `onResourceStop`: a resource never gets its own `onClientResourceStop`. Neither reaches client scripts when the player leaves the server, so write client KVP when the value changes. (verified: `ResourceEventComponent.cpp`, `ResourceNetBindings.cpp`)

## Key Mappings And Commands

- Choose the default key before the first release. FiveM saves it to the player's config on first registration, per resource name and command: a new default never reaches those players, and renaming the resource or command loses their rebind. RedM saves only keys the player changed, by command name. (verified: `GameInput.cpp` of `gta-core-five` and `gta-core-rdr3`)
- RedM has 128 mapping slots for all resources together and drops the rest without a message. It ignores `defaultMapper`, an unknown key name leaves the mapping unbound, and a `~!` alternate takes its own slot.
- Map only commands registered on the client and let them trigger a validated server event. On FiveM a mapping to a server command silently does nothing; on RedM the press is sent to the server as a typed command.
- Register `-name` with every `+name`, or each release goes to the server as an unknown command.
- Treat `-name` as "stop", not as "key released": NUI focus clears the key state and ends a held mapping (inferred on FiveM, shown on RedM). While NUI has focus, mappings do not fire without `SetNuiFocusKeepInput(true)`, so close a menu from a key listener in the page. (verified: `InputHook.cpp`, `CefInput.cpp`)
- Prefix command names (`myres:toggle`). When two resources register one name, the later handler replaces the earlier, yet stopping the first resource removes the command for both; the name of a built-in console command never runs your handler. No message in either case. (verified: `ResourceScriptFunctions.cpp`)
- `RegisterCommand(name, handler, true)` on the client leaves the mapped key working but refuses F8 on the release channel and `ExecuteCommand` from other resources such as chat. (verified: `Console.Commands.cpp`, `ConnectToNative.cpp`)
