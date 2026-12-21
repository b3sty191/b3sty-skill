# Vehicles, Peds And Weapons (FiveM Client)

Use for vehicle and ped scripts on the FiveM client: handling and tuning, wheels, gears, fuel, dashboards, vehicle flags, health configs, clothing collections, weapon recoil and damage modifiers, entity pools. Spawning and ownership: `skills/common/networking.md`; `handling.meta` packaging: `skills/common/streaming.md`; native call mechanics: `skills/common/native-usage.md`.

These natives are client-side and FiveM-only, except the pool natives, which RedM has too. Handling, flags, weapon data and the settings below change only the client that calls the native.

## Handling

- **One vehicle or all future ones - pick the right setter.** Every vehicle gets its own copy of its handling entry. `SetVehicleHandlingFloat/Int/Vector(vehicle, class, field, value)` changes one existing vehicle. `SetHandlingFloat/Int/Vector(handlingName, class, field, value)` changes only the shared entry: vehicles that already exist keep their values.
- **Apply per-vehicle handling on every client that needs it, and again after stream-in.** The copy is freed with the local vehicle object, so a recreated vehicle has the model's values again (inferred: stream-out destroys that object). Keep the tuning in a server-written state bag and re-apply it:
  ```lua
  CreateThread(function()
      while true do
          local vehicles = GetGamePool("CVehicle")
          for i = 1, #vehicles do
              local vehicle = vehicles[i]
              if NetworkGetEntityIsNetworked(vehicle) then
                  local mass = Entity(vehicle).state.tunedMass -- set by the server
                  if type(mass) == "number"
                      and math.abs(GetVehicleHandlingFloat(vehicle, "CHandlingData", "fMass") - mass) > 0.5 then
                      SetVehicleHandlingFloat(vehicle, "CHandlingData", "fMass", mass + 0.0)
                  end
              end
          end
          Wait(2000)
      end
  end)
  ```
- **The field's type decides how the value is read, not the native's name.** Float fields need a Lua float (`360.0`), even through `SetVehicleHandlingField`; flag and integer fields need an integer. `360`, or `SetVehicleHandlingInt` on `fSteeringLock`, stores almost zero. Getters do convert.
- Field names are case-sensitive: copy them from `handling.meta` (`fInitialDriveMaxFlatVel`). A wrong name raises no error: the client console prints `No such field ...`, the setter changes nothing, the getter returns `0`.
- The class is not limited to `CHandlingData`, whatever the docs say. `CCarHandlingData` and other sub-classes work when that vehicle has the block; without it you get the same `No such field` message and `0`.
- `nInitialDriveGears` changes only the handling copy; high gear and gear ratios are fields of the vehicle. On a spawned vehicle also call `SetVehicleHighGear` and `SetVehicleGearRatio(vehicle, gear, ratio)` for gears 0 to 10; gear 0 is reverse and needs a negative ratio, other gears are ignored. For engine fields see the `MODIFY_VEHICLE_TOP_SPEED` entry in the native reference.
- Do not combine a `HANDLING_FILE` that redefines an existing handling name with `SetHandling*` on that name: new vehicles use the newest entry, the setter edits the first match, normally the hidden older one, and still reports success. Put the value in the meta instead.
- After a resource with a `HANDLING_FILE` stops, `SetHandling*` can raise a native exception for names loaded after it: the stopped file leaves empty slots that the lookup does not check.

(verified: `HandlingLoader.cpp`, `HandlingDataManager.cpp`, `EntitySystem.h`, `VehicleExtraNatives.cpp`, citizenfx/fivem 7ed0acb0)

## Wheels And Steering

- Wheel natives take a 0-based index: loop `for i = 0, GetVehicleNumberOfWheels(vehicle) - 1 do`. The `0-3` in the tire and rim collider docs is wrong for bikes and six-wheelers. With three or more wheels 0 and 1 are the front, with two only 0.
- A bad wheel index is silent and getters return `0`, so check the index before you read `GetVehicleWheelHealth(...) == 0` as a destroyed wheel.
- `GetVehicleSteeringAngle` and `SetVehicleSteeringAngle` use degrees. `GetVehicleWheelSteeringAngle` returns the raw per-wheel value without that conversion: never compare the two directly.

(verified: `VehicleExtraNatives.cpp`, citizenfx/fivem 7ed0acb0)

## Vehicle State

