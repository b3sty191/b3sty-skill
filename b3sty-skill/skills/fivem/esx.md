# ESX Rules

Use for every FiveM resource unless the project shows another framework: ESX Legacy is the b3sty primary framework. Cross-framework shapes stay in `skills/common/frameworks.md`; this file is the ESX depth.

Verified against `esx-framework/esx_core` `[core]/es_extended` v1.16.3 (`03c3fc7`, 2026-10-18). Older servers differ where noted; check the installed `fxmanifest.lua` `version` and record differences in `memory/fivem/`.

## Start Order And Access

- `server.cfg`: `ensure oxmysql`, `ensure ox_lib` (if used), `ensure es_extended`, then `ox_inventory` (if used), then ESX resources, then yours. No `dependency 'es_extended'` line (`skills/common/multi-resource.md` -> Restart-Safe Integration).
- Get the shared object through the provider below, never cached once at file top. `@es_extended/imports.lua` sets a global `ESX` at load and also keeps `ESX.PlayerData` updated on the client; that object goes stale when `es_extended` restarts, so on the server prefer the provider.
- `ox_inventory` started (not `missing`) switches ESX to `Config.CustomInventory = "ox"`: `xPlayer` inventory functions and the `money`/`black_money` accounts (convar `inventory:accounts`) are routed into ox_inventory items. Same API for your code, but item hooks and stash rules come from ox_inventory (`skills/common/ox-ecosystem.md`).

```lua
local ESXProvider = {
    ["Object"] = nil,
}

function ESXProvider:Get()
    if GetResourceState("es_extended") ~= "started" then
        self.Object = nil
        return nil
    end
    self.Object = self.Object or exports.es_extended:getSharedObject()
    return self.Object
end

function ESXProvider:GetPlayer(source)
    local ESX = self:Get()
    return ESX and ESX.GetPlayerFromId(source) or nil
end

function ESXProvider:Setup()
    local ESX = self:Get()
    if not ESX then return end
    -- ESX.RegisterUsableItem / ESX.RegisterServerCallback / ESX.RegisterCommand go here
end

AddEventHandler("onResourceStart", function(resourceName)
    if resourceName == GetCurrentResourceName() or resourceName == "es_extended" then
        ESXProvider.Object = nil
        ESXProvider:Setup()
    end
end)

AddEventHandler("onResourceStop", function(resourceName)
    if resourceName == "es_extended" then ESXProvider.Object = nil end
end)
```

- Usable items, server callbacks and ESX commands are stored inside `es_extended`; they are lost when it restarts, which is why they live in `Setup()`.

## Players

- `ESX.GetPlayerFromId(source)` returns `nil` until the character is loaded (multicharacter select, spawn): nil-check every call. `ESX.IsPlayerLoaded(source)` is the cheap check.
- Character ID: `xPlayer.identifier` (`char1:...` style with multicharacter). Key saved per-character data by it, never by `license`.
- `ESX.GetPlayerFromIdentifier(identifier)` finds an online character by ID - use it after a yield instead of trusting `source`.
- `ESX.GetExtendedPlayers()` returns every loaded `xPlayer`; `ESX.GetExtendedPlayers("job", "police")` filters by job, `("group", "admin")` by group. Use it for broadcasts to a job instead of `-1`.
- Fetch `xPlayer` inside each handler; never keep it across a yield or after `esx:playerDropped`.

## Money

Accounts: `money` (cash), `bank`, `black_money`. Values are whole dollars; config `round = true` rounds every amount with `ESX.Math.Round`.

| Call | v1.16.3 behavior |
|---|---|
| `xPlayer.getMoney()` / `xPlayer.getAccount("bank").money` | current RAM balance |
| `xPlayer.removeMoney(n, reason)` / `removeAccountMoney(acc, n, reason)` | returns `false` on overdraft or when rounding makes `n` zero; **throws** on `n <= 0`, NaN or a non-number |
| `xPlayer.addMoney(n, reason)` / `addAccountMoney(acc, n, reason)` | returns `false` on overflow; **throws** on `n <= 0` or invalid |
| unknown account name | throws |

- Before 1.16 `removeMoney` returned nothing and allowed overdraft (`skills/common/frameworks.md` -> ESX Legacy Known Pitfalls): check the balance first and honor the return value, which covers both.
- Validate `math.type(n) == "integer" and n > 0` before the call so a bad amount is a clean refusal, not an error inside your handler.
- Always pass a reason: it reaches `esx:removeAccountMoney`/`esx:addAccountMoney` and your logs.

## Items

- `xPlayer.getInventoryItem(name).count` (returns an entry with `count = 0` for a known item the player lacks, `nil` for an unknown item), `xPlayer.hasItem(name)`.
- `xPlayer.canCarryItem(name, count)` checks weight only. `addInventoryItem(name, count)` does **not** check weight itself: always call `canCarryItem` first. It returns `false` for `count <= 0` or an unknown item.
- `removeInventoryItem(name, count)` returns `false` when the player has too few, **throws** on `count <= 0`.
- `ESX.RegisterUsableItem(name, function(source, itemName, ...) end)`: the callback gets `source` and the item name, and runs inside `pcall`; re-check the item count server-side before consuming.
- Items with `canRemove = false` (`can_remove = 0`) are only hidden in the default UI; enforce the flag in your own give/drop paths.

