# Platform Events

Use for handlers of events the platform itself fires: order, `CancelEvent`, player join/drop, scope, resource start/stop, entity lifecycle, ped health and death, routing buckets, client game events, and the stock `chat` resource. Payload validation: `skills/common/client-input-validation.md`. Ownership, buckets and combat events: `skills/common/networking.md`. Threads, `source`, deferrals: `skills/common/runtime.md`.

## Contents

Triggered Or Queued - Cancelling - Players - Resource Start And Stop - Entities - Ped Health And Death - Net Game Event Payloads - Client Events - Stock Chat - Event Table

## Triggered Or Queued

- A triggered event runs every handler before the engine continues; a queued event waits for the next resource tick. The table below marks them T and Q. Client net events (`TriggerServerEvent`) are queued.
- So a triggered event overtakes queued ones. `playerDropped` is triggered: net events still queued at that moment run after it, with the dropped player's `source`. `DropPlayer` on the first bad event does not stop the rest of the burst. Check `DoesPlayerExist(source)` before a net handler creates per-player state or pays out. (verified: `ServerEventPacketHandler.cpp`, `GameServer.cpp`, `ResourceEventComponent.cpp`, citizenfx/fivem 7ed0acb0)
- A queued event can name something that is already gone: check `DoesEntityExist(entity)` in `entityCreated` and `serverEntityCreated`.
- Never `RegisterNetEvent` a platform event such as `playerDropped` or `playerJoining`; `AddEventHandler` alone receives it. Once registered, any client can trigger your handler while still connected, and Lua gives you the same numeric `source` either way. (verified: `scheduler.lua`, citizenfx/fivem 7ed0acb0)

## Cancelling

- The engine acts on `CancelEvent()` only where the table says so. For every queued event, and for `playerJoining`, `playerDropped` and `onResourceStart`, it does nothing and reports nothing.
- Cancel before the first yield. Cache permissions and limits in memory so the handler can decide without a `Wait`, a query or an async export.
- Cancelling does not stop the other handlers of that event.

## Players

- `DropPlayer` runs all `playerDropped` handlers before it returns. When a resource drops a player inside `playerJoining`, resources later in the dispatch see `playerJoining` after `playerDropped`. Check `DoesPlayerExist(source)` in `playerJoining` before adding to a roster, or the entry stays forever. (verified: `ClientRegistry.cpp`, `GameServer.cpp`, citizenfx/fivem 7ed0acb0)
- `playerLeftScope` does not fire when a player disconnects. In `playerDropped`, delete the player's own scope set and remove them from everyone else's:
  ```lua
  local inScope = {}

  AddEventHandler("playerEnteredScope", function(data)
      local viewer, target = tonumber(data["for"]), tonumber(data.player)
      if not DoesPlayerExist(viewer) or not DoesPlayerExist(target) then return end
      inScope[viewer] = inScope[viewer] or {}
      inScope[viewer][target] = true
  end)

  AddEventHandler("playerLeftScope", function(data)
      local set = inScope[tonumber(data["for"])]
      if set then set[tonumber(data.player)] = nil end
  end)

  AddEventHandler("playerDropped", function()
      local dropped = source
      inScope[dropped] = nil
      for _, set in pairs(inScope) do set[dropped] = nil end
  end)
  ```
  (verified: `ServerGameState.cpp`, citizenfx/fivem 7ed0acb0)
- `SetPlayerRoutingBucket` also moves the player's ped but raises only `onPlayerBucketChange`. `SetEntityRoutingBucket` on that ped raises only `onEntityBucketChange` and leaves the player's bucket as it was. A bucket tracker handles both. (verified: `ServerGameState_Scripting.cpp`, citizenfx/fivem 7ed0acb0)

## Resource Start And Stop

- When a provider restarts, call its exports from `onServerResourceStart(name)`, not `onResourceStart(name)`. `restart` and `ensure` stop and start in one call, but Lua's export cache is cleared by the queued `onServerResourceStop`, so any export you used before still points at the dead VM and errors. (verified: `scheduler.lua`, `ServerResources.cpp`, citizenfx/fivem 7ed0acb0)
- Put cleanup for your own resource in `onResourceStop`. After `restart`/`ensure` the new instance receives the queued `onServerResourceStop` with its own name, so cleanup there wipes the state it just built; after a plain `stop` nobody runs it. (verified: `ResourceEventComponent.cpp`, citizenfx/fivem 7ed0acb0)
- `CancelEvent()` in `onResourceStarting` keeps that resource stopped.

## Entities

