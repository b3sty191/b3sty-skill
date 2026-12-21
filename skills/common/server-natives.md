# Server-Side Natives

Use for server code that reads or changes entities: `GetEntityCoords`, `GetEntityHealth`, `GetEntitySpeed`, `GetGamePool`, `SetEntityCoords`, `SetPedArmour`, `GiveWeaponToPed`, `CreatePed`, `CreateVehicle` or a server native that returns 0 or does nothing. Ownership, buckets and lifecycle events: `skills/common/networking.md`. Calling conventions: `skills/common/native-usage.md`. RedM quirks: `memory/redm/native-bugs.md`.

Read from the open-source Legacy server; FiveM for GTAV Enhanced may differ.

## Contents

Where A Setter Runs - Creating Entities - Bad Handles - Getters That Mislead On FiveM - Getters With No Data On RedM - Lists And Searches - Documented But Missing

## Where A Setter Runs

| Runs on the server | Forwarded to a client |
| --- | --- |
| `DeleteEntity`, `DeleteTrain` | `SetEntityCoords`, `SetEntityHeading`, `SetEntityRotation`, `SetEntityVelocity`, `FreezeEntityPosition`, `ApplyForceToEntity` |
| `SetEntityRoutingBucket`, `SetPlayerRoutingBucket` | `SetPlayerModel`, `SetPlayerControl`, `SetPlayerInvincible`, `SetPlayerWantedLevel` |
| `SetEntityOrphanMode`, `SetEntityIgnoreRequestControlFilter` | `SetPedArmour`, `SetPedIntoVehicle`, `SetPedComponentVariation`, `SetPedPropIndex`, `SetPedConfigFlag`, `SetPedToRagdoll` |
| `SetEntityDistanceCullingRadius`, `SetPlayerCullingRadius` | `GiveWeaponToPed`, `RemoveWeaponFromPed`, `RemoveAllPedWeapons`, `SetPedAmmo`, `SetCurrentPedWeapon` |
| State bag writes | Every `Task...` native, `ClearPedTasks`, `ClearPedTasksImmediately` |
| FiveM: `CreateVehicleServerSetter`, `CreatePed`, `CreateObjectNoOffset` | `SetVehicleNumberPlateText`, `SetVehicleColours`, `SetVehicleDoorsLocked`, `SetVehicleBodyHealth` |
| | `CreateVehicle`, `CreateObject`, `CreatePedInsideVehicle` |

- A forwarded setter is a request to the client that owns the entity. It does not change what the server reads: `SetPedArmour(ped, 100)` followed by `GetPedArmour(ped)` returns the old value. A modified client can ignore it, so keep the authoritative value in server memory and check the synced value later.
- Never call forwarded natives from a resource with `server_only 'yes'`. The packet names your resource, and a client without that resource drops it without an error. `CreateVehicle` still returns a handle, but the entity never exists.
- On an entity nobody owns the request is queued and sent to the first client that owns it. An unowned vehicle therefore cannot be moved with `SetEntityCoords`: delete it and create it at the new place. Never call a setter in a loop on one: every call adds a queue entry.
- RedM: the server forwards GTA V hashes. If RDR3 uses another hash for the native, the client does nothing, silently. `FreezeEntityPosition` fails this way; `SetEntityCoords` has the same hash in both games and works. If the hashes under `references/natives/` differ, send an event and call the native on the owning client.

(verified: `ServerRPC.cpp`, `ClientRPC.cpp`, `rpc_spec_natives.lua`, `GetConfigurationMethod.cpp`, citizenfx/fivem 7ed0acb0)

## Creating Entities

- FiveM: `CreatePed`, `CreateObjectNoOffset` and `CreateVehicleServerSetter` create the entity on the server. The handle works on the next line, even with no players online.
- `CreateVehicle` and `CreateObject` are sent to the nearest client. They return `0` when no client is connected; otherwise wait for `DoesEntityExist` with a deadline:
  ```lua
  local function SpawnVehicle(model, coords, heading)
      local vehicle = CreateVehicle(model, coords.x, coords.y, coords.z, heading + 0.0, true, true)
      if vehicle == 0 then return nil end

      local deadline = GetGameTimer() + 5000
      while not DoesEntityExist(vehicle) do
          if GetGameTimer() > deadline then return nil end
          Wait(50)
      end

      return vehicle
  end
  ```
- FiveM: do not use `CreatePedInsideVehicle` on the server. It goes to the first client found that has a ped, not to the vehicle's owner, so it can fail as soon as two players are far apart. Use `CreatePed`, then `TaskWarpPedIntoVehicle`. (inferred: the game native fails on a client that has not loaded the vehicle)
- RedM: do not use `CreatePed` on the server. The server packs GTA V's arguments (`pedType, model, x, y, z, ...`), but RDR3's native takes the model first, so no ped appears. Create the ped on a client. (inferred: RDR3 argument order from `references/natives/redm-rdr3-natives.md`)
- FiveM: create map blips on clients. Server-side `RemoveBlip` cannot remove a blip made with server-side `AddBlipForCoord`, and the server resends its blips to every player whose ped appears later.

