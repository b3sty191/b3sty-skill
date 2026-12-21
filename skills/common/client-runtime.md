# Client Runtime

Use for client Lua that depends on when scripts start, what survives a restart or a disconnect, client KVP storage, native errors, or resmon numbers. Shared thread and event rules: `skills/common/runtime.md`; calling natives: `skills/common/native-usage.md`; the NUI page: `skills/common/nui.md`; measuring: `skills/common/debugging.md` -> Performance Debugging.

## Contents

Joining And Start Order - Frames And Waits - Client Storage (KVP) - What Client Lua Does Not Have - Native Failures - Reading resmon - Cleanup And Downloads - Review Questions

## Joining And Start Order

- Never put client init in `onResourceStart`. While a player joins, that event fires before any client script is loaded, so your handler misses it; it only works for resources started later, which is why it passes every `ensure` test. Use `onClientResourceStart`, which is queued until the first tick:
  ```lua
  AddEventHandler("onClientResourceStart", function(resourceName)
      if resourceName ~= GetCurrentResourceName() then return end
      TriggerServerEvent("myres:server:ready")
  end)
  ```
- `GetResourceState("other") == "started"` does not prove on a joining client that `other` has registered its exports: the state changes before its scripts run. Call other resources from a `CreateThread` body or `onClientResourceStart`, not at file level.
- On join, no thread, timer or queued event runs until the client files of all resources have executed. The first `CreateThread` body can therefore use every other joined resource's file-level code without a startup `Wait` (code behind a file-level `Wait` is the exception).
- Keep file-level code light. The loader checks its 15 ms budget only between resources, so one slow resource blocks the frame and delays all the others.

(verified: `ResourceScriptingComponent.cpp`, `ResourceEventComponent.cpp`, `ScriptHandler.cpp`, citizenfx/fivem 7ed0acb0)

## Frames And Waits

- A client `Wait(n)` ends on the first frame at least `n` ms after the yield, never earlier. At 60 FPS `Wait(1)` to about `Wait(15)` cost the same as `Wait(0)`, and `Wait(17)` usually takes two frames. To save CPU, wait clearly longer than a frame.
- Never pace movement or timers by loop count: `Wait(16)` is not "60 times a second". Scale by `GetFrameTime()` or a `GetGameTimer()` difference.
- A client loop that never yields freezes the game. After 45 seconds FiveM closes it with `FiveM has stopped responding (script deadloop)` and lists the script stack, for example `myres: event foo <- root`. Ask the player for that line: it names the resource and event.

(verified: `ScriptHost.cpp`, `ResourceTimeWarnings.cpp`, citizenfx/fivem 7ed0acb0)

## Client Storage (KVP)