- Client-created entities raise `entityCreating`, then `entityCreated`. Server setters (`CreateVehicleServerSetter`) raise only `serverEntityCreated`, possibly before the entity has an owner.
- A cancelled `entityCreating` suppresses `entityCreated`, but `entityRemoved` still fires. Entities rejected by entity lockdown raise none of the three. Count by handle in a set filled in `entityCreated`; a counter decremented on every `entityRemoved` drifts below zero.
- `entityCreating` also fires for player peds. Cancelling does not remove the ped, it only hides `entityCreated` from every resource: return early on `IsPedAPlayer(entity)` before a veto.
- In `entityRemoved`, `DoesEntityExist(entity)` is already false, while getters such as `GetEntityModel` and `NetworkGetNetworkIdFromEntity` work until the first yield. Read them at once and never guard the cleanup with `DoesEntityExist`. (verified: `ServerGameState.cpp`, `ServerGameState_Scripting.cpp`, citizenfx/fivem 7ed0acb0)

## Ped Health And Death

- FiveM only. RedM's server has no ped health data, so `onPedHealthChanged` and `onPedDeath` never fire there, and server-side `GetEntityHealth`, `GetEntityMaxHealth`, `GetPedMaxHealth`, `GetPedArmour` and `GetPedCauseOfDeath` return `0` for every ped. (verified: `SyncTrees_RDR3.h`, citizenfx/fivem 7ed0acb0)
- `onPedHealthChanged` also fires for healing and armour changes: treat it as damage only when `health < oldHealth`. A ped's first health sync raises no event.
- `onPedDeath` fires when synced health drops from above 0 to 0 or below. `attacker` is `0` when unknown. (verified: `ServerGameState.cpp`, citizenfx/fivem 7ed0acb0)

## Net Game Event Payloads

- `sender` is a string server ID and `source` is empty. `CancelEvent()` stops the relay to the target clients.
- Hash signs differ: `weaponDamageEvent.weaponType` and `ptFxEvent.effectHash`/`assetHash` are unsigned, `startProjectileEvent.weaponHash`/`projectileHash`, `giveWeaponEvent.weaponType` and `removeWeaponEvent.weaponType` are signed. Backtick hashes are signed, so pass every event hash through one helper:
  ```lua
  local function signedHash(hash)
      if hash > 0x7FFFFFFF then return hash - 0x100000000 end
      return hash
  end
  ```
- In `weaponDamageEvent` with `damageType == 3`, `parentGlobalId` is always `0`: take the shooter from `sender`. The victim normally comes from the sender's target list, so `hitGlobalId` can be `0` and `hitGlobalIds` empty; handle both.
- `willKill` is FiveM only. RedM carries it in the 2-bit field `data.f184`, where `1` means `willKill`. (verified: `ServerGameState.cpp`, citizenfx/fivem 7ed0acb0)

## Client Events

- With OneSync, client `onPlayerJoining` and `onPlayerDropped` mean "entered or left my scope", not "joined or left the server". Send your own event from server `playerDropped` for real departures. (verified: `ServerGameState.cpp`, citizenfx/fivem 7ed0acb0)
- `gameEventTriggered`, the `CEvent*` events and `entityDamaged` exist on FiveM only.
- `entityDamaged`'s `baseDamage` is always `0.0`, although the docs call it the damage. Its `weapon` is a signed hash. (verified: `GameEventHooks.cpp`, citizenfx/fivem 7ed0acb0)
- In `populationPedCreating`, `setters.setModel` with a model that is not loaded creates no ped and prints no error. Load the model before you add the handler, keep it loaded, and call the setters before any yield. (verified: `PopulationCreationHooks.cpp`, citizenfx/fivem 7ed0acb0)
- `onColshapeEnter`/`onColshapeExit` reach every resource: compare the shape ID. Positions are sampled at most every 50 ms, the server ignores routing buckets, and deleting a shape sends no exit. (verified: `ColshapeEntityFeed.cpp`, citizenfx/fivem 7ed0acb0)

## Stock Chat

