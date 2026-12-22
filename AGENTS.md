# b3sty-skill Agent Guide

Reusable rules and learned facts for b3sty RedM/FiveM Lua development.

`SKILL.md` holds what every resource task needs - trigger scope, workflow, core defaults - and says which file to open for which task. Start there. Keep its text under 5,000 tokens: Claude Code keeps no more of it after compacting a long conversation. There are no slash commands - the user asks in plain words and `SKILL.md` routes the request.

The rest of the repo:

- `modes/` - one file per workflow, loaded when the request matches: review/audit, new resource, performance, ideation.
- `skills/common/` - stable rules shared by RedM and FiveM; `skills/fivem/`, `skills/redm/` - game-only rules.
- `codex/fivem-redm-lua/` - a signpost. Codex (since 0.176) shows its model only the names of skills, and `b3sty-skill` does not say FiveM; this name does. It leads to `SKILL.md`, or turns plain Lua away. claude.ai takes exactly one `SKILL.md`, so `scripts/build_upload_zip.py` leaves it out; CI attaches that zip to the `claude-ai` release on every push to main.
- `memory/common/` - learned facts shared by both games; `memory/fivem/`, `memory/redm/` - game-only learned facts.
- `evals/` - planted-bug resource fixtures and `score.py`, which benchmark review mode's recall and false positives on decoys.
- `trigger-evals/` - `claude plugin eval` cases checking the skill loads for RedM/FiveM work and stays out of everything else.
- `references/natives/` - generated native lookup files for FiveM/GTA V and RedM/RDR3.
- `scripts/` - package validators plus the audit ledger and findings checkers.

## Working Rules

- Prefer existing project patterns before adding new abstractions.
- Keep changes small, direct, and easy to review.
- When working on this repository, record recurring fixes or patterns in the right `memory/` namespace; its README has the template. An agent using an installed copy notes them in the user's project instead (`SKILL.md` -> Memory), because an update replaces the copy.
- Write `skills/` and `memory/` in English.
- Keep `skills/` focused on rules reused across projects; keep `memory/` focused on learned facts, cross-linking to `skills/` instead of duplicating rule text.
- Keep large generated reference files in `references/`; do not duplicate their content into `skills/` or `memory/`.
- Run `scripts/validate_b3sty_skill.py` and the `skill-creator` `quick_validate.py` check before publishing changes.

## Communication

- Be direct and practical.
- Explain tradeoffs only when they affect the implementation.
- Mention verification steps and any remaining risks.

## Agent Configs

- `agents/openai.yaml` - OpenAI Codex skill UI metadata (display name, short description, default prompt); Codex loads the skill itself from `SKILL.md`.
- `.claude-plugin/marketplace.json` - Claude Code plugin manifest; `skills.sh.json` - skills.sh grouping. No `plugin.json`: with one, Codex puts `b3sty-skill:` in front of the skill's names.
