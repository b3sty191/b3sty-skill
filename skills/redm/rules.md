# RedM Rules

For RedM-only resources, or when a shared resource needs RDR3-specific behavior.

## Manifest

- `games { 'rdr3' }` for RedM-only resources; `games { 'rdr3', 'gta5' }` only when the resource is intentionally shared with FiveM.
- Include the required `rdr3_warning` entry whenever RedM is supported. A RedM server refuses to start the resource unless the sentence matches exactly, asterisks around `*will*` included; it also refuses resources without `fx_version`.
- Keep the common manifest rules from `skills/common/fxserver.md`.

## Resource Defaults

- Share logic in common client/server files only when the behavior is actually portable.
- Keep RDR3-specific peds, horses, wagons, weapons, controls, animations, and natives in RedM files or clearly guarded branches.
- Do not assume FiveM entity, weapon, ammo, vehicle, or control behavior matches RedM.
- Framework-free by default; if the project already runs a RedM framework, isolate its code behind small local adapters.

## Entities And Natives

- Check RDR3 / RedM native names, hashes, signatures, and parameters in `references/natives/redm-rdr3-natives.md`; turn an entry into the Lua call with `skills/common/native-usage.md` — hash-only natives via `Citizen.InvokeNative`, `Any*` struct packing, confidence policy, and build gates all apply heavily to RDR3.
- Verify RDR3 hashes, parameter order, and return values before sharing a native wrapper with FiveM.
- Treat horses, mounts, wagons, ped components, weapons, ammo, and scenario behavior as RedM-specific until confirmed portable.
- Known native quirks: `memory/redm/native-bugs.md`. Caching: `skills/common/native-rules.md`. Cleanup: `skills/common/security-performance.md`.

## Server Calls That Do Nothing

- The server forwards some natives to a client by GTA V hash. Where the RDR3 hash differs, the client drops the call without an error: `FreezeEntityPosition`, `SetEntityHeading`, `SetEntityRotation`, `SetPlayerModel`, `SetPlayerInvincible`, `GiveWeaponToPed`, `SetVehicleDoorsLocked`. Trigger your own client event instead. `SetEntityCoords` has the same hash in both games.
- Do not create peds with server `CreatePed`. It is sent in GTA V's argument layout (`pedType` first), so the ped never appears although you get a non-zero handle (inferred from the native signatures). Create peds and horses on a client.

## Server Reads

- These return a constant on RedM, never data, so a check built on them always passes: `GetEntityHealth`, `GetPedArmour`, `GetPedCauseOfDeath`, `GetSelectedPedWeapon`, `GetPedInVehicleSeat`, `GetVehicleDoorLockStatus`, `GetEntityAttachedTo` (`0`); `GetPlayerInvincible`, `IsEntityPositionFrozen`, `IsPedRagdoll` (`false`); `GetPlayerMaxHealth` (`100`); `GetPlayerWeaponDamageModifier` (`1.0`).
- Never call `GetVehicleNeonColour` on a RedM server: it reads missing data without a null check, which can crash the process.
- `GetEntityCoords(pickup)` gives only the corner of the map sector, up to 54 m off in x and y and 69 m in z. Store the position when you create the pickup.
- Horses and animals have `GetEntityType` 1 and are in `GetAllPeds()`. Wagons have type 2, but `GetVehicleType(wagon)` is nil. Tell them apart with `GetNetTypeFromEntity`: 0 animal, 7 ped, 12 player, 15 wagon, 21 horse. These numbers differ from FiveM's; `SetColshapeEntityType` uses them too.
- Prop sets (17), anim scenes (18) and herds (20) also reach `entityCreating`, with entity type and model `0`. Do not cancel on `0` alone.
- Entity lockdown `no_dummy` acts like `relaxed` on RedM, and `relaxed` also deletes client-created objects, pickups, prop sets and anim scenes.
- (verified: `ServerRPC.cpp`, `ClientRPC.cpp`, `SyncTrees_RDR3.h`, `ServerGameState.cpp`, `ServerGameState_Scripting.cpp`, citizenfx/fivem 7ed0acb0)

## Spawned Peds

- A human ped from `CreatePed` has no outfit applied and renders **invisible** until one is set. Apply a variation right after creation: `Citizen.InvokeNative(0x283978A15512B2FE, ped, true) --[[_SET_RANDOM_OUTFIT_VARIATION]]` for a random outfit, or the metaped outfit natives for a specific one. The reference rates this native's BOOL as inferred (medium confidence): keep `true`, the value in common use, and confirm the ped renders on your build.
- Request the model with a timeout before `CreatePed` and release it with `SetModelAsNoLongerNeeded` after (`skills/common/streaming.md`); a ped spawned from an unloaded model fails silently.
- Delete spawned peds on resource stop and when their owning player drops, guarded with `DoesEntityExist`.

## Entity Health

