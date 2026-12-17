# Qbox And qb-inventory Rules

Use when a FiveM server runs Qbox (`qbx_core`) or QBCore with `qb-inventory` v2. ESX stays the b3sty default (`skills/fivem/esx.md`); shared shapes are in `skills/common/frameworks.md`.

Verified against source: `Qbox-project/qbx_core` v1.24.1 (`5e43f63`, 2026-10-30), `qbcore-framework/qb-inventory` v2.2.3 (`dc3d07f`, 2026-09-11). Record differences in `memory/fivem/`.

## Qbox Exports

Qbox is used through `exports.qbx_core`, not a core object. Detect `qbx_core` before `qb-core`: Qbox ships a `qb-core` compatibility layer.

| Export | Notes |
|---|---|
| `GetPlayer(source)` | `nil` until the character is loaded; a numeric string is accepted |
| `GetPlayerByCitizenId(citizenid)`, `GetOfflinePlayer(citizenid)` | online / offline lookup by character ID |
| `AddMoney(identifier, type, amount, reason)` / `RemoveMoney(...)` / `GetMoney(...)` | `identifier` is a source **or a citizenid**; a citizenid also reaches an **offline** character and saves it |
| `SetJob`, `SetJobDuty(identifier, onDuty)`, `AddPlayerToJob(citizenid, job, grade)`, `SetPlayerPrimaryJob(citizenid, job)`, `RemovePlayerFromJob` | multi-job; return `success, errorResult` |
| `HasGroup(source, filter)`, `HasPrimaryGroup(source, filter)`, `GetGroups(source)` | see the traps below |
| `CreateUseableItem(name, fn)`, `GetDutyCountJob(job)`, `GetQBPlayers()` | |

### Money traps

- Amounts pass through `tonumber` and are **rounded**: `"5"` and `4.6` both become `5`. `0` is accepted and returns `true` with nothing moved. Validate `math.type(amount) == "integer" and amount > 0` yourself.
- Only `config.money.dontAllowMinus` (default `cash`, `crypto`) refuses overdraft; `bank` goes negative with no limit. Check `GetMoney` first for any account you debit.
- Never let a client choose the `identifier`: a citizenid string moves money on any character, online or not.

### Group and job traps

- `HasGroup(source, "police")` is true for a **secondary** job in the multi-job list and ignores duty. A police-only action needs `player.PlayerData.job.name == "police" and player.PlayerData.job.onduty` (the primary job).
- A string filter also matches the player's **citizenid**, so never pass a client-supplied string as the filter.
- A table filter `{ police = 2 }` compares the minimum grade against the primary job's `grade.level` or the group's grade.
- `HasGroup`/`HasPrimaryGroup`/`GetGroups` index `QBX.Players[source].PlayerData` directly: they **throw** for a source with no loaded character. Call `GetPlayer` first.

### Events

- Server: `QBCore:Server:PlayerLoaded` (player object), `QBCore:Server:OnPlayerUnload` (`source`), `QBCore:Server:OnJobUpdate` (`source, job`). Listen with `AddEventHandler`.
- Your resource restarting does not replay `PlayerLoaded`: initialize from `exports.qbx_core:GetQBPlayers()`.

## qb-inventory v2

| Export | Notes |
|---|---|
| `AddItem(identifier, item, amount, slot, info, reason)` | checks weight; returns `false` on failure |
| `RemoveItem(identifier, item, amount, slot, reason)` | `false` when the player has too few |
| `CanAddItem(identifier, item, amount)`, `HasItem(source, items, amount)`, `GetItemCount(source, items)` | |
| `AddHook(type, fn)` / `RemoveHook(type, id)` | types `ItemMoved`, `ItemDropped`, `ItemUsed`, `ItemBought`, `ItemAdded`, `ItemRemoved`, `InventoryOpened`, `ShopOpened` |

- **Neither `AddItem` nor `RemoveItem` rejects a negative amount** (v2.2.3): `RemoveItem(src, "gold", -5)` passes the "has enough" check and *adds* five. A client-supplied count reaching either call is a dupe. Require `math.type(n) == "integer" and n > 0` before every call.
- `amount` goes through `tonumber`; a missing amount on `AddItem` defaults to `1`.
- Hooks belong to the resource that added them: re-add them in the restart-safe `Setup()` (`skills/common/multi-resource.md` -> Restart-Safe Integration).

## Review Questions

- Every Qbox money call gets a validated positive integer and a server-chosen identifier (never a client citizenid)?
- Police/job-only actions check the primary job and `onduty`, not `HasGroup` alone?
- `HasGroup` calls guarded by `GetPlayer(source)`?
- Every qb-inventory `AddItem`/`RemoveItem` amount checked positive before the call?
