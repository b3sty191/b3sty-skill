#!/usr/bin/env python3
"""Run trigger-evals/ with `claude plugin eval`; further arguments are passed on, such as --runs 1.

`claude plugin eval` finds the skill only through a plugin.json. This repo has none on purpose: with one, Codex puts
`b3sty-skill:` in front of the names it lists. So the evals run on a temporary copy that has one.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        plugin = Path(tmp) / "b3sty-skill"
        shutil.copytree(ROOT, plugin, ignore=shutil.ignore_patterns(".git", "__pycache__", "results"))
        manifest = {"name": "b3sty-skill", "skills": ["./"]}
        (plugin / ".claude-plugin" / "plugin.json").write_text(json.dumps(manifest), encoding="utf-8")
        results = ROOT / "trigger-evals" / "results"
        command = ["claude", "plugin", "eval", str(plugin), "--eval-dir", "trigger-evals", "--output-dir", str(results)]
        return subprocess.run([*command, *sys.argv[1:]]).returncode


if __name__ == "__main__":
    sys.exit(main())