- **`SetVehicleFlag` changes the model, not the vehicle.** Every vehicle of that model on this client reads the new flag, and stopping the resource does not restore it. It returns nothing useful, although the docs declare `bool`.
- Cfx vehicle natives raise no error on a bad vehicle, so `pcall` cannot detect one: they print to the client console and return `0` or `false`. Check `DoesEntityExist` first. `makeWheelFunction: No such entity` comes from any per-wheel native, `makeTrainFunction: ...` from a train native.
- `GetVehicleDashboardRpm`, `...Fuel`, `...Lights` and the other `GetVehicleDashboard*` natives without arguments return the last dashboard the game drew, and keep it after the player gets out. Check that the player is in a vehicle first.
- Built-in fuel use after `SetFuelConsumptionState(true)` is `time_step * RPM * fPetrolConsumptionRate * multiplier * 0.01`; the docs leave out the `0.01`. Only running vehicles with a player driver burn fuel. `SetVehicleFuelLevel` does not clamp: limit refuelling to the handling field `fPetrolTankVolume` yourself.
- `OverrideReactionToVehicleSiren(state, reaction)`: pass only 0, 1 or 2, also when `state` is false. One bad value is stored, and every later call is ignored until the player disconnects.

(verified: `VehicleExtraNatives.cpp`, citizenfx/fivem 7ed0acb0)

## Peds

- `SetPedModelHealthConfig(model, name)` changes the personality behind the model, and models share personalities: other ped models change too. Compare `GetPedModelPersonality` first. The name is not checked, and only a disconnect undoes the change.
- `AddHealthConfig` keeps the old values when the name exists, and configs survive a resource restart. After it, set the values you care about with the `SetHealthConfig*` natives. Those do nothing, silently, for a built-in config such as `Average` that no ped has used yet.
- Save clothing as collection plus local index, not as a global drawable, which can shift after a title update: `GetPedCollectionNameFromDrawable`, `GetPedCollectionLocalIndexFromDrawable`, then `SetPedCollectionComponentVariation`. The base game collection is `""`; `nil` raises an error. The `GetPedDrawableCollectionName` in the docs example does not exist.
- `SetPedCollectionComponentVariation` and `SetPedCollectionPropIndex` do nothing, silently, for an unknown collection or index. Check `GetPedDrawableGlobalIndexFromCollection(...) ~= -1` (`GetPedPropGlobalIndexFromCollection` for props) before you report success.

(verified: `PedExtraNatives.cpp`, `PedCollectionsNatives.cpp`, citizenfx/fivem 7ed0acb0)

## Weapons

- `SetWeaponRecoilShakeAmplitude` and `SetWeaponAccuracySpread` change the weapon itself: every ped with that weapon on this client. Nothing restores the old value, so save the getter's result first and write it back on stop. An unknown hash is ignored silently.
- `0.0` from `GetWeaponDamageModifier`, `GetWeaponComponent*Modifier` or `GetPlayer*Modifier` can mean unknown weapon, no such modifier, or a player this client does not know. Handle it before you multiply.

(verified: `WeaponExtraNatives.cpp`, `WeaponComponentExtraNatives.cpp`, `PlayerNatives.cpp`, citizenfx/fivem 7ed0acb0)

## Client-Wide Settings And Cleanup

- **Restore these in `onResourceStop`; they otherwise stay until disconnect:** `SetWeaponsNoAimBlocking`, `SetFuelConsumptionState`, `SetFuelConsumptionRateMultiplier`, `SetGlobalPassengerMassMultiplier` (default `0.05`), `SetVehicleXmasSnowFactor`, `SetFlyThroughWindscreenParams` (undo with `ResetFlyThroughWindscreenParams()`), `SetFallDamageMultiplier`, `SetPedMeleeCombatLimits` (default `1, 3, 3`).
- `SetWeaponsNoAutoswap`, `SetWeaponsNoAutoreload`, `SetFlashLightKeepOnWhileMoving`, `SetAimCooldown` and `SetPedTurningThresholds` reset themselves, but for every resource: when any resource that called one stops, that setting goes back to its default for all. Let one resource own each setting.
- Call those five only when the value changes, never per frame: each call registers one more stop handler.

(verified: `WeaponExtraNatives.cpp`, `VehicleExtraNatives.cpp`, `CombatNatives.cpp`, `FallDamageExtraNatives.cpp`, citizenfx/fivem 7ed0acb0)

## Entity Pools

- On the client `GetGamePool` accepts exactly `CPed`, `CVehicle`, `CObject`, `CNetObject` and `CPickup`; any other name or case raises `Invalid pool`, while the server returns an empty list. `CNetObject` holds networked objects only, no peds or vehicles. The order is pool slot order, so sort by distance yourself.
- Prefer `GetGamePool` over `FindFirstPed/Vehicle/Object/Pickup`: those share 64 handles across all resources, and only the matching `EndFind*` frees one - not the end of the loop, an error or a resource stop. When none is left they return `-1`; handle `0` is valid.

(verified: `PoolTraversalNatives.cpp`, `ServerGameState_Scripting.cpp`, citizenfx/fivem 7ed0acb0)
