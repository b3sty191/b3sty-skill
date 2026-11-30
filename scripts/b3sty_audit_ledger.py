#!/usr/bin/env python3
"""Generate a deterministic audit coverage ledger for a RedM/FiveM resource.

Scans a resource directory for every place untrusted input crosses into the
resource - net events, built-in client events, NUI callbacks, commands,
exports, framework/ox_lib callbacks, HTTP handlers, SQL calls, replicated
state-bag writes, and browser XSS sinks - and writes one ledger unit per
surface so an audit can tick every boundary off instead of eyeballing a grep.

Each unit's `side` comes from the resource's `fxmanifest.lua` (or
`__resource.lua`): `client`, `server`, or `shared` from the `*_script(s)`
entries and their globs, or `unlisted` for a Lua file the manifest never loads.
`side_from` says whether the manifest or the rule's default decided it.

The ledger is the coverage claim: a reviewer closes a unit only after reading
its handler. This is a lexical pre-pass, not a parser; it over-reports rather
than miss a boundary, and every unit carries file:line so a human confirms it.

Usage:
    python3 b3sty_audit_ledger.py <resource-dir> [-o ledger.json]
    python3 b3sty_audit_ledger.py --selftest

Pure standard library. Run with -I on untrusted trees.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

# Each rule: (surface, side, regex). `side` is where the handler runs, which
# decides how hostile the input is: a client can forge anything a server event
# or NUI callback receives. The regex captures the identifying name in group 1
# where there is one.
LUA_RULES = [
    ("net_event", "server", re.compile(r"""RegisterNetEvent\s*\(\s*["']([^"']+)["']""")),
    ("net_event", "server", re.compile(r"""RegisterServerEvent\s*\(\s*["']([^"']+)["']""")),
    # RegisterNUICallback is the legacy Lua API; current docs use the RegisterNuiCallback /
    # RegisterRawNuiCallback natives; the oldest form is RegisterNuiCallbackType + `__cfx_nui:<name>`.
    ("nui_callback", "client", re.compile(r"""Register(?:NUI|Nui|RawNui)Callback(?:Type)?\s*\(\s*["']([^"']+)["']""")),
    ("nui_callback", "client", re.compile(r"""AddEventHandler\s*\(\s*["']__cfx_nui:([^"']+)["']""")),
    ("command", "server", re.compile(r"""RegisterCommand\s*\(\s*["']([^"']+)["']""")),
    ("callback", "server", re.compile(r"""lib\.callback\.register\s*\(\s*["']([^"']+)["']""")),
    ("callback", "server", re.compile(r"""(?:ESX\.RegisterServerCallback|QBCore\.Functions\.CreateCallback|RSGCore\.Functions\.CreateCallback|\w+\.addRpcCallback)\s*\(\s*["']([^"']+)["']""")),
    # VORP `Core.Callback.Register` under any core variable name: dispatched by name from the
    # client-callable `vorp:TriggerServerCallback` net event.
    ("callback", "server", re.compile(r"""\b\w+\.Callback\.Register\s*\(\s*["']([^"']+)["']""")),
    # vorp_inventory context-menu events: whitelisted by name only, then fired server-locally
    # with the client's arguments and item id - a client-reachable boundary.
    ("net_event", "server", re.compile(r"""addAllowedContextMenuEvent\s*\(\s*["']([^"']+)["']""")),
    ("export", "either", re.compile(r"""exports\s*\(\s*["']([^"']+)["']""")),
    ("http_handler", "server", re.compile(r"""SetHttpHandler\s*\(""")),
    ("sql", "server", re.compile(r"""(?:MySQL\.\w+(?:\.await)?|exports\.oxmysql:\w+|exports\.ghmattimysql:\w+|exports\[['"]mysql-async['"]\])\s*\(""")),
    ("state_bag", "server", re.compile(r"""AddStateBagChangeHandler\s*\(\s*["']([^"']*)["']""")),
]

# Built-in events the client can fire at the server; validate like any
# :server: event. FiveM-only ones are tagged so a RedM review does not chase
# a surface that cannot exist.
BUILTIN_EVENTS = {
    "weaponDamageEvent": "both",
    "explosionEvent": "both",
    "startProjectileEvent": "both",
    "respawnPlayerPedEvent": "both",
    "giveWeaponEvent": "both",
    "removeWeaponEvent": "both",
    "clearPedTasksEvent": "both",
    "ptFxEvent": "fivem",
    "removeAllWeaponsEvent": "fivem",
    "fireEvent": "fivem",
}
BUILTIN_RE = re.compile(
    r"""AddEventHandler\s*\(\s*["'](""" + "|".join(map(re.escape, BUILTIN_EVENTS)) + r""")["']"""
)

# Browser XSS sinks in NUI frontend files: a player-controlled string reaching
# one of these runs as the victim and can drive every NUI callback.
WEB_RULES = [
    ("xss", "client", re.compile(r"""\.innerHTML\s*=""")),
    ("xss", "client", re.compile(r"""\.outerHTML\s*=""")),
    ("xss", "client", re.compile(r"""insertAdjacentHTML\s*\(""")),
    ("xss", "client", re.compile(r"""dangerouslySetInnerHTML""")),
    ("xss", "client", re.compile(r"""v-html""")),
    ("xss", "client", re.compile(r"""\{@html""")),
    ("xss", "client", re.compile(r"""document\.write\s*\(""")),
]

LUA_EXT = {".lua"}
WEB_EXT = {".js", ".jsx", ".ts", ".tsx", ".vue", ".svelte", ".html", ".htm"}
SKIP_DIRS = {".git", "node_modules", "dist", "build", ".yarn", "vendor", "stream"}
MAX_FILE_BYTES = 2_000_000


MANIFEST_NAMES = ("fxmanifest.lua", "__resource.lua")
SCRIPT_ENTRY_RE = re.compile(
    r"""\b(client|server|shared)_scripts?\b\s*(\{.*?\}|\(\s*(?:["'][^"']*["']\s*,?\s*)+\)|["'][^"']*["'])""",
    re.DOTALL,
)
QUOTED_RE = re.compile(r"""["']([^"']+)["']""")


def glob_to_regex(pattern: str) -> re.Pattern:
    """Resource-manifest glob: `*` stays inside one folder, `**` crosses folders."""
    out, i = [], 0
    while i < len(pattern):
        if pattern.startswith("**/", i):
            out.append("(?:.*/)?"); i += 3
        elif pattern.startswith("**", i):
            out.append(".*"); i += 2
        elif pattern[i] == "*":
            out.append("[^/]*"); i += 1
        elif pattern[i] == "?":
            out.append("[^/]"); i += 1
        else:
            out.append(re.escape(pattern[i])); i += 1
    return re.compile("".join(out) + r"\Z")


def strip_lua_comments(text: str) -> str:
    text = re.sub(r"--\[(=*)\[.*?\]\1\]", "", text, flags=re.DOTALL)
    return "\n".join(line.split("--", 1)[0] for line in text.splitlines())


def parse_manifest(text: str) -> dict[str, list[re.Pattern]]:
    """Script globs per side; `@resource/...` entries belong to other resources."""
    sides: dict[str, list[re.Pattern]] = {"client": [], "server": [], "shared": []}
    for match in SCRIPT_ENTRY_RE.finditer(strip_lua_comments(text)):
        for entry in QUOTED_RE.findall(match.group(2)):
            if not entry.startswith("@"):
                sides[match.group(1)].append(glob_to_regex(entry.lstrip("./")))
    return sides


def find_manifests(root: Path) -> dict[Path, dict[str, list[re.Pattern]]]:
    manifests = {}
    for name in MANIFEST_NAMES:
        for path in root.rglob(name):
            if any(part in SKIP_DIRS for part in path.relative_to(root).parts[:-1]):
                continue
            manifests.setdefault(path.parent, parse_manifest(path.read_text(encoding="utf-8", errors="replace")))
    return manifests


def file_side(path: Path, manifests: dict[Path, dict[str, list[re.Pattern]]]) -> str | None:
    """client / server / shared / unlisted for a Lua file, or None without a manifest."""
    owners = [d for d in manifests if d == path.parent or d in path.parents]
    if not owners:
        return None
    resource = max(owners, key=lambda d: len(d.parts))
    rel = path.relative_to(resource).as_posix()
    hit = {side for side, globs in manifests[resource].items() if any(g.match(rel) for g in globs)}
    if "shared" in hit or {"client", "server"} <= hit:
        return "shared"
    if hit:
        return hit.pop()
    return "unlisted"


def iter_files(root: Path):
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        if any(part in SKIP_DIRS for part in path.relative_to(root).parts[:-1]):
            continue
        ext = path.suffix.lower()
        if ext in LUA_EXT or ext in WEB_EXT:
            try:
                if path.stat().st_size > MAX_FILE_BYTES:
                    continue
            except OSError:
                continue
            yield path, ext


def strip_comment(line: str, ext: str) -> str:
    """Drop the obvious single-line comment so a commented-out handler does
    not seed a unit. Block comments and strings are left alone on purpose -
    over-reporting is safer than dropping a live boundary."""
    marker = "--" if ext in LUA_EXT else "//"
    idx = line.find(marker)
    return line[:idx] if idx != -1 else line


def unit_id(surface: str, rel: str, name: str, line: int) -> str:
    digest = hashlib.sha1(f"{surface}\0{rel}\0{name}\0{line}".encode("utf-8")).hexdigest()
    return f"{surface}-{digest[:10]}"


def scan_text(text: str, rel: str, ext: str, side: str | None = None) -> list[dict]:
    units = []
    rules = LUA_RULES if ext in LUA_EXT else WEB_RULES
    include_builtin = ext in LUA_EXT
    for lineno, raw in enumerate(text.splitlines(), 1):
        line = strip_comment(raw, ext)
        if not line.strip():
            continue
        for surface, rule_side, pattern in rules:
            for match in pattern.finditer(line):
                name = match.group(1) if match.groups() else ""
                # NUI callbacks and browser sinks are client by definition; the rest run where the file is loaded.
                use_manifest = side is not None and surface not in ("nui_callback", "xss")
                units.append({
                    "unit_id": unit_id(surface, rel, name, lineno),
                    "surface": surface,
                    "side": side if use_manifest else rule_side,
                    "side_from": "manifest" if use_manifest else "rule",
                    "name": name,
                    "file": rel,
                    "line": lineno,
                    "snippet": raw.strip()[:200],
                    "status": "planned",
                })
        if include_builtin:
            for match in BUILTIN_RE.finditer(line):
                name = match.group(1)
                units.append({
                    "unit_id": unit_id("builtin_event", rel, name, lineno),
                    "surface": "builtin_event",
                    "side": side or "server",
                    "side_from": "manifest" if side else "rule",
                    "games": BUILTIN_EVENTS[name],
                    "name": name,
                    "file": rel,
                    "line": lineno,
                    "snippet": raw.strip()[:200],
                    "status": "planned",
                })
    return units


def build_ledger(root: Path) -> list[dict]:
    units: list[dict] = []
    manifests = find_manifests(root)
    for path, ext in iter_files(root):
        rel = path.relative_to(root).as_posix()
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        side = file_side(path, manifests) if ext in LUA_EXT else None
        units.extend(scan_text(text, rel, ext, side))
    units.sort(key=lambda u: (u["surface"], u["file"], u["line"], u["name"]))
    return units


SELFTEST_LUA = """
RegisterNetEvent("shop:server:buy", function(data) end)
AddEventHandler("explosionEvent", function(sender, ev) end)
RegisterNUICallback("buy", function(data, cb) end)   -- client boundary
-- RegisterNetEvent("dead:code") this is commented out
RegisterCommand("giveitem", function(src, args) end)
exports("GetBalance", function(src) end)
MySQL.update.await("UPDATE users SET money = ?", { 1 })
Core.Callback.Register("trader:count", function(source, cb) end)
exports.vorp_inventory:addAllowedContextMenuEvent("trader:server:quickSell", GetCurrentResourceName())
"""

SELFTEST_JS = """
document.getElementById("x").innerHTML = data.name;  // xss sink
const safe = foo.textContent;
"""


def selftest() -> int:
    lua = scan_text(SELFTEST_LUA, "core/server.lua", ".lua")
    got = sorted({u["surface"] for u in lua})
    want = {"net_event", "builtin_event", "nui_callback", "command", "export", "sql", "callback"}
    ok = True
    if got != sorted(want):
        print(f"selftest FAIL: lua surfaces {got} != {sorted(want)}")
        ok = False
    if any(u["name"] == "dead:code" for u in lua):
        print("selftest FAIL: commented-out handler was seeded")
        ok = False
    nui = [u for u in lua if u["surface"] == "nui_callback"]
    if not nui or nui[0]["side"] != "client":
        print("selftest FAIL: NUI callback side")
        ok = False
    names = {u["name"] for u in lua}
    if not {"trader:count", "trader:server:quickSell"} <= names:
        print("selftest FAIL: VORP callback or context-menu event not seeded")
        ok = False
    web = scan_text(SELFTEST_JS, "html/app.js", ".js")
    if not any(u["surface"] == "xss" for u in web):
        print("selftest FAIL: xss sink not found")
        ok = False
    if len(web) != 1:
        print(f"selftest FAIL: expected 1 web unit, got {len(web)}")
        ok = False
    # Stable IDs: same input twice gives identical ledger.
    if json.dumps(scan_text(SELFTEST_LUA, "core/server.lua", ".lua")) != json.dumps(lua):
        print("selftest FAIL: ledger is not deterministic")
        ok = False
    ok = selftest_manifest() and ok
    print("b3sty audit ledger selftest passed." if ok else "b3sty audit ledger selftest FAILED.")
    return 0 if ok else 1


SELFTEST_MANIFEST = """
fx_version 'cerulean'
shared_script 'shared/config.lua'
client_scripts {
    '@ox_lib/init.lua',
    'client/*.lua',
}
server_scripts { 'server/**/*.lua' }
-- client_script 'dead.lua'
"""

SELFTEST_FILES = {
    "client/main.lua": 'RegisterNetEvent("res:client:refresh", function() end)\n'
                       'RegisterNuiCallback("close", function(data, cb) cb({}) end)\n'
                       'RegisterNUICallback("legacy", function(data, cb) cb({}) end)\n'
                       'RegisterRawNuiCallback("raw", function(req, res) end)\n'
                       'RegisterNuiCallbackType("oldest")\n'
                       'AddEventHandler("__cfx_nui:oldest", function(data, cb) cb({}) end)\n',
    "client/sub/nested.lua": 'RegisterNetEvent("res:client:nested", function() end)\n',
    "server/deep/handler.lua": 'RegisterNetEvent("res:server:buy", function() end)\n'
                               'AddEventHandler("explosionEvent", function(sender, ev) end)\n',
    "shared/config.lua": 'RegisterNetEvent("res:shared:sync", function() end)\n',
    "dead.lua": 'RegisterNetEvent("res:dead", function() end)\n',
}


def selftest_manifest() -> bool:
    import tempfile
    ok = True
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "res"
        for rel, body in {"fxmanifest.lua": SELFTEST_MANIFEST, **SELFTEST_FILES}.items():
            path = root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(body, encoding="utf-8")
        units = build_ledger(root)
    by_name = {}
    for unit in units:
        by_name.setdefault(unit["name"], unit)
    want_side = {
        "res:client:refresh": "client",   # net event in a client script is a client handler
        "res:client:nested": "unlisted",  # `client/*.lua` does not reach into subfolders
        "res:server:buy": "server",       # `server/**/*.lua` does
        "res:shared:sync": "shared",
        "res:dead": "unlisted",           # only a commented-out manifest line names it
        "explosionEvent": "server",
    }
    for name, side in want_side.items():
        got = by_name.get(name, {}).get("side")
        if got != side:
            print(f"selftest FAIL: {name} side {got!r} != {side!r}")
            ok = False
    if by_name.get("res:client:refresh", {}).get("side_from") != "manifest":
        print("selftest FAIL: side_from should be manifest")
        ok = False
    nui = sorted(u["name"] for u in units if u["surface"] == "nui_callback")
    if nui != ["close", "legacy", "oldest", "oldest", "raw"]:
        print(f"selftest FAIL: NUI callback forms {nui}")
        ok = False
    if by_name.get("explosionEvent", {}).get("games") != "both":
        print("selftest FAIL: builtin event lost its game tag")
        ok = False
    return ok


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("target", nargs="?", help="resource directory to scan")
    parser.add_argument("-o", "--output", help="write ledger JSON here instead of stdout")
    parser.add_argument("--selftest", action="store_true", help="run built-in fixtures and exit")
    args = parser.parse_args()

    if args.selftest:
        return selftest()
    if not args.target:
        parser.error("target directory required (or --selftest)")

    root = Path(args.target)
    if not root.is_dir():
        print(f"not a directory: {root}", file=sys.stderr)
        return 2

    units = build_ledger(root)
    payload = json.dumps(units, indent=2, ensure_ascii=False) + "\n"
    if args.output:
        Path(args.output).write_text(payload, encoding="utf-8")
        counts: dict[str, int] = {}
        for unit in units:
            counts[unit["surface"]] = counts.get(unit["surface"], 0) + 1
        summary = ", ".join(f"{k}:{v}" for k, v in sorted(counts.items())) or "none"
        print(f"{len(units)} units -> {args.output} ({summary})")
    else:
        sys.stdout.write(payload)
    return 0


if __name__ == "__main__":
    sys.exit(main())