- An unregistered slash command is posted to everyone's chat, so a mistyped command shows its arguments to the whole server.
- Chat replaces the author with the real player name, but does not check the message's type, length or rate, nor the mode name. Validate in a message hook.
- Do not rely on `registerMode`'s `seObject` alone for private chat. When the registering resource stops, clients keep the mode, and messages typed in it go to all players. Enforce the ACE in a hook owned by a resource that stays up.
- An error in one hook drops every chat message: check types first. `cancel()` does not skip later hooks or the mode callback. Hooks and modes live in chat's memory, so register again when chat restarts:
  ```lua
  local MAX_LENGTH = 300
  local MODE_ACES = { staff = "chat.staff" }
  local registered = false

  local function registerHook()
      if registered or GetResourceState("chat") ~= "started" then return end
      registered = true

      exports.chat:registerMessageHook(function(src, message, hook)
          local text = message.args[#message.args]
          if type(text) ~= "string" or #text > MAX_LENGTH or text:sub(1, 1) == "/" then
              hook.cancel()
              return
          end

          local ace = message.mode and MODE_ACES[message.mode]
          if not ace then return end
          if src > 0 and not IsPlayerAceAllowed(src, ace) then
              hook.cancel()
              return
          end
          hook.setSeObject(ace)
      end)
  end

  AddEventHandler("onServerResourceStart", function(name)
      if name == "chat" or name == GetCurrentResourceName() then registerHook() end
  end)

  AddEventHandler("onResourceStop", function(name)
      if name == "chat" then registered = false end
  end)
  ```
- Put player text in `args` (`{0}`) or `params` (`{{name}}`), which are escaped. `template` and `chat:addTemplate` HTML are not.
- Hide a command with ACE, not `chat:removeSuggestion`: chat adds every allowed registered command again 500 ms after any resource starts. Suggestions of a stopped resource stay until you remove them in `onResourceStop`. (verified: `sv_chat.lua`, `cl_chat.lua`, `App.ts`, `Message.ts`, citizenfx/fivem 7ed0acb0)

## Event Table

S server, C client. T triggered, Q queued, N sent by the server (needs `RegisterNetEvent`). `source` is the player only where marked (src).

| Event | Side | Arguments | Cancel | When |
|---|---|---|---|---|
| `playerConnecting` (src) | S | name, setKickReason, deferrals | refuses the player | T, temporary ID |
| `playerJoining` (src) | S | oldId (string) | no | T, final ID assigned |
| `playerDropped` (src) | S | reason, resourceName, clientDropReason | no | T, before the client is removed |
| `onPlayerNameChanged` (src) | S | oldName, newName, resourceName | no | Q |
| `playerEnteredScope`, `playerLeftScope` | S | `{ player, for }` (strings) | no | Q |
| `onPlayerBucketChange` | S | player (string), bucket, oldBucket | no | T |
| `onEntityBucketChange` | S | entity, bucket, oldBucket | no | T |
| `onResourceStarting` | S, C | resource | keeps it stopped | T, before start |
| `onResourceStart` | S, C | resource | no | T, state still `starting` |
| `onServerResourceStart`, `onClientResourceStart` | S / C | resource | no | Q |
| `onResourceStop` | S, C | resource | no | T, scripts still alive |
| `onServerResourceStop`, `onClientResourceStop` | S / C | resource | no | Q, scripts gone |
| `onResourceListRefresh` | S | none | no | T, after `refresh` |
| `entityCreating` | S | entity | deletes it, not player peds | T |
| `entityCreated`, `serverEntityCreated` | S | entity | no | Q |
| `entityRemoved` | S | entity | no | T |
| `onPedHealthChanged` (FiveM) | S | ped, oldHealth, health, oldArmour, armour, attacker, weaponHash | no | T |
| `onPedDeath` (FiveM) | S | ped, attacker, weaponHash | no | T |
| `weaponDamageEvent`, `explosionEvent`, `startProjectileEvent`, `clearPedTasksEvent`, `respawnPlayerPedEvent` | S | sender, data | not relayed | T |
| `giveWeaponEvent`, `removeWeaponEvent`, `removeAllWeaponsEvent`, `ptFxEvent`, `fireEvent`, `vehicleComponentControlEvent`, `givePedScriptedTaskEvent` (FiveM) | S | sender, data | not relayed | T |
| `rconCommand` (deprecated) | S | command, args | marks it handled | T, unregistered command, caller has its ACE |
| `chatMessage` (chat) | S | source, author, text | not sent | T, after hooks |
| `onColshapeEnter`, `onColshapeExit` | S, C | entity, shapeId | no | Q |
| `onPlayerJoining`, `onPlayerDropped` | C | serverId, name, slot | no | N, scope |
| `onPlayerNameChanged` | C | serverId, oldName, newName, resourceName | no | N |
| `populationPedCreating` | C | x, y, z, model, setters | no ped | T |
| `gameEventTriggered` (FiveM) | C | name, args (integers) | no | Q |
| `entityDamaged` (FiveM) | C | victim, culprit, weapon, baseDamage | no | Q |
| `mumbleConnected` (FiveM) | C | address, reconnecting | no | Q |
| `mumbleDisconnected` (FiveM) | C | address | no | Q, not on reconnect |
