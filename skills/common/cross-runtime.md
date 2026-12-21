# Lua With JavaScript And C# Resources

Use for calls between a Lua resource and a JavaScript/TypeScript or C# resource: exports, events, callbacks, state bags, `Promise` and `Task` results, wrong types after a call. Export basics between Lua resources: `skills/common/runtime.md` -> Exports And Stale References. Payload checks for client data: `skills/common/security-performance.md`.

Everything crosses as msgpack: the other side gets a converted copy. Rules hold for FiveM and RedM unless a line says server or client. C# means the default runtime (`clrcore` v1).

## What A Value Becomes

| Sent | Arrives as |
|---|---|
| Lua `nil` argument | JS `null`, not `undefined`: default parameters do not apply |
| Lua `{}` | JS `[]`, never `{}` |
| Lua sparse, mixed or ID-keyed table | JS object with string keys (`{[5] = "x"}` is `{"5": "x"}`), no `.length` |
| Lua integer above 2^53 | JS number, silently rounded |
| Lua string that is not valid UTF-8 | JS string with changed characters; the bytes are lost |
| Lua `vector3` | JS `{ buffer, type }`, `.x` is `undefined`; C# `Vector3` |
| Lua `return a, b` | JS array `[a, b]`; C# only `a` |
| Lua `return nil, b` | JS object `{"2": b}`; C# `null` |
| JS whole number from -2^31 to 2^31-1 | Lua integer (also when Lua sent `5.0`) |
| JS larger whole number (`Date.now()`, unsigned hash) | Lua float |
| JS object with number keys | Lua table with string keys: `t["5"]`, not `t[5]` |
| JS `undefined`, `null`, symbol | Lua `nil` |
| JS `Date`, `Map`, `Set`, `RegExp`, `Error`, nested `Promise` | Lua empty table, no error |
| JS class instance | Lua table with its own fields only, no methods or getters |
| JS `Buffer`, typed array | Lua table with keys `"0"`, `"1"`, ... |
| JS `ArrayBuffer` | Lua string with the same bytes |
| JS `BigInt` | nothing: packing throws `Unsupported type "bigint"` |
| JS coordinates from a native | Lua list: `t[1], t[2], t[3]`, `.x` is `nil` |

(verified: `msgpack.js`, `main.js`, `scheduler.lua`, `NativeFunctions.h`, `MsgPackDeserializer.cs`, citizenfx/fivem 7ed0acb0; the Lua column by running lua-cmsgpack)

## Data Rules

- Send Steam and Discord IDs and database `BIGINT` keys as strings both ways: `76561198000000001` reaches JS as `76561198000000000`, so two players can end up with one ID.
- Convert whole numbers from JS with `math.tointeger(n)` before you type-check, concatenate or store them: a timestamp fails `math.type(n) == "integer"` and `"k" .. n` gives `k1766361600000.0`.
- Send ID-keyed data as a list of rows, never as a table keyed by ID, and rebuild the index in Lua:
  ```lua
  local byId = {}
  for _, row in ipairs(exports.my_js_resource:getAccounts()) do
      local id = math.tointeger(row.id)
      if id then byId[id] = row end
  end
  ```
- Never pass `{}` for JS to fill in: it is an array there, and named fields set on an array are lost on the way back. Put a named field in it, or let JS return a new object.
- Leave optional trailing arguments out instead of passing `nil`, so the JS default applies.
- Send coordinates as `{ x = v.x, y = v.y, z = v.z }`. JS can pass an untouched vector back and Lua gets the vector again.
- JS providers convert `Date`, `Map`, `Set` and `Buffer` before returning them. Encode binary data as hex or base64 in both directions.
- State bags that JS reads: no vectors and no mix of number and string keys. JS reads bags through JSON, so a vector reads as `null` and a mixed table makes the whole value `null`, without an error. (verified: `NativeFunctions.h`, `MsgpackJson.h`)

## Return Values And Promises

- An export that JS or C# calls returns one table. `return false, reason` is a non-empty array in JS, so `if (await exports.shop.buy(...))` treats the failure as success, and C# never sees the reason.
  ```lua
  exports("buyItem", function(playerId, itemName)
      local ok, reason = Shop.Buy(playerId, itemName)
      return { ok = ok, reason = reason }
  end)
  ```
- JS always uses `await` on a Lua export. It gets a `Promise` only if the Lua function yields (`Wait`, `Citizen.Await`, `MySQL.*.await`), else the plain value, so `.then()` fails on the call that is answered from a cache.
- Calling an `async` JS export from Lua on the server always suspends the caller, even if there is nothing to wait for, for up to one 50 ms tick (inferred from the loop code, not measured). Capture `source` and re-check state as after any yield; batch such calls. (verified: `NodeScriptRuntime.cpp`, `timer.js`)
- An `async` C# export that throws never answers: the Lua thread stays suspended with no error, and `pcall` does not help. Catch inside the C# method and return a result table.
- JS cannot await a C# export that returns a `Task`: the promise always rejects with `false` and the result is lost. Give that export a callback parameter for JS callers. Lua callers get the value. (verified: `FunctionReference.cs`, `main.js`)

## Errors

| Provider fails | Caller sees | Real message |
|---|---|---|
| JS, synchronous `throw` | Lua error without the message | JS resource's console lines |
| JS, `async` or returned `Promise` | Lua error containing `err.message` | only there, JS prints nothing |
| Lua, before the first yield | JS `An error occurred while calling export ...` | Lua resource's console lines |
| Lua, after a yield | JS rejection with a string, so `e.message` is `undefined` | in that string |

- Error class, `code` and stack never cross. Return expected failures as data (`{ ok = false, reason = "no_money" }`); errors are for bugs.
- `throw` only `Error` objects in JS. `throw "text"` breaks the error printer: in a timer it ends the whole tick, so later timers and every `setTick` of that resource are skipped; in an event it skips the remaining handlers. (verified: `main.js`, `timer.js`)

## Functions Across Resources

- A function you send stays in memory until every receiver that unpacked it has dropped it. If nobody unpacks it (no handler, or `TriggerClientEvent`), it stays until your resource stops: send plain data, not objects full of functions, and never to clients.
- Never keep a function in a state bag. Once the first readers' copies are garbage collected the function is deleted, and the next call prints `Invalid ref call attempt`. Register callbacks through an export and hold the received function in a Lua table. (verified: `scheduler.lua`)
- `GetInvokingResource()` in a Lua export or local event names the calling JS resource too; read it before the first yield.

## JavaScript Habits That Differ From Lua

- `RegisterNetEvent(name, handler)` in JS ignores the handler without a warning. Use `onNet(name, handler)`.
- First line of a JS net handler: `const src = source;`. `source` is `null` after `await`, and also after an `emit` that the same resource handles; Lua restores it there.
- Wrap the body of `setTick(async () => ...)` in `try/catch`: after one rejection that tick never runs again. A synchronous throw only prints.
- A JS timeout is not a minimum wait: timers count from the resource's previous tick, so on the server `setTimeout(fn, 50)` can fire after a few milliseconds. Compare timestamps for cooldowns.
- Register exports with `exports("name", fn)`. In JS, manifest `server_export`/`export` entries work only after the queued resource start event, so a caller at file load can get `No such export`, and `dependency` does not wait for it.
- A C# resource with `mono_rt2` in its manifest runs no code since 30 June 2026: the server prints `mono_rt2 is no longer supported since ...` and its exports do not exist. Move it to the default runtime. (verified: `mono-v2/src/MonoScriptRuntime.cpp`)
