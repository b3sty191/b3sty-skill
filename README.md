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

**OpenAI Codex** - ask Codex: `Use $skill-installer to install from repo b3sty191/b3sty-skill path b3sty-skill with name b3sty-skill`, restart it, then invoke `$b3sty-skill`.

**Git clone** (any agent that reads skill folders) - the skill is the `b3sty-skill/` folder inside the repo (the repo root also holds `evals/`, which must not be installed). Clone the repo anywhere and link that folder into your skills directory:

```bash
git clone https://github.com/b3sty191/b3sty-skill.git ~/src/b3sty-skill
ln -s ~/src/b3sty-skill/b3sty-skill ~/.claude/skills/b3sty-skill
```

On Windows: `mklink /J %USERPROFILE%\.claude\skills\b3sty-skill %USERPROFILE%\src\b3sty-skill\b3sty-skill`. Link rather than copy: a copy goes stale silently and misses security fixes. A clone made before 2026-12-17 directly into `~/.claude/skills/b3sty-skill` stops loading after `git pull`; move it and link as above. If the repo is private, the install needs GitHub credentials or `GITHUB_TOKEN` / `GH_TOKEN`.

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
| `b3sty-skill/` | **the skill** - everything an install gets: |
| `b3sty-skill/SKILL.md` | entry point: triggers, workflow, core defaults, and which file to open per task |
| `b3sty-skill/modes/` | one file per workflow - review/audit, new resource, performance, ideation |
| `b3sty-skill/skills/` | the stable rules: common, plus FiveM-only and RedM-only |
| `b3sty-skill/memory/` | learned facts with date and game build (native bugs, errors, patterns) |
| `b3sty-skill/references/` | generated native dumps, `server.cfg.example`, the audit findings schema |
| `b3sty-skill/scripts/` | package validators and the audit ledger/findings checkers |
| `evals/`, `trigger-evals/` | repo only, never installed: known-bug resources, the answer key, a blind-run builder and a scorer that measure the auditor; trigger cases |

## Updating

```bash
npx skills update                      # skills.sh install
git -C ~/src/b3sty-skill pull           # git clone install
```

Plugin installs update from the `/plugin` menu in Claude Code.

## Maintenance

Before publishing changes:

```bash
python b3sty-skill/scripts/validate_b3sty_skill.py
python b3sty-skill/scripts/check_lua_examples.py
python b3sty-skill/scripts/b3sty_audit_ledger.py --selftest
python b3sty-skill/scripts/validate_audit_findings.py --selftest
python evals/score.py --selftest
python evals/prepare_blind_run.py --out "$(mktemp -d)/blind"
python <skill-creator>/scripts/quick_validate.py b3sty-skill
```

`<skill-creator>` is your local skill-creator install (Codex on Windows: `%USERPROFILE%\.codex\skills\.system\skill-creator`).

To measure review quality, build a blind workspace (`python3 evals/prepare_blind_run.py --case fivem_shop --out /tmp/b3sty-blind`), audit the case there in review mode, then score the findings from the repo: `python3 evals/score.py --expectations evals/EXPECTATIONS.json --case fivem_shop --findings /tmp/b3sty-blind/results/fivem_shop/findings.json`. Never benchmark an installed copy: it ships the answer key. See `evals/README.md`.

## License

Original b3sty skill rules, memory notes, and packaging metadata are MIT licensed. Generated native references keep their upstream terms; see [NOTICE.md](b3sty-skill/NOTICE.md) and `b3sty-skill/references/natives/SOURCES.md`.
