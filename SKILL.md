---
name: b3sty-skill
description: "b3sty rules for writing, refactoring, reviewing/auditing, debugging, optimizing, or designing FiveM/RedM Lua resources: fxmanifest, natives/InvokeNative, events/callbacks/exports, NUI (XSS), OneSync (net IDs, ownership, routing buckets, state bags), built-in client events, ESX/QBCore/Qbox/VORP/RSG/ox, oxmysql/SQL injection, ACE, secrets/convars, SetHttpHandler, txAdmin/server.cfg, throttles, dupes/anti-cheat, runtime gotchas (source, threads, game builds), cleanup. Use for any FXServer resource task. Do not load it for a plain Lua module that itself calls no native, event or export, even one from a FiveM server (algorithm, data structure, scheduler, parser, code behind injected adapters)."
---

# b3sty Skill

Rules and working memory for RedM/FiveM Lua. The user just asks in plain words; there are no commands. This file only says what to read.

- **Plain Lua**: the code calls no native, event or export (a data structure, scheduler, parser, geometry, matching, pricing or rule engine, a module behind injected adapters). Read `skills/common/lua-module.md` and nothing else. Stop here.
- **A resource**: everything else. Read `skills/common/core.md` first, then the mode and the files below whose triggers match. Never preload.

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
| core | **first for every resource task**: style, events, numbers, CfxLua, natives, config, NUI, networking and cleanup defaults, workflow, native lookup, memory |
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
