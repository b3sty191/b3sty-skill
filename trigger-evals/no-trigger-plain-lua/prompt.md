---
name: no-trigger-plain-lua
description: skill must not load
tags: [trigger, negative]
runs: 3
max_turns: 4
allowed_tools: [Read, Glob, Grep, Skill]
---

Our FiveM server has a shared file `lib/heap.lua`. It is plain Lua: it calls no native, event or export. Write it as a binary min-heap that returns a table with `new()`, `push(heap, key, value)`, `pop(heap)` and `decrease(heap, handle, key)`, where `push` returns the handle.
