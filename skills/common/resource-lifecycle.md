# Resource Lifecycle And Console

Use for what FXServer does when a resource starts, stops or is rescanned: `restart`/`ensure` order, lifecycle events, `provide`, `refresh`, manifest keys and globs, convars and commands. Basics of `ensure`, dependents and event names: `skills/common/runtime.md` -> Resource Lifecycle. Manifest layout: `skills/common/fxserver.md`. Secrets: `skills/common/server-hardening.md`.

All rules verified in citizenfx/fivem 7ed0acb0 (FXServer for FiveM Legacy and RedM); the files are named per group.

## Contents

Restart Order - Ensure, Restart And Categories - Refresh And Folders - Provide - Manifest Keys And Globs - Convars - Commands

## Restart Order

- `restart x` runs stop and start back to back in one console command. `onResourceStop` and `onResourceStart` fire immediately; `onServerResourceStop` and `onServerResourceStart` are queued and arrive on the next server tick, stop first.
- Clean up and save only in `onResourceStop`. After a restart the **new** instance receives `onServerResourceStop` with its own name, so cleanup placed there never runs for the old instance and wipes the fresh one.
- Reconnect to an optional provider from `onServerResourceStart`, never from `onResourceStart`: the `exports` proxy caches each function and clears it on the queued stop event, so inside `onResourceStart` an export you used before still points into the dead instance and throws `Execution of function reference in script host failed`. Connecting from the queued events only, behind a flag, also registers once when both resources restart in the same tick:
  ```lua
  local PROVIDER = "inventory"
  local connected = false

  local function connect()
      if connected or GetResourceState(PROVIDER) ~= "started" then return end
      connected = true
      exports[PROVIDER]:registerHook("swapItems", function(data) return data.count > 0 end)
  end

  AddEventHandler("onServerResourceStart", function(name)
      if name == PROVIDER or name == GetCurrentResourceName() then connect() end
  end)

  AddEventHandler("onServerResourceStop", function(name)
      if name == PROVIDER then connected = false end
  end)
  ```
- Never `TriggerClientEvent` to your own client script from server top-level code or `onResourceStart`: clients are told to start the resource only after that code has run, and still have to download it, so the event is lost. Let the client script request its state when it loads.
- Never clean up your own client script with an event sent from the server's `onResourceStop`: the client queues the event for its next tick but executes the stop that follows at once (that both arrive in one frame is inferred). Use `onResourceStop` in the client script.
- Never let a resource stop itself. `StopResource` refuses your own name and system resources such as `chat`, but stopping a resource you depend on stops you too, and `ExecuteCommand("restart " .. GetCurrentResourceName())` has no guard: both close your Lua state while the call is still running (a crash is inferred, not reproduced). Restart from another resource without that dependency.

(verified: `ResourceEventComponent.cpp`, `ServerResources.cpp`, `scheduler.lua`, `ResourceDependencyLoader.cpp`, `ResourceStopPacketHandler.h`)

## Ensure, Restart And Categories

- After `ensure [category]` on a running server, run `start [category]`. `ensure` restarts the members in name order; a dependency that sorts after its dependent stops that dependent again, and nothing starts it. `start` touches only the stopped ones.
- `restart [category]` does not exist: only `start`, `stop` and `ensure` accept bracket names, although the official command page says otherwise. `restart` prints `Couldn't find resource [category]`.
- While `server.cfg` is still executing, `ensure x` never restarts a started resource, also not through `ExecuteCommand` from a resource that loads during boot. Run `stop x`, then `start x`.

(verified: `ServerResources.cpp`, `ServerResourceList.cpp`)

## Refresh And Folders

- Run `refresh` after editing `fxmanifest.lua`, then check `GetResourceMetadata(name, "fx_version", 0)`. A syntax error in the manifest of a known resource prints nothing and leaves its metadata empty: on FiveM the next `ensure` prints `Started resource x` and runs no script, on RedM the resource refuses to start.
- Moving a resource folder and running `refresh` stops the running resource and its dependents and registers the new location as stopped. `ensure` them afterwards.
- Keep one folder per resource name. The scan goes level by level and keeps the first match, so an old `resources/ox_lib` beats the updated `resources/[ox]/ox_lib`; the only sign is an `exists in more than one place` warning.
- Put resources directly in `resources/` or in `[bracket]` folders. A plain folder is treated as a resource itself and never searched.

