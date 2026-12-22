# Plain Lua Modules

For code that calls no native, event or export. Nothing else in this skill applies to it.

## Before Writing

- List the contract: every function with its arguments and return values in order, every exact string and error, every limit and whether the bound itself is allowed, every order and tie-break. Check the finished code against that list.
- Largest input times number of calls, against the time, instruction or memory limit, decides the data structure. Take one that also covers the awkward requirements: removal from the middle, undo, a query between two updates, a callback that calls back.

## State

- For every cached or derived value, name each operation that changes what it depends on, and update it there.
- An operation that must happen completely or not at all checks everything before it changes anything.
- A callback may raise, or call the module again: finish changing your own state before calling out.
- Copy tables that cross the boundary, unless the contract says they are shared.

## Lua Facts That Are Easy To Miss

- Only about 200 nested calls go through `pcall`, a metamethod, a `table.sort` comparator, a `gsub` callback or a coroutine (`C stack overflow`). Plain recursion goes hundreds of thousands deep.
- `table.sort` is not stable, and can raise when the comparator says `true` for equal items (`<=`).
- Integers wrap at 64 bits without an error, floats are exact up to 2^53, `/` and `^` always give floats, `//` and `%` round toward minus infinity.
- `1` and `1.0` are one key but print differently. NaN as a key raises.
- Adding keys while `pairs` runs is undefined. `#t` needs an array without holes.
- CfxLua: `table.create(narr, nhash)` needs both numbers.
