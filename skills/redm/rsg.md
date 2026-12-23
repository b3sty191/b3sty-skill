# RSG Rules

Use when a RedM server runs RSG (`rsg-core`, `rsg-inventory`). VORP depth is in `skills/redm/vorp.md`; shared shapes are in `skills/common/frameworks.md`.

Verified against source: `Rexshack-RedM/rsg-core` v3.8.1 (`4589b1b`, 2026-12-09), `Rexshack-RedM/rsg-inventory` v3.7.0 (`e61a1c4`, 2026-12-09). Record differences in `memory/redm/`.

## Core

- `local RSGCore = exports["rsg-core"]:GetCoreObject()` through a restart-safe provider (`skills/common/multi-resource.md` -> Restart-Safe Integration), never cached once at file top.
- `RSGCore.Functions.GetPlayer(source)` accepts a numeric string; `nil` until the character is loaded. Character ID: `Player.PlayerData.citizenid`.
- `RSGCore.Functions.GetRSGPlayers()`, `RSGCore.Functions.CreateCallback(name, fn)`, `RSGCore.Functions.CreateUseableItem(name, fn)`.
- `RSGCore.Commands.Add(name, help, args, argsRequired, fn, permission)`: a missing `permission` becomes `user`, which registers the command **unrestricted** (everyone may run it). Pass `"admin"` (or another group) for staff commands; the callback gets `source, args, rawCommand`, so validate args like client input.

## Money

Accounts (default config): `cash`, `bank`, `gold`, `bloodmoney`. Money is **decimal dollars** (`0.25` is valid); `gold` must be whole.

- `Player.Functions.AddMoney(type, amount, reason)` / `RemoveMoney(...)` return `false` for a non-number, NaN, negative or infinite amount, an unknown type, or a fractional `gold` amount. Amounts go through `tonumber`, so `"5"` passes.
- `RemoveMoney` refuses to go below zero for every type in `Config.Money.DontAllowMinus` (v3.8.1 default: `cash`, `gold`, `bloodmoney`, **`bank`**), and below `Config.Money.MinusLimit` (`-5000`) for the rest. Older RSG let `bank` go negative.
- Keep prices in integer cents in your catalog and pass `cents / 100` at the call; validate the cents value as a positive integer first.
- Money items can be enabled (`IsMoneyItemEnabled`): cash then lives in the inventory too. Read balances through the core, not by counting items.

## rsg-inventory

`exports["rsg-inventory"]`: `AddItem(source, item, amount, info, slot, reason)`, `RemoveItem(source, item, amount, slot, reason)`, `CanAddItem(source, item, amount)`, `HasItem`, `GetItemCount`.

- Both reject `amount < 1` (unlike qb-inventory, `skills/fivem/qbox.md`).
- **A non-integer amount silently becomes `1`**: `math.tointeger(tonumber(2.5)) or 1`. Validate `math.type(n) == "integer"` before the call, or a request for 2.5 items quietly grants one.
- `AddItem` checks weight and a per-item carry cap and returns `false, reason` (`too_heavy`, `carry_limit`, `invalid_item`).
- The argument order of `info` and `slot` is swapped automatically when they look reversed; pass them in the documented order anyway.

## Events

- Server: `RSGCore:Server:PlayerLoaded` (player), `RSGCore:Server:OnPlayerUnload`; client: `RSGCore:Client:OnPlayerLoaded`, `RSGCore:Client:OnPlayerUnload`. Server ones with `AddEventHandler` only.
- Money changes fire `RSGCore:Server:OnMoneyChange` (`source, type, amount, operation, reason`) - server-local, useful for audit logs.

## Review Questions

- Money amounts validated (positive integer cents, converted at the call; whole numbers for `gold`) and the boolean result honored?
- Inventory amounts checked with `math.type(n) == "integer"` so a fractional request is refused instead of rounded to one?
- Staff commands registered with an explicit `"admin"` permission?
