# Net Event Delivery

Use for events that arrive late, stale, out of order or not at all: client state after a resource restart or while joining, late events after a drop, latent event problems, size limits and silent drops. Rate limit table and choosing a channel: `skills/common/network-performance.md`. Validating what a client sends: `skills/common/security-performance.md`. Everything here is read from the open-source (Legacy) server and client, for FiveM and RedM.

## Contents

After A Drop - Joining And Restarting - Order - Size Limits - Latent Events - Finding A Lost Event

## After A Drop

- A net event handler can run after `playerDropped` for the same player. Events wait for the next 50 ms server tick, a quit is handled as soon as it arrives. State the handler creates then is never cleaned up, so check your own roster before creating per-player state:
  ```lua
  local online, sessions = {}, {}

  for _, id in ipairs(GetPlayers()) do online[tonumber(id)] = true end
  AddEventHandler("playerJoining", function() online[source] = true end)
  AddEventHandler("playerDropped", function()
      online[source] = nil
      sessions[source] = nil
  end)

  RegisterNetEvent("myres:server:open", function()
      local source = source
      if not online[source] then return end  -- queued before the drop, runs after it
      sessions[source] = sessions[source] or { opened = os.time() }
  end)
  ```
- Never rely on an event sent right before `DropPlayer`: the disconnect can overtake it (inferred from the network thread's order, not measured). Put the text in the `DropPlayer` reason. If the client must act first, wait for its reply with a timeout.

(verified: `ServerEventPacketHandler.cpp`, `ResourceEventComponent.cpp`, `GameServer.cpp`, citizenfx/fivem 7ed0acb0)

## Joining And Restarting

- When a resource starts with players online, everything the server sends from its start code or `onResourceStart` is lost on those clients, with no message: it leaves before the clients are told to start the resource. Let the client script ask when it loads (`TriggerServerEvent("myres:server:ready")` at the end of the file), and throttle that request on the server.
- An event to a player still in `playerConnecting` is lost, not queued, and `-1` skips them too. Use `deferrals.update` or `deferrals.presentCard` there. Events work from `playerJoining` on.
- From `playerJoining` on nothing needs a `Wait` for the client to be ready: the client queues events while it loads and runs them all in one burst after every client script has loaded. Put a server time in payloads that go stale (notifications, countdowns) and skip old ones.

(verified: `ServerResources.cpp`, `Client.cpp`, `ResourceScriptingComponent.cpp`, `ScriptHandler.cpp`, citizenfx/fivem 7ed0acb0)

## Order

- Two normal events from one client run in the order they were sent. Nothing else is ordered:
  - A client's later command or state bag write can run before its earlier event, because only events wait for the tick.
  - A server state bag write and a `TriggerClientEvent` from the same tick can reach the client in either order (they use different network channels). Send the value in the event, or react with `AddStateBagChangeHandler`; never read the bag in the event handler and expect the new value.
  - Latent events are paced one by one: a small new one overtakes a large old one, and normal events overtake both.
- Put steps that depend on each other into one event.
- A client that sets state bag keys on an entity it just created sends only the first value per key until the server confirms the entity: `set("fuel", 0, true)` then `set("fuel", 80, true)` leaves the server at 0 while the client reads 80. Write each key once, or let the server write it.

(verified: `ServerCommandPacketHandler.cpp`, `StateBagPacketHandler.cpp`, `StateBagComponent.cpp`, `CloneManager.cpp`, `ServerGameState.cpp`, citizenfx/fivem 7ed0acb0)

## Size Limits

| Path | Limit | Past it |
|---|---|---|
| `TriggerServerEvent` | 384 KiB payload | Not sent. Client F8 prints "Serialization of the ... packet failed", Lua gets no error |
| `TriggerServerEvent`, repeated | 384 KiB of name + payload, refilled at 128 KiB per second | Kick "Reliable network event size overflow: <event>" |
| `TriggerClientEvent` | 32 MiB per packet | Discarded, no script error. The "sending large event" warning (from 1,000,000 bytes) still prints |
| State bag written on the server | 128 KiB of bag name, key and packed value | Stored on the server, never reaches a client, no message |
| Command sent by a client | 4096 bytes | Not sent |

- Commands a client sends to the server, `ExecuteCommand` in client scripts included, have their own limits: `netCommand` 7 per second with a burst of 14 (extra ones silently dropped), then `netCommandFlood` 25 / 45 (kick "Reliable server command overflow."), and `netCommandSize` 1 KiB per second with a burst of 8 KiB (kick). Never drive a server command from a loop or a held key; use an event.

(verified: `NetEvent.h`, `NetLibrary.h`, `StateBagComponent.cpp`, `ServerCommandPacketHandler.cpp`, `citizen_enet/src/peer.cpp`, citizenfx/fivem 7ed0acb0)

## Latent Events

- On the client `source` is `0` for a latent event and `65535` for a normal one. A guard for "sent by the server" must accept both: `if source ~= 65535 and source ~= 0 then return end`.
- Client uploads are limited to 150 fragments of 2047 bytes per second (about 307 KB/s) with a burst of 175, over all running `TriggerLatentServerEvent` calls of that player, resent fragments included. Past it the player is kicked ("latent event packet overflow."), with no softer stage before. Keep the sum of `bps` below 250000 and never start more than a few at once.
- `bps` applies to each event and each recipient. Ten events at 25000 send 250 KB/s to the same player, so queue transfers per player. One event tops out near 2 MB/s whatever `bps` says.
- Finished uploads still pass a `netEvent` limit of their own (50 per second, burst 200). Past it the complete payload is thrown away silently, so latent events are no way around the event limit.
- Nothing reports progress, completion or failure, and a transfer cannot be cancelled. If the player drops, it disappears silently. Always set a timeout. For a progress bar, send numbered chunks as separate events and let the receiver confirm the last one.
- Stopping the resource does not stop its transfers. One started before a restart can still arrive in the new client script.
- Because latent events can be overtaken and can outlive a restart, version every snapshot. The server raises `version` on every change and sends it with each change and snapshot; the client keeps changes newer than the snapshot:
  ```lua
  local version, prices, changes = 0, {}, {}

  RegisterNetEvent("shop:client:price", function(changeVersion, item, price)
      changes[item] = { version = changeVersion, price = price }
      prices[item] = price
  end)

  RegisterNetEvent("shop:client:catalog", function(snapshotVersion, catalog)  -- latent
      if snapshotVersion < version then return end
      version, prices = snapshotVersion, catalog
      for item, change in pairs(changes) do
          if change.version > snapshotVersion then
              prices[item] = change.price
          else
              changes[item] = nil
          end
      end
  end)
  ```
  If the version counter restarts with the server resource, add a session ID (`os.time()` at start) and ignore payloads from another session.

(verified: `EventReassemblyComponent.cpp`, `ReassembledEventPacketHandler.cpp`, `ServerResources.cpp`, citizenfx/fivem 7ed0acb0)

## Finding A Lost Event

- `event X was not safe for net` in the console: a resource has `AddEventHandler` for X but never called `RegisterNetEvent`.
- No line at all: nobody handles that name (typo, stopped resource), or the rate limiter dropped it. There is no "unknown event" message.
- A `C->S` line in `netEventLog` proves only that the script called `TriggerServerEvent`; it is written before the size check and the server's limiter. `TriggerLatentServerEvent` is never listed, and incoming latent events only once complete. Confirm arrival with a print in the server handler.
- Log the whole `playerDropped` reason. With `clientDropReason` 6 it lists up to 7 of the largest unconfirmed packets by event or packet name, size and age; a huge event in that list is the first suspect.

(verified: `scheduler.lua`, `NetEventLog.cpp`, `GameServer.cpp`, `GameServerNet.ENet.cpp`, citizenfx/fivem 7ed0acb0)
