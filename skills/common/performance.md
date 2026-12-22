# Performance And Cleanup Rules

CPU hot paths, caches and indexes, staged waits, lifecycle cleanup, and keeping all of it direct. Bandwidth and event cost: `skills/common/network-performance.md`; how to measure: `skills/common/debugging.md` -> Performance Debugging. Core event-security rules and the index of every section named "above"/"below": `skills/common/security-performance.md` -> Contents.

## Performance Rules

- Caches: trade RAM for CPU only on hot paths or expensive repeated work (FXServer is single-core CPU bound, but bad caches leak or add GC pressure). Precompute indexes, normalized config, lookup maps and encoded data; never cache cold-path data or values cheaper to recompute. Every cache needs an owner and a cleanup path tied to player/resource lifetime.
- Loops: avoid `Wait(0)` unless the logic must run every frame. Staged/adaptive waits:
  - Far or idle state: `Wait(1000)` or more.
  - Nearby polling: `Wait(500)`.
  - Active checks: `Wait(100)` or more.
  - Frame controls/draw calls only: `Wait(0)`.
  - Server waits resume on the 50 ms tick, never per frame: `skills/common/runtime.md` -> Threads And Waits.
- Prefer event/state-bag updates over always-running loops; never scan all players, entities, or pending requests every tick unless the list is small and the interval long.
- Inside loops, cache repeated natives and table lookups in locals: no repeated `PlayerPedId()`, `GetEntityCoords()`, `GetPlayerPed(...)`, or large table scans when a local value is enough.
- Lookups: build reverse indexes once for large config lists (`Items["INDEX"][name] = index`, same for `Jobs` and `Weapons`) - O(1) maps instead of loops scanning for one entry by name, ID, hash, or source.
- Require only the config modules the current script uses.
- Keep hot-loop payloads and state-bag data small (`skills/common/network-performance.md`).
- `GetGamePool('CVehicle')` (and `CPed`, `CObject`, `CNetObject`, client-only `CPickup`; other names raise an error on the client and return an empty list on the server) walks the whole pool: never per frame - scan on a slow timer, or track only entities you created or that entered a zone.
- No allocation in per-frame loops: no new tables, closures, string concatenation, or `json.encode` per iteration; reuse a table or rebuild only on change.
- CfxLua memory: table slots are 32 bytes (2x stock Lua) - 1024 `{x=, y=, z=}` take ~287 KB, 1024 `vector3` only the ~33 KB array (stored inline). Tables never shrink: replace one that spiked. Pre-size with `table.create(narr, nhash)`. `s = s .. x` in a loop is quadratic (1M appends: 19.6 s vs 23.7 ms with `table.concat`).
- Resolve hashes once: backtick literals or `joaat` at load time, never `GetHashKey` inside a loop.
- Long server loops: slice by time, not count. Each `Wait(0)` costs a 50 ms tick (latency ≈ slices × 50 ms), and queued net events all run in one tick. Budget ~8 ms per slice (`skills/common/database.md` -> Performance); walk an array or cursor, never `pairs` over a table that changes between slices:

```lua
local started = os.nanotime() -- inside a thread; integer ns, server only
for i = 1, #jobs do
    processJob(jobs[i])
    if os.nanotime() - started > 8000000 then
        Wait(0)
        started = os.nanotime()
    end
end
```

- Many timers: drive many deadlines from one thread (`skills/common/runtime.md` -> Threads And Waits).
- Algorithm first: replace all-pairs scans with a spatial index, per-tick sorting with a heap or wheel, full recomputation with incremental updates on flat arrays - then micro-tune. Re-measure every change under each load shape the resource sees (idle, crowded, bursty); a win on one shape can be a several-fold loss on another.

## What Things Cost On A Server

Timed on FXServer build 38435 (Linux) with a resource that repeats one operation. Another CPU moves the numbers, hardly their ratios.

| Operation | Time |
|---|---|
| one turn of a small arithmetic loop | 8 ns |
| call of a local Lua function | 21 ns |
| new two-element table | 0.12 us |
| native (`GetGameTimer`, `GetResourceState`, `GetConvarInt`) | 0.1 - 0.4 us |
| `string.format` with two values | 0.6 us |
| `msgpack.pack` of a table with four fields | 1 us |
| `GlobalState.key = number`, before any recipient | 1 us |
| `TriggerClientEvent` with four values, before any recipient | 2 us |
| `TriggerEvent` nobody handles | 2 us |
| `CreateThread`, `coroutine.wrap` | 4 us |
| `TriggerEvent` with one local handler; each further handler | 14 us; 10 us |
| `json.encode` of 40 rows with four fields | 21 us |
| `exports.resource:fn(x)` | 29 us |
| `msgpack.pack`, `msgpack.unpack` of those 40 rows | 34 us, 69 us |

- Inside one resource call functions, not its own events or exports: an export call costs as much as a thousand function calls.
- Across resources ask once for a list, not once per item. 200 export calls in one tick are 6 ms of its 50 ms.
- A thread or timer per player or item is for things that wait a long time; short work for many belongs in one loop.
- Arguments are packed for every call, also `TriggerClientEvent` to one player at a time. Several changes for one player in one tick belong in one event.

## Cleanup

- On player drop or resource stop, clean entities, objects, peds, vehicles, blips, zones, NUI focus, timers, callback entries, throttle tables, queue entries, state bags, local state, and player caches.
- Guard entity cleanup with `DoesEntityExist`.
- Delayed work that can outlive its owner: cancel with a generation token, not `ClearTimeout` (`skills/common/runtime.md` -> Threads And Waits).
- In loops over many players, wrap per-player work defensively so one bad player state cannot stop the whole loop.

## Anti-Overengineering

- No new framework, class system, event dispatcher, or generic module loader for a small resource.
- Security checks and performance caches stay direct and local unless the same pattern is reused enough to justify a helper.
- One clear validation block beats a generic validator that hides what the event accepts; one clear cleanup function beats many tiny cleanup abstractions in a small resource.
