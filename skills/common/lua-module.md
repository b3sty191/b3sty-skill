# Plain Lua Modules

For code that calls no native, event or export: data structures, schedulers, parsers, geometry, matching, pricing, rule engines, anything behind injected adapters. This file is all such code needs from this skill. The rules for resources (events, players, NUI, server authority) do not apply to it, and reading them only takes attention from the contract and the algorithm.

## Order Of Work

1. List the contract first: every function with its arguments and its return values in order, every exact string and error, every number with its unit and whether the bound itself is allowed, every ordering and tie-break. Go through the list again at the end. Most wrong answers miss one line of it, not the algorithm.
2. Turn the limits into a budget: largest input times number of calls, against the time, instruction or memory limit. That decides the structure. A table rebuilt per call, scanned per query or copied per change does not fit a limit that comes with a large input.
3. Choose one design that covers every requirement together, the awkward ones included: removal from the middle, undo, a query between two updates, a callback that calls back. Bolting those onto a design chosen without them is where correct code turns wrong.
4. Write each file once, complete. Then trace the given examples through the finished code by hand, and after them the small cases under Before You Answer.

## State That Stays Right

- For every cached or derived value, name each operation that changes what it depends on, and update or invalidate it in all of them.
- An operation that must happen completely or not at all checks everything before it changes anything. If a later step can still fail, put back what was changed before returning.
- A callback may raise, and may call the module again. Finish changing your own state before you call out, and do not remove entries from a list that a loop further up is walking.
- Copy a table that crosses the boundary, unless the contract says it is shared.
- When an ID or a slot is reused, give it a generation number, so that whoever still holds the old one is recognised.

## Lua Facts That Decide Algorithms

- Integers have 64 bits and wrap silently; floats are exact up to 2^53. Work out the largest value of every intermediate result, products first.
- `/` and `^` always give floats. `//` and `%` round toward minus infinity: `-7 // 2` is `-4`, `-7 % 3` is `2`. `1` and `1.0` are the same key and compare equal, but print differently.
- NaN is not equal to itself, and using it as a key raises an error. Reject it where values come in: `x ~= x`.
- `table.sort` is not stable, and needs a strict order: `<=` raises `invalid order function for sorting` on equal items. Break ties by the rule of the contract, or by a stored index. It calls the comparator about ten times per item for a thousand items, so compute sort keys beforehand.
- `pairs` has no order, and adding keys while it runs is undefined. Sort the keys or keep a list when the order shows.
- `#t` and `ipairs` need an array without holes. Remove by moving the last item into the gap when order does not matter: `table.remove(t, 1)` shifts everything.
- Plain recursion goes hundreds of thousands of calls deep, but only about 200 through `pcall`, a metamethod, a `table.sort` comparator, a `gsub` callback or a coroutine (`C stack overflow`). Depth that grows with the input needs its own stack.
- `s = s .. x` in a loop is quadratic. Collect the pieces and `table.concat` them once.
- `f(...)` with trailing `nil`s: use `select("#", ...)` or `table.pack(...).n`, never `#{...}`.
- CfxLua only: `table.create(narr, nhash)` needs both numbers. A table doubles and rehashes as it grows, so give it the size you know.

## Under A Budget

- Do less before doing it faster: an index instead of a scan, an update instead of a recomputation, a heap or buckets instead of sorting again.
- In the inner loop: numeric `for` over arrays, locals instead of globals and repeated field lookups, no new table, closure or string per item.
- One integer key (`a << 20 | b`, when both fit) is cheaper than a string key or a table inside a table.
- Entries deleted lazily from a heap or queue need a rebuild once dead ones outnumber live ones, or memory grows without end.
- For memory limits, clear every reference to a removed item: the slot, the index, the free list, the closure.

## Before You Answer

- Empty input, one item, all equal, duplicates, exactly the limit and one past it, removing the first and the last, the same call twice, a call after an error.
- Work a case of three or four items the obvious slow way and compare, with a tie in it.
- Every name a caller uses exists with that spelling. Every local function stands above its first use; two that call each other need `local a, b` first.
