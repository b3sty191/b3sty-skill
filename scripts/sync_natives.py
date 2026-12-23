#!/usr/bin/env python3
"""Refresh the FiveM/GTA V native reference into a local cache.

Fetches the current citizenfx/natives source (shallow git clone, or the GitHub
zip when git is missing),
rebuilds the single-file reference with `references/natives/build_natives_doc.py`
and writes it to the cache folder, where `search_natives.py` finds it. The
bundled copy in `references/natives/` is used until a cache exists; after a
sync the cache wins, so lookups follow upstream without editing the skill.

Cache folder: `$B3STY_CACHE`, else `%LOCALAPPDATA%\\b3sty-skill` on Windows,
else `$XDG_CACHE_HOME/b3sty-skill` or `~/.cache/b3sty-skill`.

RDR3/RedM is not covered: its reference is built from an enriched source with
no public regeneration path (`references/natives/SOURCES.md`), so the bundled
`redm-rdr3-natives.md` stays the only copy.

Usage:
    python sync_natives.py            # download, build, write the cache
    python sync_natives.py --where    # print the cache file path
    python sync_natives.py --source <clone>   # build from a local clone, no download

Pure standard library; honors HTTPS_PROXY through urllib.
"""

from __future__ import annotations

import argparse
import importlib.util
import io
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUILDER = ROOT / "references" / "natives" / "build_natives_doc.py"
SOURCE_GIT = "https://github.com/citizenfx/natives"
SOURCE_ZIP = "https://codeload.github.com/citizenfx/natives/zip/HEAD"
FILE_NAME = "fivem-gta5-natives.md"
MAX_ZIP_BYTES = 200 * 1024 * 1024


def cache_dir() -> Path:
    if os.environ.get("B3STY_CACHE"):
        return Path(os.environ["B3STY_CACHE"])
    if os.name == "nt" and os.environ.get("LOCALAPPDATA"):
        return Path(os.environ["LOCALAPPDATA"]) / "b3sty-skill"
    base = os.environ.get("XDG_CACHE_HOME") or str(Path.home() / ".cache")
    return Path(base) / "b3sty-skill"


def cached_reference() -> Path:
    return cache_dir() / "natives" / FILE_NAME


def load_builder():
    spec = importlib.util.spec_from_file_location("build_natives_doc", BUILDER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def fetch(dest: Path) -> Path:
    """Shallow git clone when git is installed, else the GitHub zip."""
    git = shutil.which("git")
    if git:
        clone = dest / "natives"
        print(f"cloning {SOURCE_GIT} ...")
        result = subprocess.run([git, "clone", "--depth", "1", "--quiet", SOURCE_GIT, str(clone)],
                                capture_output=True, text=True)
        if result.returncode == 0:
            return clone
        print(f"git clone failed ({result.stderr.strip()[:200]}); trying the zip", file=sys.stderr)
    print(f"downloading {SOURCE_ZIP} ...")
    return download(dest / "zip")


def download(dest: Path) -> Path:
    dest.mkdir(parents=True, exist_ok=True)
    request = urllib.request.Request(SOURCE_ZIP, headers={"User-Agent": "b3sty-skill-sync"})
    with urllib.request.urlopen(request, timeout=120) as response:
        data = response.read(MAX_ZIP_BYTES + 1)
    if len(data) > MAX_ZIP_BYTES:
        raise SystemExit("download larger than expected; refusing to unpack")
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        for member in archive.namelist():
            target = (dest / member).resolve()
            if dest.resolve() not in target.parents and target != dest.resolve():
                raise SystemExit(f"unsafe path in archive: {member}")
        archive.extractall(dest)
    roots = [p for p in dest.iterdir() if p.is_dir()]
    if len(roots) != 1:
        raise SystemExit("unexpected archive layout")
    return roots[0]


def write_atomically(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--where", action="store_true", help="print the cache file path and exit")
    parser.add_argument("--source", help="build from this local citizenfx/natives clone instead of downloading")
    args = parser.parse_args()

    target = cached_reference()
    if args.where:
        print(target)
        return 0

    builder = load_builder()
    if args.source:
        doc = builder.build(Path(args.source))
    else:
        with tempfile.TemporaryDirectory() as tmp:
            doc = builder.build(fetch(Path(tmp)))
    natives = doc.count("\n### `")
    if natives < 1000:
        print(f"built only {natives} natives; keeping the existing reference", file=sys.stderr)
        return 1
    write_atomically(target, doc)
    print(f"wrote {target} ({natives} natives)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
