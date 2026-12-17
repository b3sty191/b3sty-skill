# Changelog

## 2026-12-17 - Money units per framework, restart-safe resources, ESX first, audit tools that see more

### What this update helps with

**Money followed one unit that no framework uses.** "Integer cents everywhere" overcharged 100x on ESX/QBCore/Qbox, which take whole dollars, and VORP rejected the amounts. Money now follows each framework's unit; VORP/RSG keep integer cents and convert at the call.

**The persistence example could wipe another player.** It saved and cleared by `source` after waiting up to 10 s on drop; a player who got that ID in the meantime lost their data. It now clears per-source state before any yield and saves the captured snapshot by identifier.

**Resources no longer need `dependency` lines.** A declared dependency is stopped with its provider and never started again. New Restart-Safe Integration (`multi-resource.md`): `ensure` order in `server.cfg`, providers resolved per call, hooks/items/callbacks re-registered on the provider's `onResourceStart`.

**ESX Legacy is the default framework on FiveM.** New `skills/fivem/esx.md`, checked against es_extended 1.16.3: `removeMoney` returns `false` on overdraft and throws on `<= 0`, `addInventoryItem` skips the weight check, `job.onDuty`, callbacks, `ESX.RegisterCommand`, lifecycle events, ox_inventory mode.

**Smaller fixes in examples:** partial item grants taken back before a refund, `Bridge.RemoveCash` rejects negative/NaN amounts, throttles no longer block the first action after boot, `explosionEvent` rejects a NaN scale, `SetNuiFocus` described as client-only.

**Breaking for git-clone installs: the skill moved into `b3sty-skill/`.** Installs no longer receive `evals/` (vulnerable fixtures and the answer key) or `trigger-evals/`. The plugin manifest points at `./b3sty-skill` and skills.sh finds it there; a clone made directly into `~/.claude/skills/b3sty-skill` must be re-linked to the subfolder (README -> Install).

**Packaging:** `metadata.version` in `SKILL.md` and `version` in the plugin manifest (checked to match), so a stale install is visible. `scripts/sync_natives.py` refreshes the FiveM native reference from citizenfx/natives into a local cache that `search_natives.py` prefers; the bundled copy remains the offline fallback (the RedM reference has no public regeneration source and stays bundled). `memory/common/security-performance.md` no longer repeats the review checklists. The validator also runs on an installed copy alone and fails if repo-only material lands in the skill folder.

**More frameworks checked at source:** new `skills/fivem/qbox.md` (qbx_core 1.24.1, qb-inventory 2.2.3) and `skills/redm/rsg.md` (rsg-core 3.8.1, rsg-inventory 3.7.0). Notable traps: qb-inventory `RemoveItem` with a negative amount *adds* items; Qbox `HasGroup` passes for a secondary job and ignores duty, matches a citizenid string, and throws for an unloaded player; Qbox money calls round and accept a citizenid for offline characters; rsg-inventory turns a fractional amount into `1`; RSG `user` commands are unrestricted.

**Other content:** State Bag Lifecycle in `networking.md` (the old value is still in the bag inside a change handler, entities can resolve to `0`, handlers cannot reject); invisible `CreatePed` peds in RedM; a single-context fallback for ideation when no subagent tool exists.

**Evals:** new `fivem_esx_pawnshop` case (4 defects, 2 decoys); the VORP `buyBait` decoy now uses the `math.type` check the rules require, so an auditor following the rules no longer scores a false positive there.

**Audit tooling:**
- `b3sty_audit_ledger.py` reads calls spread over several lines, keeps `"https://..."` strings intact, finds `RegisterNetEvent(variable)` loops and the `AddEventHandler` that handles those names (`net_handler`), and adds `lib.addCommand`, QBCore/RSG commands, usable items, `registerHook` and `AddStateBagChangeHandler(nil, ...)`. Built NUI bundles in `dist`/`build` are scanned. On `fivem_admin_tools` it now finds all four net-reachable handlers instead of one.
- `validate_audit_findings.py` rejects backslash and drive-letter paths; `score.py` normalizes them, validates `findings.json` before scoring and reports precision.
- `check_lua_examples.py` handles `x += 1 -- comment` and flags `RegisterCommand` with no third argument.
- New `scripts/search_natives.py`: native lookup by Lua name, docs name or hash on any OS, no `rg` needed.
- Every script prints UTF-8 regardless of the console code page (Thai Windows cp874 crashed before). CI also runs on `windows-latest`.

