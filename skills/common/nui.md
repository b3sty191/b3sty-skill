# NUI Rules

For in-game browser UI (NUI): HTML/CSS/JS (React, Svelte, Vue, plain JS), `SendNUIMessage`, `RegisterNUICallback`, `SetNuiFocus`, a `ui_page` or `loadscreen` in the manifest, or a DUI (`CreateDui`).

Engine behavior below (verified: `nui-core`, `nui-resources`, citizenfx/fivem 7ed0acb0, Legacy client).

NUI is client-local and never authoritative. Treat the Lua<->browser bridge as one more untrusted boundary; the server stays the source of truth (`skills/common/security-performance.md`).

## Contents

Bridge Overview, Manifest, Lua To Browser, Browser To Lua, Focus And Input, DUI, Loading Screens, Message Contracts, Validation, Frontend Hygiene, Performance, Security, Lifecycle And Cleanup, Debugging, Review Questions.

## Bridge Overview

- NUI runs in CEF (Chromium Embedded Framework): no Lua globals, no game natives, no server; every value crosses as JSON.
- Message-based, not calls - Lua cannot read a DOM value, the browser cannot call a native; both send messages and react.
- The browser exists only while the resource's `ui_page` is loaded and reachable; messages sent before it is ready are lost unless queued.
- NUI is UX and display, never security: whatever it forwards is re-validated server-side.

## Manifest

- Declare the entry point and every asset the browser loads:
  ```lua
  ui_page 'web/dist/index.html'

  files {
      'web/dist/index.html',
      'web/dist/index.css',
      'web/dist/index.js',
      'web/dist/assets/**/*',
      'web/fonts/*',
  }
  ```
- A file missing from `files` is a silent blank or 404 UI: list HTML, CSS, JS, fonts, images, nested globs explicitly.
- Build framework output to a stable path such as `web/dist/`, shipping no source or build tooling; never load `ui_page` resources on the server.

## Lua To Browser

- `SendNUIMessage(table)` JSON-encodes and posts to the browser `window` `message` event, read with `window.addEventListener("message", e => ...)`:
  ```lua
  SendNUIMessage({ action = "open", items = items, title = "Shop" })
  ```
- Let the page ask for its first state. Messages sent before its listener exists are gone, and `SendNuiMessage` returning `true` only means valid JSON and an existing frame (`SendNUIMessage` returns nothing). Answer every `ready`, not only the first: a renderer crash reloads all pages while your Lua keeps running.
  ```lua
  local isOpen = false

  RegisterNUICallback("ready", function(_, cb)
      cb({ visible = isOpen })
  end)
  ```
- Never call `SetNuiFocus`, `SetNuiZindex` or `SendNUIMessage` while a client file is still loading (top level): the frame is created after all client files have run, so the calls do nothing. `RegisterNUICallback` at top level is fine.
- One stable top-level key names the message (`action`, `type`, `event`), not a payload the UI pattern-matches blindly. Send one open/update message and let the UI hold its own state between updates; never resend full data per frame.
- JSON drops functions, userdata, CfxLua vectors (`vector3` etc.) and cyclic tables: convert vectors to `{ x = v.x, y = v.y, z = v.z }`. Entity handles are client-local integers meaningless in the browser - send display data or a server-issued ID. Plain numbers, strings, booleans, arrays, tables only.

## Browser To Lua

