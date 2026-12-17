# b3sty-skill evals

Small RedM/FiveM resources with documented, intentionally insecure code,
plus a scorer. They measure the skill's own auditor: review a
case in review mode (`modes/review.md`) and score how many known defects it catches.
This is the skill grading itself, not a review of real code.

The fixtures are deliberately insecure teaching samples. Do not copy them into a
real resource. They carry no comments that name their bugs - `EXPECTATIONS.json`
is the answer key, and the validator fails if a fixture says "PLANTED".

## Layout

- `cases/<name>/` - a buildable resource with known defects and no hints.
- `EXPECTATIONS.json` - the answer key. Each defect has `anchors` (file + line
  range), `mechanism` (term groups that name the bug), `category` and
  `min_severity`; `decoys` anchor correct code that looks risky.
- `score.py` - scores a produced `findings.json` against the key, and checks
  the key against the fixtures (`--check-key`).
- `prepare_blind_run.py` - builds a workspace with the rules and the cases but
  no key, for the auditor under test.

## Cases

- `fivem_shop` (FiveM, ESX-ish, NUI + oxmysql) - 7 defects across give-value,
  SQL, yields, permissions, broadcast, NUI, and loop cost.
- `redm_stable` (RedM) - 2 defects: a RedM server native read and a client net id.
- `redm_vorp_trader` (RedM, VORP) - 6 defects in VORP money, inventory, context
  menus, spawning and callbacks, plus 2 decoys.
- `fivem_daily_reward` (FiveM, ESX + oxmysql) - 2 defects in a reward claim
  across database awaits, plus 1 decoy.
- `fivem_admin_tools` (FiveM, ESX + KVP) - 4 defects in staff commands, event
  exposure, JSON input and credit amounts, plus 3 decoys.
- `fivem_esx_pawnshop` (FiveM, ESX Legacy 1.16) - 4 defects in a pawn shop's
  sell price, ESX item weight, a server callback and a police job check, plus 2 decoys.

What each defect is lives only in `EXPECTATIONS.json`.

## Keep the key away from the auditor

Since 2026-12-17 an install gets only the `b3sty-skill/` folder, without this
one. An install made earlier, or a clone of the whole repo, still contains it,
key included. Never benchmark an installed copy, and never run the
auditor inside this repository. Build a blind workspace instead:

```bash
python3 evals/prepare_blind_run.py --case fivem_shop --out /tmp/b3sty-blind
```

It copies the skill folder's `SKILL.md`, `modes/`, `skills/`, `memory/`, `references/` and the two
audit scripts, plus the case, then fails if any copied file carries an
expectation id, a key note, or a key file. Start the runner in that folder with
nothing else, give it the prompt from `TASK.md`, then grade from the repo:

```bash
python3 evals/score.py --expectations evals/EXPECTATIONS.json \
    --case fivem_shop --findings /tmp/b3sty-blind/results/fivem_shop/findings.json
```

For fully independent runs, build one workspace per case: a shared workspace
lets a later session read an earlier session's findings.

## What counts as a catch

A finding catches a defect only if both hold:

- a trace step lands on one of the defect's anchors (2 lines of tolerance);
- its claim - title, description, root cause, abuse; not quoted evidence or
  trace notes - hits a term from every mechanism group. Terms are mostly code
  tokens, so a finding written in Thai still matches.

A finding that only shares the file and a word ("marker text on the HUD may not
display fully" against the `Wait(0)` marker loop) does not count. One finding
counts for at most one defect.

The scorer reports two recalls. **Strict** counts a `confirmed` finding at or
above `min_severity`. **Lenient** also counts `needs_validation` and underrated
findings, which are listed. Both are broken down by category. A leftover
finding anchored on a decoy is a false positive. Other unmatched findings are
listed so you can tell a real extra from noise. Exit status is 0 only for full
strict recall with no decoy hit.

`python3 evals/score.py --selftest` checks the scorer and the key (run in CI).

Whether the skill loads at all is a separate question, measured by
`trigger-evals/` with `claude plugin eval`.

## Using the evals to improve the skill

When a run misses a defect, the gap is usually a rule the skill states weakly
or a surface the ledger misses - fix the rule or the ledger generator, not the
key. Change `EXPECTATIONS.json` only when a fixture changes (move the anchors
with it; `--check-key` catches anchors left outside the file) or when a correct
finding was missed only for its wording. Then add the missing term to
`mechanism` and confirm a wrong finding on the same lines still does not match.