## 2026-12-16 - Five wrong rules fixed, an admin example that let anyone give items, CfxLua facts checked at source

### What this update helps with

**The `/giveitem` example was exploitable.** It registered the command with `restricted = false` and then checked `IsPlayerAceAllowed(source, "command.giveitem")`. An unrestricted command also grants `builtin.everyone command.giveitem allow`, and every player inherits `builtin.everyone`, so the check passed for everyone. The example now registers the command restricted, parses arguments as digits only, and `SKILL.md` states the rule in Core Defaults (`skills/common/give-value-hardening.md`).

**Four more rules that produced wrong code**, each checked against the FXServer source:
- `AddEventHandler` is not a server-only guarantee: once the resource calls `RegisterNetEvent` for that name anywhere, clients can trigger it (`security-performance.md`).
- `json.decode` returns `nil, pos, msg` on bad input and does not throw, so `pcall` alone let `nil` through. Check the argument is a string and reject a `nil` result.
- `IsDuplicityVersion()` returns `1`, not `true`, like every BOOL native. `TriggerEvent` returns `2146290430` when no handler cancelled and `false` when one did (`networking.md`, `native-usage.md`).
- On the server, `Wait(0)` resumes on the next 50 ms tick, not the next frame. The server main thread ticks at 20 Hz (`runtime.md`).

**Stale facts:**
- The default FiveM build is 3889 on current artifacts, not 3258.
- `MySQL.startTransaction` is not experimental since oxmysql 2.14.2.
- The `__le` fallback disappeared around artifact 37346, not 37850.

**Numbers and money.** Integers from clients must pass `math.type(x) == "integer"`. The old `tonumber` plus `% 1` check accepted `"0x10"`, `" 10 "` and `5.0`. Money stays in integer cents, and a split is done by computing one share and subtracting it. Integer, hash and handle native parameters need integer-subtype numbers: a float arrives as its float32 bit pattern, so `5.0` becomes `1084227584`.

**Value flows that survive framework quirks.** The purchase template compares balance and item count before and after, because ESX and VORP `removeMoney`/`addItem` return nothing. It refunds when the grant does not land. Other new rules:
- An error from a caller-supplied callback during a batch rolls the batch back and is re-raised unchanged. Swallow-and-log is only for isolation boundaries such as one player's turn in an autosave loop (`security-performance.md` -> Callback Safety).
- Four save/load ordering rules behind past inventory dupes.
- Callback key separators, and `promise.state` being numeric.
- `ExecuteCommand` string building, and why a blanket deny on `builtin.everyone` also locks out admins.

**What the wire does to your data:**
- msgpack turns a holed array into a map, so never use `#` or `ipairs` on client tables.
- Client tables can carry metatables (function references): reject them before indexing.
- lua-rapidjson writes NaN and Inf as invalid JSON and cuts floats to 14 decimals.
- oxmysql: a `nil` inside positional parameters, batch `prepare` taking an array of arrays, `TINYINT(1)` coming back as a boolean, and multi-row inserts returning only the first id.

**CfxLua and server cost:**
- A table of CfxLua extensions with exact arity. `table.create(n)` without the second argument errors, so write `table.create(n, 0)`. Also covered: `?.` limits, `defer`, and what `debug` and `load` keep in the sandbox.
- Strict `table.sort` comparators.
- Vector precision and equality.
- Table slots cost 32 bytes (twice stock Lua). `vector3` values are stored inline. Tables never shrink. Building a string with `..` in a loop is quadratic.
- One export call packs and unpacks msgpack both ways and starts a coroutine.
- `Entity(e).state` builds a new proxy on every access.
- `GetPlayers()` returns strings.
- A per-recipient `TriggerClientEvent` loop packs K times. Pack once instead (`msgpack.pack_args` + `TriggerClientEventInternal`, or `lib.triggerClientEvent`).
- All sleeping threads and timeouts sit in one list scanned every tick. `ClearTimeout` only cancels within the activation that created the timer; after that, use generation tokens.
- Slice long server loops by time with `os.nanotime`; each yield costs a 50 ms tick.

