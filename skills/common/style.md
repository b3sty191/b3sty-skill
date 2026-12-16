# b3sty Style

## Core Principles

- Prefer direct, readable code over heavy abstraction; hardcoded values are preferred when they make the logic easier to read in place.
- Treat performance and optimization as important requirements, not optional cleanup.
- Keep related logic and data close together when jumping between files would make the flow harder to understand.
- Add abstraction only when it removes real duplication or clearly improves maintenance.
- Match the local project style before introducing a new pattern.
- Prefer "easy to read in one place" over clean architecture when the two conflict.

## Code Shape

- Use explicit names and straightforward control flow.
- Keep functions focused, but do not split tiny helpers for the sake of splitting, nor create a helper for one-off code unless the inline version is genuinely hard to read or unsafe.
- Do not create local variables just to avoid hardcoded literals; inline one-off model names, event names, config keys, vector values, and limits when they read clearly beside the logic. Create a local only when the value is reused, expensive to compute, validated before use, mutated, or the inline expression would hide intent.
- Prefer a clear single-file flow for small resources; split files when the data or logic becomes large enough that separation improves scanning.
- Do not create framework-like abstractions, dispatchers, or class systems for small resources, and do not make code generic before there is real repeated use.
- Security and performance matter, but the final code should still be easy to read in b3sty style.

## Formatting

- Use 4 spaces for indentation.
- Add spaces after commas in function parameters, function calls, and table values.
- Prefer readable spacing around operators and comparisons.
- In config/data tables, keep trailing commas when it makes adding new rows easier.
- Follow the existing quote style in a project; do not churn quotes without a reason.
- Keep display/data keys as `["Name"] = value` in editable config/data.

## Lua Style

- Use table modules or local controller objects for resource logic, method syntax for controller behavior:
  ```lua
  local Controller = {}

  function Controller:Initialize()
      -- ...
  end
  ```
- Config and data files usually return a table:
  ```lua
  return {
      ["Category Limit"] = {
          ["Head"] = 10,
      },
  }
  ```
- Plain CfxLua `require` cannot load resource files - it only returns already-loaded or built-in modules. With ox_lib loaded (`'@ox_lib/init.lua'` in the manifest), `require('configs.items')` works through the `require` ox_lib installs (current releases use `cfxlua-require` and keep `lib.require` as an alias); without ox_lib, load split configs through a small cached loader. Either way, a config read on the client must be listed in `files`.
  ```lua
  local loaded = {}

  local function loadConfig(name)
      if loaded[name] then return loaded[name] end
      local res = GetCurrentResourceName()
      local path = ('configs/%s.lua'):format(name)
      local src = LoadResourceFile(res, path)
      assert(src, ('missing %s'):format(path))
      loaded[name] = assert(load(src, ('@@%s/%s'):format(res, path)))()
      return loaded[name]
  end
  ```
- Prefer bracket key declarations like `["Name"] = value` for config/data tables, especially data edited by humans or containing spaces.
- Runtime access may use bracket or dot style based on existing code and hot-path readability: bracket for keys with spaces or dynamic names, dot for static runtime fields when it is already the project style and reads clearly.
- In hot paths, cache config/data lookup results in locals instead of repeating deep table access.
- Inline values such as model names, bones, positions, rotations, categories, limits, and event names are fine when they are clearer beside the logic that uses them.
- Add LuaDoc `---@param` annotations for reusable helper functions, exports, callbacks, and native wrappers when parameter meaning is not obvious.
- `table.sort` comparators must be strict: `<`, never `<=` (equal elements make `<=` raise `invalid order function for sorting` or return garbage), and no NaN values. The sort is unstable, so end with a tie-break on a unique field:
  ```lua
  table.sort(rows, function(a, b)
      if a.price ~= b.price then return a.price < b.price end
      return a.id < b.id
  end)
  ```
- Never rely on `pairs` order: string-key order changes from one process to the next. Collect and sort the keys when output, saved data, IDs, or network payloads must be deterministic.

