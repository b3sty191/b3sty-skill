# Trigger evals

Checks that the skill loads for RedM/FiveM work and stays out of everything
else - the failure `claude plugin eval` most often finds is a description that
never gets picked. Four `trigger-*` cases must load the skill; four
`no-trigger-*` cases must not (including Roblox Lua, which is Lua but not CFX,
and a plain Lua module of a FiveM server, which the rules do not help).
Each case has one `tool_used: Skill` grader scored in both arms, so the
with/without-plugin delta measures triggering directly.

This directory is separate from `evals/`, the planted-bug review benchmark:

```bash
python scripts/run_trigger_evals.py                               # 8 cases x 3 runs x 2 arms
python scripts/run_trigger_evals.py --case 'trigger-*' --runs 1   # quick check
```

The script runs `claude plugin eval` on a copy of the repo that has a
`plugin.json`. Without one Claude Code runs every case without the skill.

Needs Claude Code 2.1.269 or later and your normal model credentials: every run
is a real model call billed to you, so the full suite is 48 runs. In CI add
`--trust-plugin --no-publish --json results.json --threshold 1.0` and pin
`--model`. Results land in `trigger-evals/results/` (git-ignored).