**Performance mode measures before it guesses.** `modes/perf.md` adds the server profiler (`profiler record 500`, `profiler view`) and a best-of-N micro-benchmark with `os.nanotime` and `collectgarbage("count")`. It also notes that FXServer runs the collector in generational mode, and asks for every change to be re-measured under each load shape.

**Labelled as unverified instead of stated as fact:** ID reuse on FiveM Enhanced (documented by Cfx.re, not checkable in source), the 120 s life of a temporary ID for a player who never arrives, the Legacy-only OneSync send cadence (Enhanced uses `sv_syncTickRate`), and the conflicting guidance on cancelling `explosionEvent`.

**Evals and CI:**
- New `fivem_admin_tools` review case: an unrestricted ACE-gated command, a net-registered "server-only" payout, `pcall(json.decode)` used as validation, and a float amount that reaches KVP as a bit pattern, each with a correct look-alike decoy.
- `scripts/check_lua_examples.py` now also lints the skill's own examples. It fails on `== true` against a native call and on an unrestricted command gated by its own `command.*` ACE. Mark an intentional wrong example with `<!-- lua-check: wrong-example -->`.

## 2026-11-30 - FiveM Enhanced, a ledger that reads the manifest, a benchmark that checks the bug

### What this update helps with

**FiveM for GTAV Enhanced.** Each change was checked against the Cfx.re docs (`legacy-vs-enhanced`):
- A server ID is reused at once after a disconnect on Enhanced. Legacy wraps only at 65535. `skills/common/runtime.md` and `give-value-hardening.md` used to call reuse during an `.await` practically impossible. They now say to capture the identifier or character before the yield and apply the result to that character. The hardened example releases only its own lock.
- NUI callback strict mode is on by default on Enhanced. A blocked call gets 403 there and 404 on Legacy (`skills/common/nui.md`).
- `stream_enhanced/` replaces `stream/` on Enhanced when present (`skills/common/streaming.md`).
- The new FiveM Enhanced section in `skills/fivem/rules.md` lists the rest: big mode only, state bag callbacks, `full` lockdown, no escrow, KVP migration, .NET 10, no builder resources, Mumble deprecated.

**Audit ledger sides.** `scripts/b3sty_audit_ledger.py` reads `client_scripts`, `server_scripts` and `shared_scripts` from `fxmanifest.lua`, with `*` and `**` globs. It sets each unit's `side` from where the file actually loads: `client`, `server`, `shared` or `unlisted`. `side_from` says whether that came from the manifest or from the rule. A `:client:` event in a client file was reported as server, and `RegisterNuiCallback` (the casing in the Cfx Lua docs) was not detected at all. Both are fixed and covered by the selftest, along with `RegisterRawNuiCallback` and `__cfx_nui:` handlers.

**A benchmark that gives credit for the right bug only.**
- `evals/score.py` used to accept any finding on the right file with one keyword. "Marker text on the HUD may not display fully" counted as the `Wait(0)` loop. A finding now needs a trace step on the defect's line range and a claim that names its mechanism. Terms are mostly code tokens, so findings written in Thai still match.
- `min_severity` now separates strict recall from lenient recall, and both are broken down by `category`.
- `--check-key` verifies every anchor against the fixtures.
- An installed skill ships `evals/`, answer key included. `evals/prepare_blind_run.py` builds a workspace with only the rules and the case, and fails if anything from the key leaked in. Grading happens afterwards from the repo. CI runs the leak check.
- New `fivem_daily_reward` case: a daily reward that pays whoever holds the ID after the awaits, a double claim with no lock, and a weekly claim done right as the decoy.

## 2026-11-26 - Native component hooks, learned the hard way

### What this update helps with

**Writing a native add-on component that touches resources.** `skills/common/fxserver-components.md` has a new section, Hooks And Process Lifecycle, from building four add-ons (pack installer, pre-start backdoor gate, dependency auditor, OneSync scope explainer) against artifact 38781. Every line was checked against citizenfx/fivem `8cbec36a`:
- The txAdmin host loads your component too but never fires `OnServerCreate`. A convar read from a resource hook there is null, and on a live server that kept the whole box down with a SIGSEGV before any log line.
- `ServerResources` scans at `OnServerCreate` order 50, so a lower order can drop resources in before the scan.
- `OnBeforeStart` returning `false` cancels a start.
- `dependencies { }` is stored as `dependencie`.
- Exports reach the dispatcher once per consumer, and the caller comes from the script runtime stack, except for JS.
- The official impl is stripped and hidden-visibility: only virtuals and inlines are usable.
- A keyless boot test starts no resource at all, so it proves load and guard only.