- The browser calls back with `fetch` on the resource URL; `GetParentResourceName()` names the resource inside the browser, keeping it rename-safe:
  ```js
  const res = await fetch(`https://${GetParentResourceName()}/selectItem`, {
      method: "POST",
      headers: { "Content-Type": "application/json; charset=UTF-8" },
      body: JSON.stringify({ item: name }),
  });
  const data = await res.json();
  ```
- Send JSON with `POST`. The body is always parsed as JSON whatever the `Content-Type`; form data (`$.post(url, { id: 1 })`) or plain text never reaches Lua, prints nothing and gets no reply. An empty body or another method gives `data == nil`.
- Lua handles it with `RegisterNUICallback(name, cb)`:
  ```lua
  RegisterNUICallback("selectItem", function(data, cb)
      -- validate data, do client-side UX, then forward to a :server: event
      cb({ ok = true })
  end)
  ```
- Register each name once. `RegisterNuiCallback` is not an alias: with it a second registration of a name is silently ignored, while `RegisterNUICallback` runs every handler registered under that name on each request.
- `RegisterRawNuiCallback(name, function(req, cb) end)` gives `req.method`, `req.path`, `req.headers`, `req.body` (unparsed) and `req.resource`, the calling resource's name or nil for other pages. Reply with one table whose `body` is a string: `cb({ status = 200, headers = { ["content-type"] = "text/plain" }, body = "ok" })`.
- NUI callback strict mode (manifest `nui_callback_strict_mode`) lets only the registering resource's own NUI call its callbacks. It is **on by default on FiveM for GTAV Enhanced** and off on Legacy (`nui_callback_strict_mode 'true'` opts in). A blocked call still resolves the `fetch`, with `response.ok == false` and an empty body so `response.json()` throws: HTTP 403 and nothing in the console on Enhanced (check the Network tab in the NUI dev tools), HTTP 404 plus a console line on Legacy. A UI that calls another resource's callback (an inventory UI calling a shop's) breaks there: move the shared logic into an export of the provider and register a proxy callback in the consumer instead of opting out ([NUI callbacks](https://docs.fivem.net/docs/scripting-manual/nui-development/nui-callbacks/), checked 2026-11-30).
- On Legacy only the exact value `'true'` turns strict mode on, and only in a resource with a `ui_page`. Keep the resource name lower case: names are compared case-sensitively with the page's host, which browsers lower-case (inferred), so `MyShop` blocks its own page.
- `cb` resolves that `fetch`: call it exactly once per request, always with an explicit object (`cb({ ok = true })`) even when there is nothing to return, so the promise resolves cleanly. Pass exactly one argument: `cb()` and `cb(a, b)` send no reply at all. The bridge has no timeout, so a forgotten `cb` can leave the `fetch` pending: use an `AbortController` timeout and try/catch in the bridge helper. Calling it twice is undefined.

## Focus And Input

- `SetNuiFocus(hasFocus, hasCursor)`: `hasFocus = true` gives the page input focus, `hasCursor = true` shows the cursor. Clickable menu: `SetNuiFocus(true, true)`; text prompt: `SetNuiFocus(true, false)` - keyboard focus, no cursor. `SetNuiFocus(false, true)` shows a cursor that cannot click.
- `SetNuiFocusKeepInput(true)` keeps keyboard and mouse controls reaching the game while NUI has focus (HUDs, chat-style overlays); block unwanted ones with `DisableControlAction` each frame. The setting is stored per resource and acts only while that resource holds focus or cursor, but then for every focused UI. Call `SetNuiFocusKeepInput(false)` on close, or your own next focus leaks input to the game.
- Focus is one vote per resource: set on open, clear on close, never every frame. `SetNuiFocus(false, false)` removes only your own vote, and input returns to the game when no resource votes; a stuck cursor means the resource that took focus never released it.
- Track your own open state. `IsNuiFocused()` is true for any resource's focus and while the loading screen is up.
- Do not rely on one `SetNuiZindex` call: every `SetNuiFocus(true, ...)` from any resource renumbers all frames and puts the caller on top at 99999.

## DUI

- Open a full URL: `https://cfx-nui-<resource>/page.html`. `CreateDui` and `SetDuiUrl` put `https://` before anything that is not http, https, nui or about, so relative paths and `data:` URLs break; `file://` ends the client with a fatal error.
- Wait for the page, not the object. Until `IsDuiAvailable(dui)` is true, `SetDuiUrl` and `SendDuiMessage` are dropped silently; after that the page may still be loading, so let it call a `ready` callback.
- `GetParentResourceName()` does not exist in a DUI page or in an iframe inside your page: pass the resource name in the URL.
- Each DUI is a whole browser drawn at the monitor refresh rate even when nobody sees it. Destroy it once when the player leaves: any later use of the object raises `invalid handle`. Stopping the creating resource destroys its DUIs.
- Keep width and height within 1 to 16384. Outside that `CreateDui` still returns an object, but `GetDuiHandle` is `""`; never bind that handle, it is not checked.
- FiveM only: `CreateRuntimeTextureFromDuiHandle` returns 0 when the texture name already exists in that TXD. Change the page with `SetDuiUrl` instead of rebinding. RedM lacks this native.
- Send `SendDuiMouseMove` in DUI pixels before each `SendDuiMouseDown`/`SendDuiMouseUp`: moves outside the size are ignored and the click lands at the old point. `SendDuiMouseWheel` takes deltaY first.

