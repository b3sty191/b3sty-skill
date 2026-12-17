# Give-Value And Admin Grant Hardening

Any handler that grants, removes, transfers, prices, or pays something of value, plus the admin path that does the same. Core event-security rules and the index of every section named "above"/"below": `skills/common/security-performance.md` -> Contents.

## Give-Value Event Hardening

The highest-frequency exploit class on CFX servers: shop buys, payouts, crafting, quest rewards, drops, trades, admin grants. A client event may **request** an action; it must never specify the amount, the item, the price, or the recipient of anything of value - the server decides all of those from server-held state. (Principles: [Secure your events](https://docs.fivem.net/docs/developers/server-security/).)

### Vulnerable

```lua
-- BAD: client controls both the item and the price; recipient defaults to source but is never re-checked
RegisterNetEvent("shop:server:buy", function(item, price)
    local player = Framework.GetPlayer(source)
    player.removeMoney(price)     -- client-chosen price can be NEGATIVE -> money goes UP
    player.addItem(item)          -- client-chosen item, no catalog/ownership check, fixed count of 1
end)
```

A mod menu fires `TriggerServerEvent("shop:server:buy", "weapon_rpg", -1000000)` and gains money plus the item. Negative price or quantity is a classic dupe.

### Give-value event checklist

Apply in order to every handler that grants, removes, transfers, prices, or pays anything of value; the code below marks the steps.

1. **Identity = `source`, never the payload.** Reject a non-numeric/empty `source` (server-originated) or `source <= 0`, and any payload field claiming to be the recipient. A normal player must not grant items to an arbitrary ID; only an ACE-gated admin grant may target another player (see ACE Permissions And Admin Authority).
2. **Server-authoritative catalog.** Items, prices, weights, stack limits, and craft recipes live in server config/DB. The client sends at most an item key/id; the server maps it to real data and rejects unknown keys. Never accept `price` from the client.
3. **Validate every field before touching value.** Type, range, and existence checks on the item key and quantity first; reject missing/extra fields as hostile.
4. **Quantity is a positive, bounded integer.** Event arguments keep their msgpack integer/float subtype, so test the raw value: `if math.type(x) ~= "integer" or x <= 0 or x > MAX then return end`, never `tonumber` (`skills/common/security-performance.md` -> Server Event Validation). Command args are strings: require `^%d+$` before converting. A negative amount in a transfer/remove path is a dupe.
5. **Affordability from fresh server state.** Re-read balance/inventory at the moment of the transaction, never a value cached from an earlier request. Reject if `balance < price * amount`. Prices and balances are integers in the framework's unit, never computed floats: whole dollars on ESX/QBCore/Qbox, integer cents converted to decimal dollars only at the VORP/RSG call.
6. **Debit + grant atomically.** Check-then-mutate must not be interruptible by the same player spamming the event: a per-source in-flight lock that is always released (even on error), or a conditional DB debit checked for exactly 1 affected row in the same transaction as the grant (variant (b) below). Never `Wait()` between check and mutation with shared state exposed. One source of truth for money/inventory - the framework's RAM cache or the database, never both. Remove before add, grant only after the debit landed, and compensate (refund/re-add) when the grant fails.
7. **Rate-limit + idempotency.** Throttle per source. For one-shot grants (quest reward, daily claim), record server-side that it was claimed and reject repeats; never rely on the client not re-firing.
8. **Admin grants are ACE-gated and logged.** A restricted command with a prefixed name (`RegisterCommand("myres_give", fn, true)`) and `IsPlayerAceAllowed` on a permission object the command does not create, because `restricted` is ignored when the name is already registered; no client-side "admin" flag, no spoofable identifier (see ACE Permissions And Admin Authority).

```lua
local MAX_PER_PURCHASE = 100

local Controller = {
    ["Catalog"] = Items,            -- server-side: itemName -> { price, stack, purchasable }
    ["Throttle"] = {},
    ["InFlight"] = {},              -- per-source in-flight guard against spam-dupes
}

function Controller:IsThrottled(source, key, limit)
    local now = GetGameTimer()
    local t = self.Throttle[source]
    if not t then t = {}; self.Throttle[source] = t end
    if t[key] and now - t[key] < limit then return true end
    t[key] = now
    return false
end

-- (5)+(6) the locked section. Pick ONE source of truth for money/inventory, never both.

-- (a) Framework/RAM-authoritative (the usual ESX/QBCore/VORP case): mutate through the
-- framework API and let it persist. No SQL, no yield between check and mutation.
function Controller:Purchase(player, entry, itemName, amount)
    local cost = entry.price * amount                             -- integer in the framework's money unit
    local balance = player.getMoney()
    if balance < cost then return end                             -- (5) current server-held balance
    if not player.canCarryItem(itemName, amount) then return end  -- reject before debiting
    player.removeMoney(cost)
    if player.getMoney() ~= balance - cost then return end        -- (6) debit must have landed (ESX < 1.16 and VORP return nothing)
    local had = player.getItemCount(itemName)
    local okAdd, err = pcall(player.addItem, itemName, amount)
    if not okAdd or player.getItemCount(itemName) ~= had + amount then
        local added = player.getItemCount(itemName) - had
        if added > 0 then player.removeItem(itemName, added) end  -- take back a partial grant before refunding
        player.addMoney(cost)                                     -- compensate the debit
        if not okAdd then error(err, 0) end                       -- then re-raise the original error
    end
end

-- (b) DB-authoritative: only when no framework RAM copy of money/inventory is saved back over
-- these columns. The conditional debit IS the affordability check; returning false (0 rows =
-- cannot afford), a throw, or any SQL error rolls back both (oxmysql >= 2.14.2 startTransaction).
function Controller:PurchaseSql(player, entry, itemName, amount)
    local cost = entry.price * amount

    local committed = MySQL.startTransaction(function(query)
        local res = query("UPDATE characters SET money = money - ? WHERE owner = ? AND money >= ?",
            { cost, player.identifier, cost })
        if not res or res.affectedRows ~= 1 then return false end
        query("INSERT INTO inventory (owner, item, count) VALUES (?, ?, ?) ON DUPLICATE KEY UPDATE count = count + ?",
            { player.identifier, itemName, amount, amount })
    end)
    if not committed then return end

    -- the transaction yielded, so the player may have dropped: refresh any framework copy by
    -- identifier (not `source`), never by writing back a RAM snapshot taken before the yield
    Framework.RefreshPlayer(player.identifier)                   -- placeholder: re-read money/inventory from DB
end

RegisterNetEvent("shop:server:buy", function(payload)
    local source = source
    if type(source) ~= "number" or source <= 0 then return end   -- "" = server-side TriggerEvent
    if type(payload) ~= "table" or getmetatable(payload) ~= nil then return end  -- funcref tables throw on index
    if Controller:IsThrottled(source, "buy", 250) then return end  -- (7)

    -- (3) field validation first
    local itemName = payload["Item"]
    local amount = payload["Amount"]
    if type(itemName) ~= "string" or itemName == "" or #itemName > 64 then return end
    if math.type(amount) ~= "integer" then return end            -- (4) no strings, floats, NaN
    if amount <= 0 or amount > MAX_PER_PURCHASE then return end  -- (4) positive, bounded

    local entry = Controller.Catalog[itemName]                   -- (2) server catalog
    if not entry or not entry.purchasable then return end

    local player = Framework.GetPlayer(source)                   -- (1) identity = source
    if not player then return end

    -- (6) in-flight lock so a flood cannot interleave check/mutate. pcall guarantees the release:
    -- one error (nil price, framework throw, rejected .await) would otherwise lock this player
    -- out of buying until reconnect.
    if Controller.InFlight[source] then return end
    local lock = {}
    Controller.InFlight[source] = lock
    local okRun, err = pcall(Controller.Purchase, Controller, player, entry, itemName, amount)  -- or PurchaseSql
    -- release only our own lock: after a yield this ID may already belong to another player (Enhanced)
    if Controller.InFlight[source] == lock then Controller.InFlight[source] = nil end
    if not okRun then print(("shop:server:buy failed for %s: %s"):format(source, err)) end  -- handler = isolation boundary; Purchase itself re-raises
end)

AddEventHandler("playerDropped", function()
    local source = source
    if source then
        Controller.Throttle[source] = nil
        Controller.InFlight[source] = nil
    end
end)
```

- An oxmysql `MySQL.transaction` rolls back only on an SQL error ([oxmysql transaction](https://overextended.dev/docs/oxmysql/Functions/transaction)): a conditional `UPDATE ... AND money >= ?` matching 0 rows still commits the rest and returns `true`. Gate the grant on the debit affecting exactly 1 row inside the same transaction, as variant (b) does (see `skills/common/database.md` -> Query Safety). `?` placeholders are mandatory; see Database And Persistence.
- Never debit in SQL and again in a RAM-cached framework: a drop-time or autosave write of stale RAM overwrites the committed debit (and a framework that saves inventory from RAM can overwrite or double-apply the SQL grant). Use variant (a) whenever the framework caches money/inventory in RAM; see `memory/common/cfx-patterns.md` -> Player Persistence Pattern.
- Every `.await` yields, and the player may drop before it resumes. On FiveM for GTAV Enhanced the next player to connect can get that same ID at once, so `source` after the yield may be a **different player** (on Legacy reuse needs the 16-bit counter to wrap - write for Enhanced everywhere). `DoesPlayerExist(source)` or `GetPlayer(source)` after the yield proves only that someone holds the ID. Capture the identifier or framework character ID before the yield, compare it after, and grant to that captured character (variant (b) writes by `player.identifier`); a daily reward claimed by A who drops mid-query must land on A's character and never on B who inherited the ID. A per-`source` table never cleared on `playerDropped` is the same bug on any platform. See `skills/common/runtime.md` -> The `source` Variable.
- The locked section runs inside `pcall` so the in-flight lock is always released (`pcall` is yield-safe in CFX Lua 5.4, so `.await` inside it works). `Purchase` compensates and re-raises; the net event handler is an isolation boundary, so it logs with `source` (`skills/common/security-performance.md` -> Callback Safety).
- Money is an integer in the framework's own unit: ESX, QBCore and Qbox take whole dollars, so a price of `5` means $5; VORP and RSG accept decimal dollars, so keep integer cents in your catalog and convert once at the framework call (`cents / 100`). Never hand a cents value to a whole-dollar API (a 100x overcharge) or a float to an integer-only check.

Related: Atomic State Changes And Replay Protection below, ACE Permissions And Admin Authority above, and economy-specific dupe notes in `skills/common/networking.md` -> Creating Networked Entities (loot/pickup ownership).

## ACE Permissions And Admin Authority

- Gate admin/sensitive actions behind FiveM's built-in ACL, never client-side flags or spoofable identifiers. `add_ace [principal] [object] [allow|deny]` grants a permission object; `add_principal [child] [parent]` makes an identifier inherit a group (e.g. `add_principal identifier.license:... group.admin`). ([Server Commands](https://docs.fivem.net/docs/server-manual/server-commands/))
- Check access server-side with `IsPlayerAceAllowed(player, object)` (CFX native `0xDEDAE23D`, server API set), which resolves direct and inherited permissions. ([IsPlayerAceAllowed](https://docs.fivem.net/natives/?_0xDEDAE23D))
- Never gate by a client-side "am I admin" check, a client-sent `group`/`rank` field, or a `job` value the client can report freely: display hints, not authority (see Server Authority).
- Any "give money/item/perm to player X" command or export must be ACE-gated on the invoking `source`, resolve the target `source` server-side, and log who granted what to whom.
- Principals include `group.*` (e.g. `group.admin`), `identifier.license:...` / `identifier.steam:...`, `resource.<name>`, and `builtin.everyone`. Prefer grouping under `group.*` and assigning identifiers to groups.
- Test permission grants with `test_ace` (server console) before relying on them in code.

```lua
-- command args are strings: digits only (no sign, spaces, hex, exponent), must fit an integer
local function ParseCount(s)
    return type(s) == "string" and s:match("^%d+$") and math.tointeger(tonumber(s)) or nil
end

-- admin grant: restricted command (ACE-gated by FXServer on the caller), target resolved
-- server-side, logged. Grant it with: add_ace group.admin command.giveitem allow
RegisterCommand("giveitem", function(source, args)
    if source == 0 then return end                       -- block console rcon for this example

    local target = ParseCount(args[1])                    -- server ID, validated below
    local itemName = args[2]
    local amount = ParseCount(args[3])
    if not target or target <= 0 then return end
    if not GetPlayerName(target) then return end          -- target must be a real player
    if type(itemName) ~= "string" or not amount or amount <= 0 or amount > 1000 then return end

    local entry = Controller.Catalog[itemName]
    if not entry then return end

    local targetPlayer = Framework.GetPlayer(target)
    if not targetPlayer then return end                   -- connected, but character not loaded yet

    targetPlayer.addItem(itemName, amount)
    -- audit trail: server IDs are reused, so log identifiers alongside them
    print(("admin %s (%s) gave %sx %s to %s (%s)"):format(
        source, GetPlayerIdentifierByType(source, "license") or "?",
        amount, itemName,
        target, GetPlayerIdentifierByType(target, "license") or "?"))
end, true)                                                -- restricted: only principals allowed command.giveitem
```

- Never pair `RegisterCommand(name, fn, false)` with `IsPlayerAceAllowed(source, "command.<name>")`: an unrestricted command also adds `builtin.everyone command.<name> allow`, every player inherits `builtin.everyone`, so the check passes for everyone. Register admin commands restricted (`true`), or gate an unrestricted one on an object the command does not create (`myres.giveitem`).
- Do not use `GetPlayerIdentifiers(target)` as an existence check: it returns a table (truthy even when empty) for invalid IDs. Use `GetPlayerName(target)` or `DoesPlayerExist(target)` to confirm the target is a real connected player.
- Polling `IsPlayerAceAllowed` for every player on a tight timer has caused crashes (citizenfx/fivem#2547); check it on the action path, not in a per-player loop.
- ACL evaluation: any matching `deny` wins, and every principal inherits `builtin.everyone`, so `add_ace builtin.everyone <object> deny` also denies admins. Never blanket-deny on `builtin.everyone`; grant allows to groups instead. A resource granted the bare `command` object can run every command: grant only the specific objects it needs (`command.add_principal`).
- `ExecuteCommand` runs one console command under `resource.<name>`; the tokenizer splits on whitespace, honours `"` quotes, and an argument starting with `#` or `//` ends the command. An identifier, job or group name formatted into `add_principal`/`add_ace` can inject arguments or truncate the line: match every interpolated field against `^[%w_:%.%-]+$` before formatting; quoting is not enough.

## Abuse Handling

- Reject and log invalid input; usually do not auto-punish for it.
- Log security-sensitive rejections with source, event/interface name, reason, and bounded key fields. Rate-limit or batch abuse logs so logging is not itself a spam path.
- Track repeated invalid calls per player/action when abuse response matters: counters, backoff, temporary ignore windows, or staff-visible alerts before escalating to kicks or bans.
- Keep an append-only audit trail for value mutations: event name, actor `source` + identifier, target, item, amount, and balance after. Dupe response is a reconstruction problem - without a trail you cannot tell who to roll back or by how much.
- Add server-side sanity envelopes for the economy: alert when a player's money/item delta per time window exceeds a plausible ceiling. Envelopes catch the exploit you did not predict; alerts come before punishment.