**`ensure [category]` collisions.** `ensure [maps]` also starts cfx-server-data's `[gamemodes]/[maps]` (`skills/common/fxserver.md`).

**A new common error:** a component crashing the txAdmin host at boot, with how to map the faulting address to the library.

## 2026-11-25 - VORP layer, fresher platform facts, evals you can trust

### What this update helps with

**VORP servers.** New `skills/redm/vorp.md`, checked line by line against VORPCORE source (vorp_core 3.4, vorp_inventory 4.5, vorp_lib 0.5). It has the exact argument order of every inventory export, since the callback sits in a different slot almost every time. It also covers traps no doc mentions:
- `addCurrency` validates nothing: a negative amount subtracts.
- `addItem` never checks capacity and can yield.
- `subItem` with metadata returns `true` even when the stack is short.
- Re-registering a usable item silently replaces the first.
- Context-menu whitelisting covers only the event name, so the arguments stay client-controlled.

**Facts that changed in 2025-2026**, each checked at source:
- `lua54 'yes'` is deprecated.
- OneSync is forced on (citizenfx/fivem `19fa3d5`).
- `xbl`/`live` identifiers are retired, and a player's `license` can change since the Account Security Update.
- ox_lib development is back at `overextended/ox_lib`, so the CommunityOx fork is archived. Use at least 3.32.1, which fixes the nearby-player crash.
- txAdmin v8 renamed events (`playerHealed`, `scheduledRestartSkipped`) and moved host settings to `TXHOST_*`.

Three claims from the source report did not hold up and were left out:
- that strings no longer coerce in arithmetic;
- that `json.decode` changed;
- that `sv_replaceExeToSwitchBuilds` is fully deprecated.

