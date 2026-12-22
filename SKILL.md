---
name: b3sty-skill
description: "b3sty rules for writing, refactoring, reviewing/auditing, debugging, optimizing, or designing FiveM/RedM Lua resources: fxmanifest, natives/InvokeNative, events/callbacks/exports, NUI (XSS), OneSync (net IDs, ownership, routing buckets, state bags), built-in client events, ESX/QBCore/Qbox/VORP/RSG/ox, oxmysql/SQL injection, ACE, secrets/convars, SetHttpHandler, txAdmin/server.cfg, throttles, dupes/anti-cheat, runtime gotchas (source, threads, game builds), cleanup. Use for any FiveM/RedM task or question, before answering. Do not load it for a plain Lua module that itself calls no native, event or export, even one from a FiveM server (algorithm, data structure, scheduler, parser, code behind injected adapters)."
---

# b3sty Skill

Rules and learned facts for RedM/FiveM Lua. The user just asks in plain words; there are no commands.

- **Plain Lua**: the code calls no native, event or export (a data structure, scheduler, parser, geometry, matching, pricing or rule engine, a module behind injected adapters). Read `skills/common/lua-module.md` and nothing else. Stop here.
- **A resource**: everything else, questions included. Everything below holds; then read the mode and the files whose triggers match. Never preload.

## Workflow

1. Identify the target: RedM/FiveM/shared; client/server/NUI/database/cross-resource; resource name; framework and dependency assumptions.
2. Inspect the local project first; follow its patterns unless they conflict with these rules.
3. Load only the files Routing lists for the task; for a broad review start at the changed surfaces, then open their files.
4. Public server events, callbacks, commands, exports, NUI callbacks, inter-resource calls: untrusted boundaries.
5. Verify uncertain native names, hashes, signatures, game differences against the matching native reference first.
6. Verify concretely: start/load order, event names, server validation, cleanup paths, hot paths, manual repro steps.
7. Note recurring fixes and newly verified engine quirks in the project, never in this skill's folder (Memory, below).

## Core Defaults

They hold unless the task says otherwise.

**Style** - Readable code over heavy abstraction; no frameworks, dispatchers, class systems in small resources. 4-space indent, space after commas in calls, params, tables. Hardcoded inline values (models, positions, event names) are fine when clearer beside the logic; no helper functions or throwaway locals for one-off values. Name a local only when reused, expensive, validated, or clearer than the inline expression. Controller pattern: one local table with `function Controller:Method() ... end`.

**Events** - Name custom events `resource_name:server:action` / `resource_name:client:action`. Server is the source of truth for money, items, jobs, permissions, ownership, rewards, cooldowns, saved state. Public server events, callbacks, commands, exports are untrusted input: validate payloads and permissions server-side. Capture `local source = source` at the top of every server handler before any yield, re-validate after (`skills/common/runtime.md`). Built-in client events (`weaponDamageEvent`, `startProjectileEvent`, `ptFxEvent`, and the rest) are client-callable - validate like any `:server:` event; full list in `skills/common/networking.md`. `RegisterCommand(name, fn, false)` grants `command.<name>` to every player, so an `IsPlayerAceAllowed(source, "command.<name>")` check inside it passes for everyone: register admin commands with `true`. `AddEventHandler` alone is not a server-only guarantee: once the resource calls `RegisterNetEvent` for that name anywhere, clients can trigger it.

**Numbers** - Amounts, counts and IDs from clients must pass `math.type(x) == "integer"` plus a range check; `tonumber` with `% 1` lets `"0x10"`, `" 10 "` and `5.0` through. Keep money in integer cents. `json.decode` returns `nil` on bad input and does not throw, so check the result, not just `pcall`.

**CfxLua** - Supported compound operators (`+=`, `-=`, `*=`, `/=`, `<<=`, `>>=`, `&=`, `|=`, `^=`) are fine when clearer; `^=` is bitwise XOR (`x = x ~ y`), not power. Never `++`/`--`. CfxLua-only: never in standard Lua or standalone Lua tooling.

**Natives** - Docs name `GET_ENTITY_HEALTH` -> Lua global `GetEntityHealth`; leading-underscore names drop the underscore; hash-only natives use `Citizen.InvokeNative(hash, ...)` with a `--[[NAME]]` comment. BOOL from named natives and bare `Citizen.InvokeNative` is `1`/`false` (a real boolean only with `use_experimental_fxv2_oal`) - test with `if`/`not`, never `== true` or `== 1`. Append `Citizen.ResultAsInteger()` to int-returning hash calls so a real `0` is not `false`; under it a BOOL is `1`/`0` and `0` is truthy, so compare `~= 0`. Float params must be float-subtype numbers in named and hash calls alike (`SetEntityHeading(ped, 90)` is broken) - write `1.0`, coerce computed values with `+ 0.0`. Prefer hash constants via backtick literals or `joaat`; compare hashes to hashes, never to hex strings. Out params, marshalling, RDR3 structs, builds, confidence: `skills/common/native-usage.md`.