## Purchase Example

```lua
RegisterNetEvent("resource_name:server:buy", function(itemName, amount)
    local source = source
    if type(itemName) ~= "string" or math.type(amount) ~= "integer" then return end
    if amount <= 0 or amount > 50 then return end

    local entry = Config.Shop[itemName]
    if not entry then return end

    local xPlayer = ESXProvider:GetPlayer(source)
    if not xPlayer then return end

    local cost = entry.price * amount
    if xPlayer.getMoney() < cost then return end
    if not xPlayer.canCarryItem(itemName, amount) then return end
    if not xPlayer.removeMoney(cost, ("shop %s x%d"):format(itemName, amount)) then return end

    if not xPlayer.addInventoryItem(itemName, amount) then
        xPlayer.addMoney(cost, "shop refund")
    end
end)
```

- No yield between the balance check and the debit, so no in-flight lock is needed here; add one (`skills/common/give-value-hardening.md`) as soon as anything in the path awaits. Throttle per source.
- On servers older than 1.16, `removeMoney`/`addInventoryItem` may return `nil`: compare `getMoney()` and the item count before and after instead of the return value.

## Jobs

- `xPlayer.job`: `name`, `label`, `grade` (number), `grade_name`, `grade_label`, `grade_salary`, `onDuty` (1.16+; `Config.DefaultJobDuty` on job change, always `false` for `unemployed`).
- Gate job actions with `xPlayer.job.name == "police" and xPlayer.job.onDuty`; on pre-1.16 servers `onDuty` is `nil`, so read duty from the project's own system.
- `xPlayer.setJob(name, grade, onDuty)` ignores an unknown job/grade with a warning instead of failing loudly: check `ESX.DoesJobExist(name, grade)` first.

## Callbacks

- Server: `ESX.RegisterServerCallback("resource_name:server:getData", function(source, cb, ...) end)`; client: `ESX.TriggerServerCallback("resource_name:server:getData", function(result) end, ...)`. Callback arguments are client input: validate like a net event, and call `cb` exactly once on every path.
- Server to client: `ESX.TriggerClientCallback(source, name, cb, ...)` / `ESX.AwaitClientCallback(source, name, ...)`; the answer is client-controlled data.
- In 1.16 these run on ESX's internal `xLib.callback`; with ox_lib also present, prefer one callback system per resource.

## Commands

- `ESX.RegisterCommand(name, group, function(xPlayer, args, showError) end, allowConsole, suggestion)` registers a **restricted** command and grants it with `add_ace group.<group> command.<name> allow`: use `"admin"` for staff commands. `xPlayer` is `false` from the console.
- `suggestion.arguments` types parse and check args: `number` is `tonumber` (accepts `"5.5"` and `"0x10"`, so re-check with `math.tointeger` and a range), `player` resolves an online `xPlayer`, `item`/`weapon` must exist.
- A second `ESX.RegisterCommand` with the same name silently overrides the first and drops its ACE grant.

## Lifecycle Events

| Event | Side | Arguments |
|---|---|---|
| `esx:playerLoaded` | server | `playerId, xPlayer, isNew` |
| `esx:playerLoaded` | client | `playerData, isNew, skin` (plain table) |
| `esx:playerDropped` | server | `playerId, reason` |
| `esx:playerLogout` | server | `playerId, cb` (multicharacter switch) |
| `esx:onPlayerLogout` | client | none |
| `esx:setJob` | server | `playerId, job, lastJob` |
| `esx:setJob` | client | `job, lastJob` |
| `esx:playerSaved` | server | `playerId, xPlayer` |

- Server events: listen with `AddEventHandler`, never `RegisterNetEvent`, or any client can fake them.
- Clear per-character state on `esx:playerLogout` as well as `esx:playerDropped`.
- Your resource restarting does not replay `esx:playerLoaded`: in `Setup()` loop `ESX.GetExtendedPlayers()` to initialize everyone already loaded.
- Client: wait for `ESX.IsPlayerLoaded()` or `esx:playerLoaded` before reading `ESX.PlayerData`; it is display data only.

## Review Questions

- Shared object fetched through a provider that survives an `es_extended` restart, with usable items, callbacks and commands registered in `Setup()`?
- Every `xPlayer` nil-checked and fetched fresh in the handler?
- Amounts validated as positive integers before `removeMoney`/`addInventoryItem`, `canCarryItem` checked, and the return values honored?
- Job checks include `onDuty` where the server has it?
- Staff commands registered through `ESX.RegisterCommand(..., "admin", ...)` or `RegisterCommand(..., true)`, number args re-checked?
