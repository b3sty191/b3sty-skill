# b3sty-skill

[![skills.sh](https://skills.sh/b/b3sty191/b3sty-skill)](https://skills.sh/b3sty191/b3sty-skill)

A skill that makes your AI assistant write, review, debug, and speed up RedM/FiveM Lua resources the way an experienced FXServer developer would.

What each update changes: [CHANGELOG.md](CHANGELOG.md).

## Install

**Claude Code plugin** (easiest) - run these two commands inside Claude Code:

```text
/plugin marketplace add b3sty191/b3sty-skill
/plugin install b3sty-skill@b3sty
```

**skills.sh** - from any terminal:

```bash
npx skills add b3sty191/b3sty-skill --skill b3sty-skill
```

**OpenAI Codex** - from any terminal, then restart Codex:

```bash
npx skills add b3sty191/b3sty-skill --skill b3sty-skill -g -a codex
```

Codex picks the skill up by itself for FiveM and RedM work, under the name `fivem-redm-lua`; `$b3sty-skill` calls it directly.

**claude.ai** (web and desktop app) - download [b3sty-skill.zip](https://github.com/b3sty191/b3sty-skill/releases/download/claude-ai/b3sty-skill.zip) and upload it in Claude under Customize > Skills. The file follows every change here; to update, upload it again. A zip of this repo does not work there.

**Git clone** (any agent that reads skill folders) - clone into your skills directory, e.g. `git clone https://github.com/b3sty191/b3sty-skill.git ~/.claude/skills/b3sty-skill`, then restart the agent. Clone rather than copy: a copy goes stale silently and misses security fixes. If the repo is private, the install needs GitHub credentials or `GITHUB_TOKEN` / `GH_TOKEN`.

## Use

No commands to remember. Ask in plain words and the skill triggers itself, picking the right mode for the request:

```text
Review this resource before I put it on my server
Make me a shop script with a NUI menu and ESX money
Why does my server drop to 20 FPS near the market?
Give me ideas for a bounty-hunter job in RedM
Fix this error: attempt to index a nil value (local 'xPlayer')
```

## What's inside

| Path | What it is |
|---|---|
| `SKILL.md` | entry point: what every resource task needs, and which file to open per task |
| `modes/` | one file per workflow - review/audit, new resource, performance, ideation |
| `skills/` | the stable rules: common, plus FiveM-only and RedM-only |
| `codex/` | the name Codex finds the skill by; Codex shows its model no descriptions |
| `memory/` | learned facts with date and game build (native bugs, errors, patterns); what your agent learns itself goes into your project's notes |
| `references/` | generated native dumps, `server.cfg.example`, the audit findings schema |
| `scripts/` | package validators and the audit ledger/findings checkers |
| `evals/` | known-bug resources, the answer key, a blind-run builder and a scorer that measure the auditor |

## Updating

```bash
npx skills update                      # skills.sh and Codex
git -C ~/.claude/skills/b3sty-skill pull   # git clone install
```

Plugin installs update from the `/plugin` menu in Claude Code. An install made inside Codex with `$skill-installer` cannot update: delete `~/.codex/skills/b3sty-skill`, then install it as above.

**Once, when you update from a version before 23 December 2026:** those let the agent write its own notes into the skill's `memory/` folder, and the update drops them. Save the folder first, then ask your agent to move what was added there into your project's notes:

```bash
cp -r ~/.agents/skills/b3sty-skill/memory ~/b3sty-skill-notes
```

- Installed in one project: the folder is `.agents/skills/b3sty-skill/memory` in that project.
- Installed with `$skill-installer`: the folder is `~/.codex/skills/b3sty-skill/memory`.
- Git clone: `git pull` stops instead of dropping notes. Save the folder, run `git checkout -- memory`, pull again.
- Plugin: nothing to save first. Claude Code keeps the old version under `~/.claude/plugins/cache/b3sty/b3sty-skill/` for 14 days.

## Maintenance

Before publishing changes:

```bash
python scripts/validate_b3sty_skill.py
python scripts/check_lua_examples.py
python scripts/b3sty_audit_ledger.py --selftest
python scripts/validate_audit_findings.py --selftest
python evals/score.py --selftest
python evals/prepare_blind_run.py --out "$(mktemp -d)/blind"
python <skill-creator>/scripts/quick_validate.py .
```

`<skill-creator>` is your local skill-creator install (Codex on Windows: `%USERPROFILE%\.codex\skills\.system\skill-creator`).

To measure review quality, build a blind workspace (`python3 evals/prepare_blind_run.py --case fivem_shop --out /tmp/b3sty-blind`), audit the case there in review mode, then score the findings from the repo: `python3 evals/score.py --expectations evals/EXPECTATIONS.json --case fivem_shop --findings /tmp/b3sty-blind/results/fivem_shop/findings.json`. Never benchmark an installed copy: it ships the answer key. See `evals/README.md`.

## License

Original b3sty skill rules, memory notes, and packaging metadata are MIT licensed. Generated native references keep their upstream terms; see [NOTICE.md](NOTICE.md) and `references/natives/SOURCES.md`.
