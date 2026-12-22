#!/usr/bin/env python3
"""Build dist/b3sty-skill.zip, the skill the way claude.ai takes an upload.

claude.ai wants one folder that is named like the skill and holds exactly one SKILL.md. A zip of this repo is neither:
codex/ has a second SKILL.md, and GitHub names the folder after the branch.
"""

from __future__ import annotations

import re
import sys
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "evals"))
from prepare_blind_run import SKILL_ITEMS, SKILL_SCRIPTS  # noqa: E402  what an agent reads or runs, and no more

NAME = "b3sty-skill"
# The same content gives the same file, whenever it is built.
STAMP = (2026, 1, 1, 0, 0, 0)


def main() -> int:
    files: dict[str, Path] = {}
    for item in [*SKILL_ITEMS, *SKILL_SCRIPTS, "LICENSE", "NOTICE.md"]:
        path = ROOT / item
        for file in sorted(path.rglob("*")) if path.is_dir() else [path]:
            if file.is_file() and "__pycache__" not in file.parts:
                files[file.relative_to(ROOT).as_posix()] = file

    problems = []
    if [name for name in files if Path(name).name == "SKILL.md"] != ["SKILL.md"]:
        problems.append("the zip needs exactly one SKILL.md, at its top")
    for name, file in files.items():
        if name.endswith(".md") and not name.startswith("references/natives/"):
            for target in re.findall(r"`([\w.-]+/[\w./-]+)`", file.read_text(encoding="utf-8")):
                if (ROOT / target).is_file() and target not in files:
                    problems.append(f"{name} points to {target}, which the zip leaves out")
    if problems:
        print("\n".join(problems), file=sys.stderr)
        return 1

    archive = ROOT / "dist" / f"{NAME}.zip"
    archive.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as out:
        for name, file in files.items():
            entry = zipfile.ZipInfo(f"{NAME}/{name}", STAMP)
            entry.compress_type = zipfile.ZIP_DEFLATED
            entry.external_attr = (0o755 if name.endswith(".py") else 0o644) << 16
            out.writestr(entry, file.read_bytes())
    print(f"{archive.relative_to(ROOT)}: {len(files)} files, {archive.stat().st_size / 1e6:.1f} MB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