## Loading Screens

- With `loadscreen_manual_shutdown`, call `ShutdownLoadingScreenNui()`; `ShutdownLoadingScreen()` no longer closes the page, which keeps input focus until then. Without it the page is gone once the session has loaded.
- `loadscreen_manual_shutdown` and `loadscreen_cursor` count when present, even as `'no'`: delete the line to turn them off.
- Start only one resource with `loadscreen`: with several, which one shows is not defined.

## Message Contracts

- One source of truth for message names and shapes on the Lua side, mirrored by a small typed module in the browser.
- Version the payload when the shape changes (`{ v = 2, action = "open", ... }`), so an older built UI rejects what it does not understand instead of rendering garbage.
- Send only fields the UI needs - never full player data, full inventory, prices the client should not know, or server-only config (see Security).

## Validation

- Every `RegisterNUICallback` payload is untrusted, as hostile as a client-triggered `:server:` event: the browser can be devtooled or scripted.
- Check `type(...)` and bounds for fields that drive client behavior or get forwarded; forwarded actions get authoritative validation server-side, the NUI path is a UX hint.
- Never grant money, items, permissions, or access from a NUI callback - forward a validated `:server:` event and let the server decide. The recipient is still `source` resolved server-side; a NUI payload never picks a target player.

```lua
-- hardened: validate schema, forward a single server request, cb() is a display signal only
RegisterNUICallback("buyItem", function(data, cb)
    if type(data) ~= "table" then cb({ ok = false }) return end

    local itemName = data.item
    local amount = tonumber(data.amount)
    if type(itemName) ~= "string" or itemName == "" then cb({ ok = false }) return end
    if not amount or amount ~= amount then cb({ ok = false }) return end
    amount = math.floor(amount)
    if amount <= 0 or amount > 100 then cb({ ok = false }) return end

    -- the server re-derives identity, catalog, price, and affordability; cb is NOT the grant
    TriggerServerEvent("shop:server:buy", { Item = itemName, Amount = amount })
    cb({ ok = true })
end)
```

## Frontend Hygiene

- One bridge module owns `window.addEventListener("message")` and the `fetch` helper, keeping message names in one place.
- Add the listener before the framework mounts and queue until mount, so an early message is not lost.
- Build to a static bundle in `web/dist`; no dev server at runtime. Keep it small and framework-light where it fits: b3sty prefers direct, readable UI code over heavy frameworks for small UIs.
- Avoid render loops from handlers that post straight back to Lua.
- Keep slow remote assets out of the initial HTML: the frame stays invisible until its `load` event, while scripts and focus already work.
- Build dialogs in HTML; `window.open` and `target="_blank"` are cancelled. Open links with `window.invokeNative("openUrl", "https://...")`, which asks the player first for most hosts.
- `localStorage` is kept per server and page origin and survives restarts. Renaming the resource or a new server licence key starts it empty.

## Performance