- Client KVP is shared between servers. It is one database in `%AppData%\CitizenFX\kvs`, used by FiveM and RedM, and the key is only `res:<resource>:<key>`. A resource with the same name on another server reads and overwrites your values, so put a server id in every key.
- Any client resource can read another resource's KVP with `GetExternalKvpString(resource, key)`. Never store tokens, admin flags or secrets there, and treat what you read as player input: the server validates anything that matters.
- `SetResourceKvp(key, value)` takes a string. `0` and `false` raise `Argument at index 1 was null`, other numbers become text: pass `tostring(value)` or JSON, or use `SetResourceKvpInt`.
- A missing key gives `nil` from `GetResourceKvpString`, but `0` from `GetResourceKvpInt` and `0.0` from `GetResourceKvpFloat`, the same as a stored zero. `GetResourceKvpInt("volume") or 50` is never 50. Use a string key when "not set" matters.
- Read a key with the getter that matches its setter; the wrong one raises a Lua error. Changing a setting's type needs a new key name. (inferred: the type error comes from msgpack, which is not in the source tree)
- Save with the `NoSync` variants (`SetResourceKvpNoSync`, `DeleteResourceKvpNoSync`): the plain ones flush the disk on every call. `FlushResourceKvp` is server-only, and the client does not need it: NoSync data is already with the OS, so only a power loss or OS crash can lose it. (inferred from LevelDB's documented write options)
- Save when the value changes, not in `onResourceStop`: that event is suppressed when the session shuts down on disconnect.

```lua
-- server.cfg: setr myres_server_id "my-server"
local prefix = GetConvar("myres_server_id", "default") .. ":"

local function saveSetting(key, value)
    SetResourceKvpNoSync(prefix .. key, json.encode(value))
end

local function loadSetting(key, default)
    local raw = GetResourceKvpString(prefix .. key)
    if not raw then return default end
    local value = json.decode(raw)
    if value == nil then return default end
    return value
end
```

- Always reach `EndFindKvp`. Find handles come from one pool of 64 for all resources and nothing else frees them, not even a restart. When the pool is empty `StartFindKvp` returns `-1`, and `FindKvp(-1)` looks like an empty store:

```lua
local function listKeys(prefix)
    local handle = StartFindKvp(prefix)
    if handle == -1 then return nil, "no free find handle" end

    local keys = {}
    local key = FindKvp(handle)
    while key do
        keys[#keys + 1] = key
        key = FindKvp(handle)
    end

    EndFindKvp(handle)
    return keys
end
```

(verified: `KVScriptFunctions.cpp`, `CitizenMount.Shared.cpp`, `ResourceNetBindings.cpp`, citizenfx/fivem 7ed0acb0)

## What Client Lua Does Not Have

- No `os` and no `io` table: `os.time()`, `os.date()`, `os.clock()`, `os.nanotime()` and `io.open()` raise `attempt to index a nil value`. Check this first when moving code into a shared file. Time with `GetGameTimer()`, store with KVP, take dates from the server.
- `SaveResourceFile` is server-only. (verified: `LuaScriptRuntime.cpp`, citizenfx/fivem 7ed0acb0)

## Native Failures

- `native <16 hex digits>: exception at address ...` is a native that crashed on its arguments, turned into a Lua error. It ends that thread or handler, not the game, and `pcall` catches it. Look the hash up in `references/natives/` and fix the argument instead of wrapping the call.
- FiveM skips some calls without a message when an index is too large, and returns `0`/`false`: component ids above 11 in `SetPedComponentVariation` and its getters, vehicle window indexes above 7, and in `NetworkOverrideClockTime` hours above 23 or minutes/seconds above 59. Midnight is `0`, not `24`.
- `SetBit`, `ClearBit`, `SetBitsInRange` and `StringToInt` are disabled in both games and return `0`/`false`; so is `SetInstancePriorityMode` (prop density) on FiveM. Use Lua's `|`, `&`, `~`, `<<` and `math.tointeger`.

(verified: `ScriptInvoker.cpp`, `codegen_out_pointer_args.lua`, `scrEngine.cpp`, `NativeFixes.cpp`, citizenfx/fivem 7ed0acb0)

## Reading resmon

- `CPU msec` is an average over 64 frames. A 6.4 ms stall once every 64 frames reads as a harmless 0.10 ms: for loops that sleep, use `profiler record` to see the spike.
- Compare `CPU msec` with `CPU (inclusive)`. When a resource triggers its own event, or an export calls back into its caller, the nested run is missing from `CPU msec` and appears only in the inclusive column.
- Time inside an export is charged to the resource that owns the export. A high number there can be a caller that spams it.
- `Time %` is the share of all script time, not of the frame. Only `[Total CPU]` shows a frame share (`-` on RedM).
- `Memory` is the script heap only, refreshed at most every 500 ms. Models and textures are not in it; on FiveM look at `Streaming`, which counts assets the resource still holds. If it only grows, release calls such as `SetModelAsNoLongerNeeded` are missing.
- The NUI page runs in its own process and is not in resmon: profile it with the browser devtools.
- The `Resource time warning` box (average above 6 ms) is computed only while resmon is open, so its absence proves nothing.

(verified: `ResourceMonitor.cpp`, `ResourceMonitor.h`, `ResourceTimeWarnings.cpp`, citizenfx/fivem 7ed0acb0)

## Cleanup And Downloads

- Delete every entity you created in `onResourceStop`. FiveM gives each resource its own game script thread and cleans up what is registered to it; RedM runs all resources on one shared thread, so nothing is cleaned per resource. (verified: `ResourceMissionCleanup.cpp`, `ScriptHandler.cpp`; inferred: what the game does to each entity type)
- On FiveM an entity created inside an export belongs to the resource that owns the export and is cleaned up with that one, not with the caller.
- Client scripts, shared scripts and `files {}` ship as one `resource.rpf`; changing one line makes every player download all of it again. Put large, rarely changed media in its own resource, or in a `file_set` that the client loads with `RequestResourceFileSet(name)`. (verified: `ResourceFilesComponent.cpp`, `CachedResourceMounter.cpp`)

## Review Questions

- Does client init run on join, not only after `ensure`?
- Does every KVP key carry a server id, and does every find loop reach `EndFindKvp`?
- Is anything secret or authoritative kept in client KVP?
- Does a shared file use `os` or `io`?
- Were `CPU (inclusive)` and a profiler recording checked before calling a resource cheap?
