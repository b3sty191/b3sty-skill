# Multi-Resource Rules

Use when a RedM/FiveM feature crosses resource boundaries: exports, events, callbacks, dependencies, shared libraries, state bags, convars, framework integration.

## Defaults

- Explicit integration points, restart-safe (no `dependency` lines by default), narrow interfaces, obvious boundaries; validate at every public/shared boundary, even from a local caller.
- No dispatcher calling arbitrary exports/functions/event names/config keys/methods from a caller-provided string.
- No circular dependencies; a shared resource only for real reuse.

## Choosing The Interface

- Local function: same file/resource. Export: request/response from another resource. Server event: fire-and-forget notification. Callback: caller needs a response and a callback system exists.
- State bags: replicated visible state, never hidden authority or secrets. Convars: operator/server config, not per-player gameplay state. Shared scripts: constants/helpers safe on both sides.

## Exports

- Small specific names; LuaDoc when a parameter's meaning is unclear; return copies or narrow values, never internal tables callers could mutate.
- Validate every argument (`source`, item names, amounts, coords, entity/net IDs, job/group names, permission flags) as strictly as the matching server event/callback; exports mutating player state also check the source is a real player allowed to act.
- Return explicit success/failure, not side effects or thrown errors. Never `return nil, reason`: returns unpack with `table.unpack`, so a `nil` first value drops the rest (`skills/common/runtime.md` -> Exports And Stale References). For JS or C# callers return one table (`skills/common/cross-runtime.md`).

## Events Across Resources

- Resource-prefixed names with side markers: `provider_resource:server:action`, `provider_resource:client:action`; payloads explicit and bounded.
- `RegisterNetEvent` only when the event must cross network context; same-side server-to-server traffic uses non-networked local events or direct exports.
- `GetInvokingResource()` for events meant only for another server resource, rejecting unknown callers where the allowed set is known - not the only control for client-callable net events.

## Dependencies And Load Order

- Default to no `dependency`/`dependencies` lines in `fxmanifest.lua`. A declared dependency ties this resource's life to the provider: stopping or restarting the provider stops this resource too, and starting the provider again does not bring it back (`skills/common/runtime.md` -> Resource Lifecycle). Follow Restart-Safe Integration below instead.
- Startup order comes from `server.cfg`: `ensure` providers (`oxmysql`, `ox_lib`, the framework) before the resources that use them. Never race startup with `Wait(...)`; check `GetResourceState(resourceName) == "started"` before every cross-resource call.
- `@provider/file.lua` imports (`'@ox_lib/init.lua'`, `'@oxmysql/lib/MySQL.lua'`) still need the provider listed earlier in `server.cfg`, since ox_lib's `init.lua` errors at load when ox_lib is not started. They keep working across a provider restart because they call through export proxies.
- Declare a `dependency` only when the resource has no useful behavior without the provider **and** being stopped along with it is acceptable, or when the project asks for it.
- Provider missing or stopped: refuse value actions with a visible message or log, never half-apply them; optional features degrade cleanly.

## Restart-Safe Integration

The default for every cross-resource integration: the resource keeps running while a provider is down and reconnects by itself when it comes back.

```lua
local PROVIDER = "qb-core"

local Provider = {
    ["Core"] = nil,
}

function Provider:Get()
    if GetResourceState(PROVIDER) ~= "started" then
        self.Core = nil
        return nil
    end
    self.Core = self.Core or exports[PROVIDER]:GetCoreObject()
    return self.Core
end

function Provider:Setup()
    if not self:Get() then return end
    -- register everything the provider forgets on restart: hooks, usable items, targets, callbacks
end

AddEventHandler("onResourceStart", function(resourceName)
    if resourceName == GetCurrentResourceName() or resourceName == PROVIDER then
        Provider.Core = nil
        Provider:Setup()
    end
end)

AddEventHandler("onResourceStop", function(resourceName)
    if resourceName ~= PROVIDER then return end
    Provider.Core = nil
    -- fail pending callbacks and release in-flight locks that wait on the provider
end)
```

- Every call site goes through `Provider:Get()` and treats `nil` as "provider down". Caching the proxy (`exports.ox_inventory`) is safe; a cached return value (core object, shared object, player object) is dropped on the provider's stop and fetched again.
- Anything registered *into* the provider lives in the provider's VM and is lost when it restarts: `ox_inventory:registerHook`, `CreateUseableItem`/`RegisterUsableItem`, `ox_target` options, framework callbacks, commands registered through the provider. Register them in `Setup()` so they come back on the provider's `onResourceStart`.
- Client side uses the same shape with `onClientResourceStart`/`onClientResourceStop`; per-player state the provider owns (loaded character, job) arrives again through its own player-loaded event, not through `onResourceStart`.
- A framework restart still wipes the framework's own player state until players reload; this pattern keeps *this* resource alive and reconnected, it cannot restore what the framework dropped.
- Test it: `restart <provider>` on a test server, confirm this resource is still `started`, then repeat the main action once without restarting it.
- Manifest paths and dependency names exact - resource folder names are the runtime names.

## Optional Integrations

- Isolate optional framework/dependency code in one small section or file; check dependency state before registering integration exports, targets, zones or menus.
- The default path stays framework-free unless the project requires a framework; integration never changes the core event contract, and no-ops or errors clearly when its dependency is unavailable.

## Shared Libraries And Config

- Shared scripts: constants/helpers both sides need, client-safe only; server-only prices, rewards, drop rates, permission gates, secrets, SQL details and webhook data stay out.
- Large datasets split into config files, required only where needed; no shared utility becoming a hidden framework for unrelated resources.
- Version shared exports, or ship compatibility shims, when several resources depend on them.

## State Bags

- The server writes important replicated player/entity state; clients read it and render local visuals. Strict state bag mode invalidates client replicated writes - route changes through validated server events/callbacks.
- Payloads small and stable, no secrets or server-only economy rules, keys cleaned when resource-owned state ends.

## Versioning And Compatibility

- A version export or convar only when dependents must check behavior; document required dependency versions when a feature relies on a specific API.
- Keep changes backward-compatible where possible; a breaking export/event contract updates every in-repo caller in the same change, and legacy payload shapes get migrated off, not kept forever.

## Failure Handling

- Handle missing resources, stopped dependencies, nil exports, callback timeouts, malformed responses; never crash a hot gameplay path for an absent optional dependency.
- Log boundary failures with caller, provider, interface name, bounded payload metadata; rate-limit when a missing dependency triggers repeated calls.
- Explicit fallback: reject action, no-op, default data, or queued retry.

## Review Questions

- Is this interface narrow enough for another resource to call safely?
- Does the resource survive `restart <provider>` and reconnect without its own restart (no `dependency` line unless justified, integration re-run on the provider's `onResourceStart`)?
- Is startup order set by `ensure` order in `server.cfg`, not guessed with waits?
- Can a malicious client reach this server event through a shared event name?
- Are exports validating as strictly as server events?
- Does optional integration fail cleanly when the dependency is stopped?
- Are shared configs free of secrets and server-only authority?
