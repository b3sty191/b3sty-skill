#!/usr/bin/env python3
"""Build a blind benchmark workspace: the skill's rules and the case, no answer key.

An installed copy of this skill ships `evals/` - the answer key
(`EXPECTATIONS.json`), its README and this scorer - next to the rules. An
auditor that can read them is not being measured. So the runner gets a
workspace built here, and the grader scores its output afterwards from the
repo, where the key stays:

    python3 evals/prepare_blind_run.py --case fivem_shop --case redm_vorp_trader \\
        --out /tmp/b3sty-blind

    <out>/b3sty-skill/   SKILL.md, modes/, skills/, memory/, references/ and the
                         two audit scripts (ledger, findings validator)
    <out>/workspace/<case>/   the fixture, as shipped
    <out>/results/<case>/     where the runner writes findings.json
    <out>/TASK.md             what to give the runner, one prompt per case

Then, with the runner done, grade from the repo:

    python3 evals/score.py --expectations evals/EXPECTATIONS.json \\
        --case fivem_shop --findings <out>/results/fivem_shop/findings.json

`--out` must be outside this repository (a runner could walk up into it) and
empty. After copying, every file in it is scanned for answer-key material:
expectation and decoy ids, their notes, and the key's file names. Any hit
deletes nothing but fails the build - fix the leak, do not run.

Start the runner in `<out>` only, with no access to this repository or to an
installed copy of the skill. Pure standard library.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
KEY = REPO / "evals" / "EXPECTATIONS.json"
SKILL_ITEMS = ["SKILL.md", "modes", "skills", "memory", "references"]
SKILL_SCRIPTS = ["scripts/b3sty_audit_ledger.py", "scripts/validate_audit_findings.py", "scripts/search_natives.py", "scripts/sync_natives.py"]
KEY_FILE_NAMES = {"EXPECTATIONS.json", "score.py", "prepare_blind_run.py"}

PROMPT = """Use the skill in {skill} (start with its SKILL.md). Review {target} in full-audit mode.
Write ledger.json and findings.json to {results}, and run the findings validator on findings.json."""


def key_markers(key: dict) -> list[str]:
    """Strings whose presence in the runner's workspace means the key leaked."""
    markers = set(KEY_FILE_NAMES)
    for group in ("cases", "decoys"):
        for specs in key.get(group, {}).values():
            for spec in specs:
                markers.add(spec["id"])
                if spec.get("note"):
                    markers.add(spec["note"])
    return sorted(markers)


def leaks(out: Path, markers: list[str]) -> list[str]:
    found = []
    for path in sorted(out.rglob("*")):
        rel = path.relative_to(out)
        if path.is_dir():
            if path.name == "evals":
                found.append(f"{rel}/: an evals directory")
            continue
        if path.name in KEY_FILE_NAMES:
            found.append(f"{rel}: answer-key file")
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for m in markers:
            if m in text:
                found.append(f"{rel}: contains {m[:60]!r}")
    return found


def build(cases: list[str], out: Path) -> int:
    key = json.loads(KEY.read_text(encoding="utf-8"))
    known = set(key.get("cases", {}))
    unknown = [c for c in cases if c not in known]
    if unknown:
        print(f"unknown case(s) {', '.join(unknown)}; known: {', '.join(sorted(known))}", file=sys.stderr)
        return 2
    out = out.resolve()
    if out == REPO or REPO in out.parents:
        print(f"--out {out} is inside the repository; the runner could read the key from there", file=sys.stderr)
        return 2
    if out.exists() and any(out.iterdir()):
        print(f"--out {out} is not empty", file=sys.stderr)
        return 2

    skill = out / "b3sty-skill"
    for item in SKILL_ITEMS:
        src = REPO / item
        if src.is_dir():
            shutil.copytree(src, skill / item)
        else:
            skill.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, skill / item)
    for item in SKILL_SCRIPTS:
        (skill / item).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(REPO / item, skill / item)

    prompts = []
    for case in cases:
        shutil.copytree(REPO / "evals" / "cases" / case, out / "workspace" / case)
        (out / "results" / case).mkdir(parents=True)
        prompts.append(f"## {case}\n\n```text\n" + PROMPT.format(
            skill=skill, target=out / "workspace" / case, results=out / "results" / case) + "\n```\n")
    (out / "TASK.md").write_text(
        "# Blind audit run\n\nRun each prompt in a fresh session started in this folder.\n\n" + "\n".join(prompts),
        encoding="utf-8")

    found = leaks(out, key_markers(key))
    if found:
        print("ANSWER KEY LEAKED into the blind workspace - do not run it:", file=sys.stderr)
        for f in found:
            print("  - " + f, file=sys.stderr)
        return 1
    print(f"blind workspace ready: {out}")
    print(f"  give the runner {out / 'TASK.md'}; start it in {out}, without this repo or an installed skill")
    print("  grade afterwards from this repo:")
    for case in cases:
        print(f"    python3 evals/score.py --expectations evals/EXPECTATIONS.json --case {case} "
              f"--findings {out / 'results' / case / 'findings.json'}")
    return 0


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--case", action="append", help="case to include (repeat); default: every case")
    parser.add_argument("--out", required=True, help="empty directory outside this repository")
    args = parser.parse_args()
    cases = args.case or sorted(json.loads(KEY.read_text(encoding="utf-8")).get("cases", {}))
    return build(cases, Path(args.out))


if __name__ == "__main__":
    sys.exit(main())