- Send on state change, not every frame or UI tick; debounce rapid client state (a search box) into one update instead of one per keystroke.
- Keep payloads small - deltas for large lists, not the whole dataset.
- No timer polling of Lua from the browser; use Lua-initiated messages or a single request/response.

## Security

- NUI is client-local and client-editable: display and UX, not authority.
- **XSS**: any string another player can influence (player names, chat, notes, item labels, shop names) is an XSS payload on the victim's screen. Framework interpolation (React/Svelte `{value}`, Vue `{{ value }}`) escapes it as text; `innerHTML`, `insertAdjacentHTML`, `document.write`, `{@html}`, `v-html` are the sinks that execute it. Never feed player-controlled data to a raw-HTML sink; if rich text is unavoidable, sanitize with a vetted library and a strict allowlist.
- XSS in CEF is not "just UI": injected script can call every `RegisterNUICallback` as the victim player, the callbacks of every other resource without strict mode, and `window.invokeNative`, which can even close the game, so a rendering sink is full compromise of that player's client-side surface.
- Validate the scheme of dynamic `href`/`src` (`https:`/`nui:` only); a `javascript:` URL executes on click. Build `nui://` asset paths from a restricted character set so a crafted name cannot traverse (`../`) out of the folder.
- Bound player-controlled string length before rendering; one giant value can freeze or break the HUD.
- Ship all JS/CSS in the local bundle, never loading remote scripts at runtime - a compromised CDN becomes code in every player's NUI. Remote image URLs from data are a tracking/bandwidth vector: allowlist hosts or proxy them, with an `onerror` fallback.
- Never round-trip authority through NUI: the UI requests money, items, permissions, access, never decides or grants them - `cb({ ok = true })` is a display signal. A "you are admin" flag in the UI means nothing; permission is checked server-side with ACE, and a callback forwarding a valuable action takes the same server validation as the matching `:server:` event.
- Never send webhook URLs, API tokens, server secrets, admin flags, hidden reward logic, or full economy data to the UI.
- Full hardening and the give-value checklist: `skills/common/client-input-validation.md` -> NUI Callback Hardening and `skills/common/give-value-hardening.md` -> Give-Value Event Hardening.

## Lifecycle And Cleanup

- Clear NUI focus (`SetNuiFocus(false, false)`) on UI close and in `onResourceStop`. The client drops a stopped resource's focus, page and DUIs by itself, but only your call hands the keyboard back to a UI underneath (inferred from the root page's focus stack).
- Send a teardown message (`{ action = "close" }`) so the framework unmounts and stops timers/listeners; on resource stop remove the handlers, threads, and local state that fed the UI.
- A hidden-but-persistent UI prefers hide over destroy for fast re-open, but still stops per-frame work while hidden.

## Debugging

- Open devtools with `nui_devtools` in F8, or `nui_devtools <GetDuiHandle text>` for a DUI; the console and network tab show JS errors and failed `fetch` calls. Page console output with file and line also appears in F8 as `script:<resource>:nui`.
- Blank UI or 404 assets: check `ui_page` and every referenced file in `fxmanifest.lua` `files`.
- `fetch` answers 404 at once: no callback has that name (if `shop/buy` is not registered, `shop` is tried) or strict mode blocked it. It hangs: the body is not JSON, the handler failed before `cb`, or `cb` did not get one argument.
- Full flow: `skills/common/debugging.md` -> NUI Debugging.

## Review Questions

- Server still the source of truth for everything the UI affects, with nothing secret or authoritative in the payload?
- Every `RegisterNUICallback` payload validated before it drives behavior or is forwarded, and `cb` called exactly once with JSON-encodable data?
- Focus cleared on close, drop, and stop?
- All UI files in `files`, `ui_page` correct?
- Messages sent on change, not every frame?
- Player-controlled string reaching a raw-HTML sink (`innerHTML`, `{@html}`, `v-html`) or an unvalidated dynamic `href`/`src`?
- All scripts/styles shipped locally, no runtime remote loads?