**Config** - Small/shared config in `config.lua`; large datasets split into `configs/*.lua`, each returning a table. Load a split config only in the script that uses it; no eager aggregators. Stock CfxLua `require` cannot load resource files - use ox_lib's `require` when the resource already loads ox_lib, otherwise the cached loader in `skills/common/style.md` -> Lua Style (client reads need `files`).

**NUI** - Client-local UX, never authority: `RegisterNUICallback` payloads are untrusted, so forward valuable actions through validated `:server:` events. Render any string another player can influence (names, chat, labels) as text, never through `innerHTML`/`{@html}`/`v-html` - XSS in CEF can drive every NUI callback as the victim. Clear NUI focus (`SetNuiFocus(false, false)`) on UI close, player drop, resource stop; call each callback's `cb` exactly once. Bridge mechanics (manifest, fetch helper, contracts): `skills/common/nui.md`.

**Networking** - Validate client-provided entity handles and net IDs (existence, type, model, owner, routing bucket, distance) before trusting them. Avoid `TriggerClientEvent(name, -1)` broadcasts; scope to one player or a small recipient set, and prefer state bags for replicated visible state. Mechanics: `skills/common/networking.md`.

**Performance & cleanup** - Render cosmetic/attached/preview props locally from server-owned state; networked props only for shared gameplay entities. Cache hot lookups in locals; build reverse indexes (`Items["INDEX"][name]`) for repeated searches. No `Wait(0)` unless frame-level work is required (on the server `Wait(0)` resumes on the next 50 ms tick, not the next frame); stage waits by distance/activeness. Avoid load-time caching of export results that go stale when the provider resource restarts (`skills/common/runtime.md`). Clean up entities, blips, zones, timers, callbacks, throttles, caches on player drop / resource stop, guarding entity cleanup with `DoesEntityExist`.

**Review order** - Server authority before style; public input boundaries before internal helpers; cleanup and lifecycle before adding caches, timers, callbacks, entities, zones, state; RedM/FiveM portability before moving code into shared files. Keep fixes local and direct unless repeated use justifies a helper or reference update.

## Modes

| Request | Read |
|---|---|
| review, audit, security check, pen-test, PR review, before release or sale | `modes/review.md` |
| new resource, create/scaffold/bootstrap, "make me a ... script" | `modes/new-resource.md` |
| lag, stutter, hitching, resmon, profiling, network overflow kicks, optimize | `modes/perf.md` |
| ideas, brainstorm, feature design, "how should I build this" | `modes/ideate.md` |

Ordinary coding tasks (write, fix, refactor, explain) need no mode.

## Routing

A bare name is a file in `skills/common/` (`nui` is `skills/common/nui.md`); other paths are written out.