## CfxLua Syntax

- In RedM/FiveM CfxLua code, b3sty uses the supported compound assignment operators when they make code shorter and clearer: `+=`, `-=`, `*=`, `/=`, `<<=`, `>>=`, `&=`, `|=`, `^=`.
- `^=` is bitwise XOR (`x = x ~ y`), NOT exponentiation. Binary `^` is power in Lua, so write `x = x ^ y` for powers; `^=` needs integer-representable operands. (verified: the CfxLua `luaglm-548` lexer and parser compile `^=` as bitwise XOR, 2026-11-24)
- Do not use `++` or `--`; CfxLua does not implement increment/decrement operators.
- Do not assume these operators, or the extensions below, work in standard Lua, standalone Lua tools, or non-Cfx runtimes.
- Prefer compound assignment for simple updates such as counters, bit flags, and accumulated values, unless the expression becomes harder to read than the expanded form:
  ```lua
  count += 1
  flags |= visibleFlag
  mask &= allowedFlag
  ```
- CfxLua extensions and removals (Lua 5.4 runtime, exact behavior):

  | Name | Behavior |
  | --- | --- |
  | `table.create(narr, nhash)` | Pre-sized empty table; alias `table.new`. Both sizes are required integers >= 0: `table.create(n)` errors `bad argument #2`. Write `table.create(n, 0)` for a list, `table.create(0, n)` for a map. |
  | `table.wipe(t)` | Alias `table.clear`. Sets every slot to nil in place, keeps the allocated size, returns `t`. |
  | `table.clone(t, sink)` | Shallow copy: nested tables are shared, the metatable is not copied. Optional `sink` has its contents replaced and is returned. |
  | `table.type(t)` | `"empty"`, `"array"`, `"hash"` or `"mixed"`. |
  | `x?.a` | Guards only a nil `x` and then skips the rest of the chain. `x?.a.b` still errors when `x.a` is nil; `x?.f()` errors when `x` exists without `f`; a number or boolean `x` errors. |
  | `defer(fn)` | A function, not a statement: `local d <close> = defer(function() ... end)` runs `fn` when the scope exits. `defer ... end` is a syntax error. |
  | `math.pow`, `math.log10`, `math.ldexp`, `math.frexp`, `math.cosh` | Present (math compatibility kept). |
  | `unpack`, `loadstring`, `setfenv`, `table.getn`, `bit32` | Absent: use `table.unpack`, `load`, `_ENV`, `#`, the Lua 5.4 bitwise operators. |
  | `debug` | Server: only `getinfo`, `getmetatable`, `setmetatable`, `getupvalue`, `traceback`; no `sethook`. `load` refuses binary chunks. |

## Config Splitting

- Use `config.lua` for small/shared config broadly needed by the resource.
- When config/data grows large or has separate concerns, split it into `configs/*.lua`; each split file returns a table with `return { ... }`.
- Do not turn `config.lua` into an eager aggregator that requires every split config file.
- Load split config files directly in the script that uses them (`require` only when ox_lib is loaded, otherwise the `loadConfig` loader in Lua Style above), stored in locals near the top of the script.
- Split large position lists, object lists, category lists, shop locations, zone data, and similar datasets into separate config files.
- Do not over-split small configs; keep simple values in one readable file.

## Performance

- Prefer RAM/cache/indexes over repeated CPU work only when it keeps hot paths or expensive repeated work cheaper: FXServer single-core CPU time is limited, but bad caches waste memory and increase GC pressure.
- Avoid loading config/data modules the current script does not use.
- Cache repeated lookups in locals when they are used often in a loop.
- Avoid unnecessary loops, repeated native calls, and repeated table scans.
- Prefer simple direct code, but do not trade away performance for convenience.

## Documentation

- Write skill and memory documentation in English.
- Add comments only for non-obvious behavior or temporary workarounds.
