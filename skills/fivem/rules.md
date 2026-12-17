# FiveM Rules

For FiveM-only resources, or when a shared resource needs GTA V-specific behavior.

## Manifest

- `games { 'gta5' }` for FiveM-only resources; `games { 'rdr3', 'gta5' }` only when the resource is intentionally shared with RedM.
- No `rdr3_warning` in FiveM-only resources.
- Keep the common manifest rules from `skills/common/fxserver.md`.

## Resource Defaults

- Share logic in common client/server files only when the behavior is actually portable.
- Keep GTA V-specific peds, vehicles, weapons, controls, animations, and natives in FiveM files or clearly guarded branches.
- Do not assume RedM entity, weapon, ammo, or mount behavior matches FiveM.
- ESX Legacy by default (`skills/fivem/esx.md`): use it unless the project runs QBCore/Qbox or asks for a standalone resource. Another framework goes behind the small bridge in `skills/common/frameworks.md`.

## Entities And Natives

- Check GTA V / FiveM native names, hashes, signatures, and parameters in `references/natives/fivem-gta5-natives.md`; turn an entry into the Lua call with `skills/common/native-usage.md` (name conversion, `Citizen.InvokeNative` marshalling, out-pointer params, build gates).
- Verify GTA V hashes, parameter order, and return values before sharing a native wrapper with RedM.
- Treat GTA V vehicles, peds, props, weapons, and network ownership as FiveM-specific until confirmed portable.
- Do not rely on `SetBlipAsShortRange` for `AddBlipForArea` area blips; handle distance visibility manually when needed.
- Cache repeated native calls in loops (`skills/common/native-rules.md`); clean up spawned entities on resource stop and player drop (`skills/common/security-performance.md`).

## Blips

- `AddBlipForArea` area blips can stay visible at long distance even with `SetBlipAsShortRange(blip, true)` set; for short-range behavior, create/remove the blip by player distance or use another blip/marker shape that supports short-range visibility.
- See `memory/fivem/native-bugs.md` before building minimap behavior around area blips.

## Appearance

- Applying freemode appearance: avoid untested bulk sequences that call `SetPedHeadBlendData` and immediately apply mask component variations.
- Gate known risky masks, test component combinations on the target game build, and give apply flows rollback/fallback behavior.
- Check `memory/fivem/native-bugs.md` when debugging freemode mask/head blend crashes.

## Events And State

- Keep event names resource-prefixed with `:server:` or `:client:` side markers.
- The server owns money, inventory, jobs, permissions, ownership, rewards, cooldowns, and saved state.
- State bags are acceptable for visual state, but server-side validation remains required.

## FiveM For GTAV Enhanced

Check these before shipping or porting a resource to Enhanced ([Legacy vs Enhanced](https://docs.fivem.net/docs/developers/legacy-vs-enhanced/), checked 2026-11-30):

- Player IDs are released on disconnect and can go to the next player at once (documented by Cfx.re; the Enhanced server is partly closed source, so not checked in source - code for it anyway): after any yield, `source` may be someone else (`skills/common/runtime.md` -> The `source` Variable).
- NUI callback strict mode is on by default: another resource's NUI can no longer call your callbacks (`skills/common/nui.md`).
- A `stream_enhanced/` folder replaces the whole `stream/` folder (`skills/common/streaming.md`).
- OneSync big mode is the only mode, so player connect/disconnect events reach a client only for players in its range. State bag callbacks fire only while the entity exists, and values replicate only when explicitly set.
- Entity lockdown gains a `full` mode that also blocks client-created dummy objects.
- OneSync sync rate is set by `sv_syncTickRate` (default 60, range 1-120), replacing `sv_useAccurateSends`; the Legacy pass timing in `skills/common/network-performance.md` -> OneSync Send Cadence does not apply.
- Not yet on Enhanced or changed: Asset Escrow is not implemented, KVP files must be migrated (`citizenfx/kvdb-migrator`), Mono is replaced by .NET 10, resources can no longer be builders, and Mumble voice is deprecated and works only with `setr sv_mumble true` (`skills/common/voice.md` -> Enhanced).

## Compatibility Checks

Before moving FiveM code into a shared file, check native availability and parameter behavior, entity type behavior, animation/control names, weapon/ammo semantics, framework assumptions, and UI/NUI assumptions.