- Never use server-side `GetEntityHealth(entity)` in RedM: it always returns `0`, also for live entities. `onPedDeath` and `onPedHealthChanged` never fire for the same reason.
- Client-side health reads are fine for UI or visuals, but client-reported health is untrusted for rewards, damage, permissions, or anti-abuse checks.
- For server-side decisions keep server-owned eligibility/health-like state, or validate through server-controlled action state instead of a direct health native read.
- If a resource must accept client-reported health: clamp and type-check it, rate-limit updates, compare it against expected server-side state, and never make it the only condition for a valuable outcome.

## Vehicle State

- In RedM server code, `GetVehiclePedIsIn(ped, false)` still returns the last vehicle after the ped got off. Check `IsPedInAnyVehicle(ped, false)` first; use a small wrapper that returns `0` when the ped is not currently in a vehicle.
- For riders use the RedM server natives `GetMount(ped)` (horse handle or `0`) and `IsPedOnMount(ped)`; a horse is not a vehicle.
- Do not grant rewards, vehicle access, or ownership changes from a non-zero vehicle handle unless the current seated state is verified.

## Ammo

- GTA V also has `SetPedAmmoByType`/`GetPedAmmoByType` (same hashes in both games: set `0x5FD1E1F011E76D7E`, get `0x39D22031557946C1`), but the stale reserve-ammo bug and the `RemoveAllPedAmmo` reapply workaround below are RedM-specific: keep that wrapper behind a RedM guard and use the plain native in FiveM.
- Do not rely on direct RedM ammo set/remove natives alone when setting or reducing reserve ammo by type.
- Wrap it instead: record the requested ammo type and amount in the resource-owned ammo map (local player state/helper), then clear ammo with `RemoveAllPedAmmo(ped)` and reapply the full map, so a later call for another type cannot restore a stale value.
- Reference wrapper `SetAmmoByType(ammoType, amount)`: `memory/redm/native-bugs.md`.

## Weapon Cosmetics

- For RedM weapon components, verify the final held weapon entity when visual output matters; ped-level component checks can succeed while the held weapon does not render the cosmetic.
- Keep deny/fallback lists for known non-rendering longarm cosmetics instead of offering every shared component as supported.
- Test shared longarm components on the actual weapon models the resource uses before moving the code into a shared cosmetic system.

## Events And State

- Keep event names resource-prefixed with `:server:` or `:client:` side markers.
- The server owns money, inventory, jobs, permissions, ownership, rewards, cooldowns, and saved state.
- State bags are acceptable for visual state, but server-side validation remains required.
- `Entity(ent).state` works only on networked entities. On a local entity RedM stores nothing, reads nil and raises no error; use a Lua table keyed by handle.
- `gameEventTriggered`, `entityDamaged` and the `CEvent...` client events do not exist on RedM.
- RedM raises no server event for fires, particle effects or control requests, so `CancelEvent()` cannot stop them. `block_net_game_event "FIRE_EVENT"` blocks one kind for everyone.

## Client Limits And Differences

- Delete every ped, object, vehicle and blip yourself in `onResourceStop`. All RedM resources share one script thread, so nothing is removed for you (inferred from the thread code).
- One client holds 110 networked peds (horses and animals count, players do not), 60 objects and 40 vehicles. Raise this in the server config with `increase_pool_size "CNetObjPedBase" 110`, `"CNetObjObject" 100` or `"CNetObjVehicle" 40`, the documented maximum increases.
- `RegisterKeyMapping` has 128 slots for all resources together; further mappings are dropped silently. The mapper argument is ignored, and an unknown key name leaves the mapping unbound.
- `RegisterRawKeymap(name, onDown, onUp, vkCode, canBeDisabled)` is RedM only. Down comes first; the example in the native docs has them swapped.
- `CreateRuntimeTxd`, `CreateRuntimeTextureFromDuiHandle` and `AddReplaceTexture` are nil, so a DUI cannot be put on a texture that way.
- `SetWeatherCycleEntry`, `ApplyWeatherCycles` and client `GetVehicleType` can be called but do nothing; checking that the global exists proves nothing.
- `DrawLine`, `DrawPoly` and `DrawBox` share 1024 requests per frame across all resources; the rest is dropped.
- Pass `RegisterFontId(name) + 31` to `SetTextFontForCurrentCommand`: IDs 0-30 are the game's fonts.
- (verified: `EntityStateBags.cpp`, `GameEventFunctions.cpp`, `ScriptHandler.cpp`, `GameInput.cpp`, `InputNatives.cpp`, `GraphicsNatives.cpp`, `sfFontStuff.cpp`, citizenfx/fivem 7ed0acb0)

## Compatibility Checks

Before moving RedM code into a shared file, check native availability and parameter behavior, entity type behavior, horse/mount/wagon assumptions, animation/control names, weapon/ammo semantics, framework assumptions, and UI/NUI assumptions.
