# Security And Performance Memory

What worked in practice on b3sty RedM/FiveM resources - confirmations, not the rule text. Full rules: `skills/common/security-performance.md`.

## Learned Patterns

Proven repeatedly in real b3sty resources:

- Reverse indexes for config lists make runtime lookups O(1).
- Rate-limiting callback requests per player and per callback name stops abuse.
- `pendingByTarget[source][id]` makes callback cleanup O(1) on player drop.
- Verifying that client callback responses come from the originally targeted player prevents spoofed replies.
- Per-key server throttles for state update requests plus action throttles for item use cover the common spam surface.
- Optimistic client state works only when paired with a rejection/rollback path.
- Sequence numbers and signatures help reject old/spoofed client sync packets, but client-held secrets are tamper resistance only - never real security.
- `setr sv_stateBagStrictMode true` keeps replicated player/entity state bag writes server-side and forces clients to request changes through validated server paths; local-only entity state stays local and is not gameplay authority.
- Dirty-tracking player data and debouncing database saves cuts write load; keep raw encoded JSON for unchanged fields to skip re-encoding large data every save.
- Batching/capping logs and redacting secret-looking fields before logging keeps logs safe.

## Keep It Simple

- No framework structure when a smaller direct b3sty-style resource is enough.
- Do not eager-load config modules a runtime does not need.
- Keep the security/performance ideas; keep the code shape simple and readable.

## Checklists

The review checklists live in `skills/common/review-questions.md`; they are not repeated here.