| Open | Triggers |
|---|---|
| security-performance | server events, callbacks, commands, exports, NUI callbacks, state sync, database mutations, rewards, items, money, permissions, cooldowns; payload validation, throttles, callback safety, atomic state changes, identifier trust, SQL injection |
| give-value-hardening | shops, inventory, give-item, rewards, crafting, trades, payouts, dupes, admin/ACE gating, audit trails, abuse response |
| client-input-validation | anti-cheat on client-reported data: state bags, custom sync, client entity handles/net IDs, coords/distance, built-in client events (`weaponDamageEvent`, `startProjectileEvent`, `ptFxEvent`, `explosionEvent`) |
| server-hardening | `server.cfg` convars, secrets, operator/txAdmin/database access, `SetHttpHandler` endpoints, third-party resource vetting, security logging |
| performance | CPU hot paths, what operations cost, caches, indexes, staged waits, pool scans, cleanup on player drop / resource stop |
| review-questions | reviewing or auditing code against these rules |
| fxserver | `fxmanifest.lua`, resource layout, load order, dependency list, UI files |
| style | full style, formatting, CfxLua syntax |
| resource-structure | shared client/server/config/event/state structure |
| events | which event to use and when it fires: event order, `CancelEvent`, `playerJoining`, `playerDropped`, scope events, `entityCreating`, `entityRemoved`, `onResourceStart`, `gameEventTriggered`, chat hooks |
| net-events | events that are lost, late or out of order: after a resource restart, while joining, after `playerDropped`, latent events and `bps`, size limits, "not safe for net" |
| networking | OneSync: networked entities, net IDs vs handles, ownership, routing buckets, broadcasts, player scope, entity lifecycle events, built-in client events |
| network-performance | bandwidth, event spam, `-1` broadcasts, payload size, repeated full fetches, snapshot-then-deltas, state bag cost, network overflow kicks |
| server-natives | server-side natives that return 0, do nothing, or are forwarded to a client: `SetEntityCoords`, `SetPedArmour`, `CreateVehicle`, `CreatePed`, `GetEntitySpeed`, `GetGamePool`; `server_only` |
| client-sync | OneSync seen from client scripts: when an entity exists, ownership and migration, state bag handlers and replicated writes |
| client-runtime | client script start on join, `onClientResourceStart`, client KVP and saved settings, resmon numbers, missing `os` functions, script crashes |
| nui | in-game browser UI (HTML/CSS/JS, React/Svelte/Vue), `SendNUIMessage`, `RegisterNUICallback`, `SetNuiFocus`, `ui_page`, XSS |
| runtime | threads/waits, the `source` variable, exports and stale references, identifiers, convars, yield hazards, game-build gating |
| database | SQL, OxMySQL/mysql-async, schema, transactions, migrations, dirty saves, persisted state |
| resource-lifecycle | `restart`/`ensure` order, `onServerResourceStart`, dead export after a provider restart, `refresh`, `provide`, manifest globs, script not loading, convar order, `setr`, command name conflicts |
| http-files | `PerformHttpRequest`, webhooks, REST calls, `SetHttpHandler`, `SaveResourceFile`, `LoadResourceFile`, `io`/`os` files, JSON storage, `files {}` leaking server code |
| cross-runtime | Lua with a JavaScript/TypeScript or C# resource: exports, `Promise`, `async`, `undefined`/`null`/`nil`, number and table conversion |
| native-rules | natives, entities, weapons, ammo, vehicles, horses, peds, blips, props (plus the game rules) |
| native-usage | native reference entry -> Lua call: name conversion, `Citizen.InvokeNative` by hash, out-pointer params, RDR3 struct args, build gates |
| debugging | diagnosis, reproduction, traces, NUI errors, database failures, native bugs, load order (plus `memory/`) |
| frameworks | ESX, QBCore, Qbox, VORP, RSG: player lookup, money, items, jobs, lifecycle events, bridge |
| ox-lib | resource already uses ox_lib, or the user explicitly accepts adding it |
| ox-ecosystem | ox_inventory (items, stashes, shops, `registerHook`), ox_target |
| input | rebindable keybinds (`RegisterKeyMapping`), control checks and polling cost, disabling controls, RedM prompts |
| voice | Mumble voice, radio, phone calls, proximity, mute, channels and targets, submix, `voice_*` convars, external voice server |
| colshape | `CreateColshape*`, `onColshapeEnter`/`onColshapeExit`, server-side zones, safe zones, trigger areas |
| runtime-assets | client objects that leak or collide: runtime textures, `AddReplaceTexture`, minimap overlays, audio submixes, timecycle, water, text entries, raw keys |
| streaming | `stream/` assets, `data_file` metas, runtime model/dict requests with a timeout |
| locale | translatable text, placeholders, missing keys |
| operations | live server: saving before a txAdmin scheduled restart, admin-action events, performance budgets |
| multi-resource | cross-resource exports, events, callbacks, dependencies, shared scripts, framework integration |
| asset-protection | selling or distributing a resource: CFX Asset Escrow, `escrow_ignore`, server-side value |
| fxserver-components | C++ server components added to an official artifact via `components.json`, hooks, build pins, the txAdmin host process |
| `skills/fivem/rules.md`, `skills/redm/rules.md` | game-specific resource, or shared behavior might differ |
| `skills/fivem/vehicles-peds.md` | FiveM vehicles, handling fields, fuel, dashboard, ped health configs, clothing collections, weapon recoil and damage modifiers |
| `skills/redm/vorp.md` | VORP server (`vorp_core`, `vorp_inventory`): users, currency, `Core.Callback`, inventory exports, usable items, context menus |
| `references/server.cfg.example` | setting up or reviewing `server.cfg` |
| `references/audit-findings-schema.md` | writing or validating `findings.json` for a review-mode full audit |

## Looking Up Natives

Natives: `references/natives/fivem-gta5-natives.md` (FiveM/GTA V) and `references/natives/redm-rdr3-natives.md` (RedM/RDR3) are multi-megabyte dumps: never read one whole, never page through it. Search the name or hash (`rg -n "GET_ENTITY_HEALTH" references/natives/fivem-gta5-natives.md`), then read only that entry plus ~40 lines. Search only to verify a specific native name, hash, namespace, signature, parameter behavior, or game difference.

## Memory

`memory/` holds learned facts that ship with this skill. Read it when debugging or reusing a learned pattern; never write to it: an update replaces the folder and the note is gone.

What you learn yourself (a recurring fix, a newly verified quirk) goes into the project, with date and game build: the notes its agents read (`AGENTS.md`, `CLAUDE.md`) or its docs. If it has none, put the note in your reply; create the file (`CLAUDE.md` for Claude Code, else `AGENTS.md`) when the user asked to keep it.

- `memory/common/` - `native-bugs.md` (native issues and workarounds), `common-errors.md` (recurring Lua/resource errors and fixes), `cfx-patterns.md` (reusable FXServer/CfxLua patterns: controller, index map, cleanup, config split, persistence), `security-performance.md` (learned patterns, quick-reference checklists).
- `memory/fivem/`, `memory/redm/` - game-specific namespaces: `README.md` plus `native-bugs.md` for game-only native issues (e.g. `SetPedAmmoByType` reserve ammo).