(verified: `ServerResourceList.cpp`, `LuaMetaDataLoader.cpp`)

## Provide

- `provide 'old_name'` redirects dependencies, `GetResourceState` and `ensure`, not exports: `exports.old_name:fn()` throws `No such export`. Register each export under the old name too:
  ```lua
  local Items = { water = { weight = 500 } }

  local function getItem(name)
      return Items[name]
  end

  exports("getItem", getItem)
  AddEventHandler("__cfx_export_old_inventory_getItem", function(setCB)
      setCB(getItem)
  end)
  ```
- As a consumer, call the provider by its real name. Lifecycle events carry only the real name, so an export cached under a provided name is never cleared: after the provider restarts, every call fails until your resource restarts too.

(verified: `ResourceManager.cpp`, `scheduler.lua`)

## Manifest Keys And Globs

- Give plural keys a table and singular keys a string. `server_scripts 'a.lua'`, `files 'x'` and `dependencies 'oxmysql'` are stored under a name nothing reads: no script, no file, no dependency, no warning. Write `server_script 'a.lua'` or `server_scripts { 'a.lua' }`.
- Never use a single `*` in a folder part: `modules/*/server.lua` matches nothing and `mod*/x.lua` matches only a folder named `mod`. Use `modules/**/server.lua`, which matches at every depth, `modules/server.lua` included. `*` in the file name works.
- Never call natives in `fxmanifest.lua`. Every unknown global there is a function that stores metadata and returns a function, so `if GetConvar('x', 'no') == 'yes' then` is always false, without an error. Decide in the scripts.
- A dependency cannot carry a version: `'ox_lib:3.30'` is looked up as a resource name and blocks the start. Compare `GetResourceMetadata("ox_lib", "version", 0)` in code.
- Write constraints exactly: `/server:4500`, `/onesync`, `/gameBuild:h4`. Names are case-sensitive, and an unknown one (`/gamebuild:h4`) blocks the start.

(verified: `resource_init.lua`, `ResourceMetaDataComponent.cpp`, `ResourceDependencyLoader.cpp`, `ResourceManagerConstraintsComponent.cpp`)

## Convars

- FXServer reads all convars in the `server.cfg` tree, `exec` files included, before the first resource starts, then runs the files line by line. A resource ensured above a `set` or `setr` line already sees that value; when `GetConvar` returns the default, look for a wrong name or `exec` path, not for the order. `sets` values do wait for their line.
- A convar once written with `setr` or `sets` stays public until the server restarts. A later `set` or `SetConvar` changes only the value, and a `setr` name still sends the new one to every client. Never reuse such a name for a secret.
- Read engine booleans with `GetConvarInt(name, 0) == 1`. `GetConvar` returns them as `"true"`/`"false"` whatever the cfg says, so `GetConvar("sv_lan", "0") == "1"` never holds. Convars you create with `set` keep their exact text.

(verified: `ServerInstance.cpp`, `Console.Variables.cpp`, `ServerConsoleReplication.cpp`, `ConsoleScriptFunctions.cpp`)

## Commands

- Prefix command names (`myres_heal`) and check permission inside the handler as well. When the name is already registered, `RegisterCommand` swaps in your handler but ignores your `restricted` argument, so an admin handler inherits the open access of an earlier `restricted = false` registration. Check an ACE the command does not create: `skills/common/give-value-hardening.md` -> ACE Permissions And Admin Authority.
- Never give a command and a convar the same name. Every convar also registers a command, so `RegisterCommand` then does nothing, silently. If the resource sets the convar itself, the command works until its first restart.
- Register public commands with `restricted = false`. A restricted command opened by `add_ace builtin.everyone command.<name> allow` in `server.cfg` works only until the resource stops: FXServer removes that entry with the command and nothing adds it back.

(verified: `ResourceScriptFunctions.cpp`, `Console.Variables.h`, `Security.cpp`)