(verified: `ServerSetters.cpp`, `ServerRPC.cpp`, `ScriptInvoker.cpp`, citizenfx/fivem 7ed0acb0)

## Bad Handles

- Check `DoesEntityExist(entity)` before every read or write. Most getters raise `Tried to access invalid entity: N` for a deleted handle and return 0 or `false` for handle `0`; forwarded setters return silently for both.
- `GetEntityCoords` never raises. For handle `0`, a deleted entity or a `CreateVehicle` handle that does not exist yet, it returns old or uninitialised coordinates, so a distance check runs on a meaningless position.
- Pass a ped, not `source`. Forwarded setters accept a server ID in place of the ped, but getters raise.
- Entity handles are recycled like net IDs: the lowest free slot is reused first and the number repeats after 128 creations in that slot. Clear every table keyed by handle in `entityRemoved`.
- Call `GetVehicleNeonColour` only after `GetEntityType(entity) == 2`, and never on RedM. It reads a null pointer otherwise, which `pcall` cannot catch. A vehicle without neon gives `-1, -1, -1`. (inferred: the null read crashes the server)

(verified: `ServerGameState_Scripting.cpp`, `ServerRPC.cpp`, `Pool.h`, citizenfx/fivem 7ed0acb0)

## Getters That Mislead On FiveM

- `GetEntitySpeed` and `GetEntityVelocity` are always 0 for peds and players, seated or not. Read the vehicle from `GetVehiclePedIsIn(ped, false)`, or compare positions over time. Vehicle values are m/s in steps of 0.0625, at most about 128 per axis.
- A server-created vehicle or ped that no client has synced yet reads as destroyed: `GetEntityHealth`, `GetVehicleEngineHealth` and `GetVehicleBodyHealth` return 0, `IsEntityVisible` returns `false`. Before a cleanup loop deletes a vehicle for low health, require that you once saw its health above 0. (inferred: the empty sync data is zero-filled)
- `GetPlayerMaxHealth(src)` is 100 by default, but `GetEntityHealth(ped)` counts to 200 by default. Compare health with `GetPedMaxHealth(ped)`.
- `GetVehicleNeonEnabled` always returns `false` and `GetVehicleHeadlightsColour` always 0. Read both on the owning client when saving vehicle mods.

(verified: `ServerGameState_Scripting.cpp`, `SyncTrees_Five.h`, citizenfx/fivem 7ed0acb0)

## Getters With No Data On RedM

- These never return real data: `GetEntityHealth`, `GetPedArmour`, `GetPedMaxHealth`, `GetPedSourceOfDeath`, `GetSelectedPedWeapon`, `GetCurrentPedWeapon`, `GetPedInVehicleSeat` and `GetVehicleDoorLockStatus` return 0, `GetPlayerInvincible` returns `false`, `GetPlayerMaxHealth` returns 100. Never build a death, weapon, lock or god-mode check on them.
- Never delete "empty" vehicles by `GetPedInVehicleSeat(vehicle, -1) == 0`: it is 0 for occupied ones too. Go through the peds with `IsPedInAnyVehicle(ped)`, then `GetVehiclePedIsIn(ped, false)`.
- `GetVehicleType` returns `nil` for wagons and other draft vehicles. Test `GetEntityType(entity) == 2`.

(verified: `SyncTrees_RDR3.h`, `ServerGameState_Scripting.cpp`, citizenfx/fivem 7ed0acb0)

## Lists And Searches

- `GetAllVehicles`, `GetAllPeds`, `GetAllObjects`, `GetGamePool` and server-side `GetEntitiesInRadius` return entities of every routing bucket. Filter by bucket:
  ```lua
  local function VehiclesNear(src, radius)
      local ped = GetPlayerPed(src)
      if not DoesEntityExist(ped) then return {} end

      local coords = GetEntityCoords(ped)
      local bucket = GetPlayerRoutingBucket(src)
      local result = {}
      for _, vehicle in ipairs(GetEntitiesInRadius(coords.x, coords.y, coords.z, radius + 0.0, 2, true, {})) do
          if GetEntityRoutingBucket(vehicle) == bucket then
              result[#result + 1] = vehicle
          end
      end

      return result
  end
  ```
- The `models` filter of `GetEntitiesInRadius` must be a list of signed 32-bit hashes, as backtick literals give. A list of names, a single number or an unsigned hash is ignored without an error, and every entity of that type comes back.
- `GetGamePool` knows `CPed`, `CVehicle` and `CObject`/`CNetObject` on the server. `CPickup` and any typo return leftover entities such as pickup placements, not an error; real pickups are in `CObject`.

(verified: `ServerGameState_Scripting.cpp`, `ScriptSerialization.h`, citizenfx/fivem 7ed0acb0)

## Documented But Missing

- `TempBanPlayer` and `FlagServerAsPrivate` have no implementation: the call does nothing and raises nothing. Kick with `DropPlayer` and check your own ban list in `playerConnecting`.

(verified: no handler in citizenfx/fivem 7ed0acb0)
