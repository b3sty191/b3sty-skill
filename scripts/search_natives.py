#!/usr/bin/env python3
"""Look up one native in the bundled reference dumps without reading them whole.

Accepts the docs name (`GET_ENTITY_HEALTH`), the Lua name (`GetEntityHealth`,
`_SetSomething`), or a hash (`0xEEF059FAD016D209`), and prints only the
matching entries. Works the same on Windows, macOS and Linux: no `rg`, no
shell quoting, UTF-8 output whatever the console locale.

Usage:
    python search_natives.py GetEntityHealth
    python search_natives.py 0x4972A022AE6DAFA1 --game redm
    python search_natives.py ENTITY_HEALTH --partial --limit 5
    python search_natives.py --selftest

Pure standard library.
"""

from __future__ import annotations

import argparse
import importlib.util
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DUMPS = {
    "fivem": ROOT / "references" / "natives" / "fivem-gta5-natives.md",
    "redm": ROOT / "references" / "natives" / "redm-rdr3-natives.md",
}
HEADER_RE = re.compile(r"^### `([^`]+)`")
HASH_RE = re.compile(r"^0x[0-9A-Fa-f]{6,16}$")
MAX_ENTRY_LINES = 80


def to_docs_name(query: str) -> str:
    """`GetEntityHealth` -> `GET_ENTITY_HEALTH`; docs names pass through."""
    query = query.strip().strip("`")
    if query.upper() == query:
        return query
    prefix = "_" if query.startswith("_") else ""
    body = query.lstrip("_")
    snake = re.sub(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", "_", body)
    return prefix + snake.upper()


def entries(path: Path):
    """Yield (name, lines) for every `### `NAME`` entry, streaming the file."""
    name, block = None, []
    with path.open(encoding="utf-8", errors="replace") as handle:
        for raw in handle:
            line = raw.rstrip("\n")
            header = HEADER_RE.match(line)
            if header or line.startswith("## "):
                if name:
                    yield name, block
                name, block = (header.group(1), [line]) if header else (None, [])
                continue
            if name:
                if line == "---":
                    yield name, block
                    name, block = None, []
                else:
                    block.append(line)
    if name:
        yield name, block


def matches(name: str, block: list[str], query: str, partial: bool) -> bool:
    if HASH_RE.match(query):
        wanted = query.lower()
        return any(wanted in line.lower() for line in block[:4])
    docs = to_docs_name(query)
    candidates = {docs, docs.lstrip("_"), "_" + docs.lstrip("_")}
    if partial:
        return any(c in name for c in candidates)
    return name in candidates


def dump_path(game: str) -> Path:
    """A synced cache (`sync_natives.py`) wins over the bundled copy."""
    if game == "fivem":
        spec = importlib.util.spec_from_file_location("sync_natives", Path(__file__).with_name("sync_natives.py"))
        if spec and spec.loader:
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            cached = module.cached_reference()
            if cached.is_file():
                return cached
    return DUMPS[game]


def search(query: str, games: list[str], partial: bool, limit: int) -> list[tuple[str, str, list[str]]]:
    found = []
    for game in games:
        path = dump_path(game)
        if not path.is_file():
            continue
        for name, block in entries(path):
            if matches(name, block, query, partial):
                found.append((game, name, block[:MAX_ENTRY_LINES]))
                if len(found) >= limit:
                    return found
    return found


def selftest() -> int:
    ok = True
    for given, want in [
        ("GetEntityHealth", "GET_ENTITY_HEALTH"),
        ("GET_ENTITY_HEALTH", "GET_ENTITY_HEALTH"),
        ("_SetPedAmmoByType", "_SET_PED_AMMO_BY_TYPE"),
        ("NetworkGetNetworkIdFromEntity", "NETWORK_GET_NETWORK_ID_FROM_ENTITY"),
        ("GetHashKey", "GET_HASH_KEY"),
    ]:
        got = to_docs_name(given)
        if got != want:
            print(f"selftest FAIL: {given} -> {got}, want {want}")
            ok = False
    if DUMPS["fivem"].is_file():
        hit = search("GetEntityHealth", ["fivem"], False, 1)
        if not hit or hit[0][1] != "GET_ENTITY_HEALTH":
            print("selftest FAIL: GetEntityHealth not found in the FiveM dump")
            ok = False
        by_hash = search("0xEEF059FAD016D209", ["fivem"], False, 1)
        if not by_hash or by_hash[0][1] != "GET_ENTITY_HEALTH":
            print("selftest FAIL: hash lookup")
            ok = False
    print("native search selftest passed." if ok else "native search selftest FAILED.")
    return 0 if ok else 1


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("query", nargs="?", help="docs name, Lua name or hash")
    parser.add_argument("--game", choices=["fivem", "redm", "both"], default="both")
    parser.add_argument("--partial", action="store_true", help="substring match on the docs name")
    parser.add_argument("--limit", type=int, default=3)
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args()

    if args.selftest:
        return selftest()
    if not args.query:
        parser.error("query required (or --selftest)")

    games = ["fivem", "redm"] if args.game == "both" else [args.game]
    found = search(args.query, games, args.partial, max(1, args.limit))
    if not found:
        missing = [g for g in games if not dump_path(g).is_file()]
        hint = f"; no reference for {', '.join(missing)} - run sync_natives.py" if missing else ""
        print(f"no native matches {args.query!r} ({', '.join(games)}); try --partial or the hash{hint}")
        return 1
    for game, name, block in found:
        print(f"===== {game}: {name} =====")
        print("\n".join(block).strip())
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