**Evals that measure something.**
- Fixtures no longer name their own bugs. The validator fails if one says `PLANTED`, and the README says to audit a copy outside the repo.
- The `fivem_shop` XSS case now really is cross-player (the last buyer's name is broadcast to everyone). It used to show only the viewer's own name, which an auditor rightly rejected as self-XSS.
- A finding can satisfy only one expectation (it used to inflate recall), catches report how many were `confirmed`, and decoys - correct code that looks risky - count false positives.
- New hint-free `redm_vorp_trader` case: 6 defects, 2 decoys.
- Review mode now treats performance as an invariant a full audit never skips.
- New `trigger-evals/` (`claude plugin eval`) checks that the skill loads for CFX work and not for Python, React, or Roblox Lua.

## 2026-11-25 - Lean rewrite: one skill, no commands to remember

### What this update helps with

**Easier to use.** The four slash commands are gone. Ask in plain words ("review this resource", "make me a shop script", "why is my server lagging", "give me ideas for...") and the skill picks the right workflow from `modes/` by itself. The README is a third of its old size: install, examples, done.

**Less paid on every session.** In Claude Code, the plugin used to add ~778 tokens of skill and command descriptions to *every* session, FiveM or not. Now one description of 505 characters (was 989), and the four command descriptions are gone.

**Less paid per task.** Measured on this branch:

| What the agent loads | Before | After |
|---|---|---|
| `SKILL.md` | 14,710 B | 12,201 B |
| Review workflow | 9,020 B (`commands/b3sty-review.md`) | 7,538 B (`modes/review.md`) |
| All rule files (`skills/`) | 248,088 B | 221,907 B |
| Memory (`memory/`) | 43,407 B | 40,260 B |

**Same quality.** Every rule file was rewritten without dropping a rule, number, API name, caveat, or verified tag. An independent audit compared every old file against its new version; the 10 regressions it found (mostly code examples) were restored. Planted-bug evals were run twice per version on the same fixtures, with the `PLANTED` comments stripped so the auditor cannot read the answers:

| Run | fivem_shop | redm_stable | Total |
|---|---|---|---|
| Before, run 1 | 5/7 | 1/2 | 6/9 |
| Before, run 2 | 5/7 | 1/2 | 6/9 |
| After, run 1 | 5/7 | 1/2 | 6/9 |
| After, run 2 | 5/7 | 2/2 | 7/9 |

Both versions miss the same two: the NUI `innerHTML` sink is rejected as self-XSS (only the viewer's own name reaches it), and the `Wait(0)` loop is a performance issue, not a security finding.

### If you used the commands
`/b3sty-review`, `/b3sty-perf`, `/b3sty-new-resource`, and `/b3sty-ideate` are now `modes/review.md`, `modes/perf.md`, `modes/new-resource.md`, and `modes/ideate.md`. Ask for the task instead, or invoke the skill directly (`/b3sty-skill review ./my_resource`).

## 2026-11-25 - Verified FXServer know-how + per-task token diet ([#6](https://github.com/b3sty191/b3sty-skill/pull/6))

### What this update helps with

**Your agent spends fewer tokens per task.** No rule was removed. Here is what was reorganised:

| What the agent loads | Before | After |
|---|---|---|
| `SKILL.md` on every invocation | ~4.1k tok | ~3.4k tok |
| Security rules for a server event, callback, or DB write | ~13k tok (one 52.7 KB file) | ~4.4k tok (core file only) |
| A typical server-event task (SKILL.md + core security) | ~17.5k tok | ~8k tok (-54%) |
| Looking up one native | risk of reading a 2.3 MB / 5.0 MB file | `rg` the name or hash, read only that entry |

**It stops two pieces of wrong advice.**
- Restarting a framework or dependency does **not** restart the resources that depend on it. They stop and stay stopped (`ResourceDependencyLoader.cpp`). The skill used to say the opposite.
- `INSERT ... ON DUPLICATE KEY UPDATE` is now advised only where the resource owns row creation. It recreates rows deleted while the player is online.

**It catches bugs the skill used to miss.** All of these were verified in FXServer/FiveM source, an offline regression test, a kill -9 crash harness, or on a live server:
- **Item/money dupes and rollbacks in save code:** monotonic `save_seq` guard, both players of a trade saved in one transaction, catalogs reloaded build-aside then swapped, never deciding a save from a client-sent flag, gating reconnects while the last save is in flight.
- **Data lost at restart:** the txAdmin 5 s shutdown default vs a real ~11 s save, `stop`/`quit`/`kill` giving no save window, detecting an unclean stop with a KVP marker.
- **Server hitches:** one-frame full saves (~220 ms at 2048 players), KVP fsync per write, Lua->JS packing for oxmysql, generational GC pauses, multi-row `UPDATE ... JOIN` batching.
- **"Desync" that is really the engine:** OneSync send cadence and range tiers, the 128 (RedM 32) player-slot cap, the 424 m 2D culling radius, `weaponDamageEvent` field meanings, the `netGameEvent` and `http_*` rate limiters.
- **Confusing runtime failures:** `return nil, reason` across exports, empty `SCRIPT ERROR` from a failing export, `GetGameTimer()` not being per-tick, hash-call argument mangling (`0xDEADBEEF`), `__le` no longer derived from `__lt` on artifact 37850+.
- **Exposure:** `/perf` is public without basic auth, plain `set` convars are readable by every resource (`add_convar_permission`), limits for admin/AI tools that run console commands, 10 known ESX Legacy 1.15.2 holes.
- **Operations:** artifact upgrade/rollback by directory swap, systemd cgroup killing a server started from a oneshot unit, `onesync_logFile`, offline Lua tests and crash-consistency harnesses, and native C++ components (`skills/common/fxserver-components.md`).

### If you link to the old layout
These sections moved verbatim out of `skills/common/security-performance.md`. Their headings are unchanged, so update the path only:
- `give-value-hardening.md`: Give-Value Event Hardening, ACE Permissions And Admin Authority, Abuse Handling
- `client-input-validation.md`: Sync Safety, NUI Callback Hardening, Entity And Net ID Validation, Built-in Client Events, Position And Interaction Checks
- `server-hardening.md`: Config, Convars, And Secrets; Logging And Secrets; Server Hardening And Operations
- `performance.md`: Performance Rules, Cleanup, Anti-Overengineering
- `review-questions.md`: Review Questions

## 2026-11-24 - Memory from a production server ([#4](https://github.com/b3sty191/b3sty-skill/pull/4))

- Added the Net Event Guard Injection pattern (a per-event guard injected into every resource without editing handlers).
- Added two errors: per-frame animation tied to FPS, and framework net events never reaching a plain `AddEventHandler`.
