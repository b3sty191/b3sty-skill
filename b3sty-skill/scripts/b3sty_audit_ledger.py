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
    # Table forms register several names at once; ox_lib and QBCore have their own wrappers.
    ("command", "server", re.compile(r"""(?:RegisterCommand|lib\.addCommand)\s*\(\s*\{\s*["']([^"']+)["']""")),
    ("command", "server", re.compile(r"""(?:lib\.addCommand|QBCore\.Commands\.Add|RSGCore\.Commands\.Add)\s*\(\s*["']([^"']+)["']""")),
    # Usable items run on a client "use" request; inventory hooks run on client inventory actions.
    ("usable_item", "server", re.compile(r"""(?:RegisterUsableItem|CreateUseableItem|CreateUsableItem|registerUsableItem)\s*\(\s*["']([^"']+)["']""")),
    ("inventory_hook", "server", re.compile(r"""registerHook\s*\(\s*["']([^"']+)["']""")),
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
    ("state_bag", "server", re.compile(r"""AddStateBagChangeHandler\s*\(\s*(?:["']([^"']*)["']|nil\b)""")),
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
SKIP_DIRS = {".git", "node_modules", ".yarn", "vendor", "stream"}
# Built NUI bundles are what players actually load, so web files there are scanned; Lua there is not.
LUA_ONLY_SKIP_DIRS = {"dist", "build"}
DYNAMIC_NET_RE = re.compile(r"""(?:RegisterNetEvent|RegisterServerEvent)\s*\(\s*([A-Za-z_][\w.]*)\s*[,)]""")
EVENT_NAME_LITERAL_RE = re.compile(r"""["']([\w-]+:[\w.:-]+)["']""")
HANDLER_RE = re.compile(r"""AddEventHandler\s*\(\s*["']([^"']+)["']""")
DYNAMIC_LOOKBACK_LINES = 40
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
        parents = path.relative_to(root).parts[:-1]
        if any(part in SKIP_DIRS for part in parents):
            continue
        ext = path.suffix.lower()
        if ext in LUA_EXT and any(part in LUA_ONLY_SKIP_DIRS for part in parents):
            continue
        if ext in LUA_EXT or ext in WEB_EXT:
            try:
                if path.stat().st_size > MAX_FILE_BYTES:
                    continue
            except OSError:
                continue
            yield path, ext


LONG_BRACKET_RE = re.compile(r"\[(=*)\[")


def mask_comments(text: str, ext: str) -> str:
    """Blank comments, keeping every offset and newline and every string intact.

    String-aware, so `"https://..."` or `"a -- b"` inside a string is not cut;
    a call spread over several lines still matches because offsets survive.
    """
    out = list(text)
    lua = ext in LUA_EXT

    def blank(a: int, b: int) -> None:
        for k in range(a, b):
            if out[k] != "\n":
                out[k] = " "

    i, n = 0, len(text)
    while i < n:
        if lua and text.startswith("--", i):
            long = LONG_BRACKET_RE.match(text, i + 2)
            if long:
                close = text.find("]" + long.group(1) + "]", long.end())
                end = n if close < 0 else close + len(long.group(0))
            else:
                end = text.find("\n", i)
                end = n if end < 0 else end
            blank(i, end)
            i = end
            continue
        if not lua and text.startswith("//", i):
            end = text.find("\n", i)
            end = n if end < 0 else end
            blank(i, end)
            i = end
            continue
        if not lua and text.startswith("/*", i):
            close = text.find("*/", i + 2)
            end = n if close < 0 else close + 2
            blank(i, end)
            i = end
            continue
        if lua:
            long = LONG_BRACKET_RE.match(text, i)
            if long:
                close = text.find("]" + long.group(1) + "]", long.end())
                i = n if close < 0 else close + len(long.group(0))
                continue
        ch = text[i]
        if ch in "\"'" or (ch == "`" and not lua):
            j = i + 1
            while j < n and text[j] != ch and (ch == "`" or text[j] != "\n"):
                j += 2 if text[j] == "\\" else 1
            i = j + 1
            continue
        i += 1
    return "".join(out)


def strip_comment(line: str, ext: str) -> str:
    """One-line form of mask_comments, kept for callers that scan a single line."""
    return mask_comments(line, ext)


def unit_id(surface: str, rel: str, name: str, line: int) -> str:
    digest = hashlib.sha1(f"{surface}\0{rel}\0{name}\0{line}".encode("utf-8")).hexdigest()
    return f"{surface}-{digest[:10]}"


def _unit(surface: str, side: str, side_from: str, name: str, rel: str, lineno: int, raw_lines: list[str], **extra) -> dict:
    unit = {
        "unit_id": unit_id(surface, rel, name, lineno),
        "surface": surface,
        "side": side,
        "side_from": side_from,
    }
    unit.update(extra)
    unit.update({
        "name": name,
        "file": rel,
        "line": lineno,
        "snippet": raw_lines[lineno - 1].strip()[:200] if lineno <= len(raw_lines) else "",
        "status": "planned",
    })
    return unit


def net_event_names(text: str, ext: str) -> set[str]:
    """Pass 1: every event name this file net-registers.

    Literal `RegisterNetEvent("x")` plus, for `RegisterNetEvent(name)` with a
    variable (a loop over a list), every event-shaped string literal in the
    lines just above it - over-reports on purpose."""
    if ext not in LUA_EXT:
        return set()
    code = mask_comments(text, ext)
    names = set()
    for match in re.finditer(r"""(?:RegisterNetEvent|RegisterServerEvent)\s*\(\s*["']([^"']+)["']""", code):
        names.add(match.group(1))
    for match in DYNAMIC_NET_RE.finditer(code):
        line = code.count("\n", 0, match.start())
        lines = code.splitlines()
        window = "\n".join(lines[max(0, line - DYNAMIC_LOOKBACK_LINES):line + 1])
        names.update(EVENT_NAME_LITERAL_RE.findall(window))
    return names


def scan_text(text: str, rel: str, ext: str, side: str | None = None, net_names: set[str] | None = None) -> list[dict]:
    """Pass 2: one unit per boundary. `net_names` are event names net-registered
    anywhere in the resource; an `AddEventHandler` for one of them is a
    client-reachable handler even though it does not say so itself."""
    units = []
    rules = LUA_RULES if ext in LUA_EXT else WEB_RULES
    lua = ext in LUA_EXT
    code = mask_comments(text, ext)
    raw_lines = text.splitlines()

    def line_of(offset: int) -> int:
        return code.count("\n", 0, offset) + 1

    for surface, rule_side, pattern in rules:
        for match in pattern.finditer(code):
            name = (match.group(1) or "") if match.groups() else ""
            # NUI callbacks and browser sinks are client by definition; the rest run where the file is loaded.
            use_manifest = side is not None and surface not in ("nui_callback", "xss")
            units.append(_unit(surface, side if use_manifest else rule_side,
                               "manifest" if use_manifest else "rule", name, rel, line_of(match.start()), raw_lines))
    if not lua:
        return units

    for match in DYNAMIC_NET_RE.finditer(code):
        units.append(_unit("net_event", side or "server", "manifest" if side else "rule",
                           f"<dynamic:{match.group(1)}>", rel, line_of(match.start()), raw_lines))
    for match in BUILTIN_RE.finditer(code):
        name = match.group(1)
        units.append(_unit("builtin_event", side or "server", "manifest" if side else "rule", name, rel,
                           line_of(match.start()), raw_lines, games=BUILTIN_EVENTS[name]))
    for match in HANDLER_RE.finditer(code):
        name = match.group(1)
        if name in (net_names or set()) and name not in BUILTIN_EVENTS:
            units.append(_unit("net_handler", side or "server", "manifest" if side else "rule", name, rel,
                               line_of(match.start()), raw_lines))
    return units


def build_ledger(root: Path) -> list[dict]:
    units: list[dict] = []
    manifests = find_manifests(root)
    files = []
    for path, ext in iter_files(root):
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        files.append((path, ext, text))
    net_names: set[str] = set()
    for _, ext, text in files:
        net_names |= net_event_names(text, ext)
    for path, ext, text in files:
        rel = path.relative_to(root).as_posix()
        side = file_side(path, manifests) if ext in LUA_EXT else None
        units.extend(scan_text(text, rel, ext, side, net_names))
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
    ok = selftest_surfaces() and ok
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


SELFTEST_SURFACES = {
    "fxmanifest.lua": "fx_version 'cerulean'\nserver_scripts { 'server/*.lua' }\nui_page 'web/dist/index.html'\n",
    "server/main.lua": (
        'local url = "https://example.com/hook" RegisterNetEvent("res:server:afterUrl", function() end)\n'
        'RegisterNetEvent(\n    "res:server:multiline",\n    function() end\n)\n'
        'for _, name in ipairs({\n    "res:server:pay",\n    "res:server:save",\n}) do\n    RegisterNetEvent(name)\nend\n'
        'AddEventHandler("res:server:pay", function(amount) end)\n'
        'AddEventHandler("res:server:localOnly", function() end)\n'
        'lib.addCommand("heal", { help = "x" }, function(source, args) end)\n'
        'lib.addCommand({ "tp", "teleport" }, { help = "x" }, function(source, args) end)\n'
        'exports.ox_inventory:registerHook("swapItems", function(payload) end, {})\n'
        'AddStateBagChangeHandler(nil, nil, function(bagName, key, value) end)\n'
        'ESX.RegisterUsableItem("bread", function(source) end)\n'
        '--[[ RegisterNetEvent("res:dead:block") ]]\n'
    ),
    "web/dist/assets/index.js": 'el.innerHTML = name;\n',
    "web/node_modules/lib/index.js": 'el.innerHTML = name;\n',
}


def selftest_surfaces() -> bool:
    import tempfile
    ok = True
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "res"
        for rel, body in SELFTEST_SURFACES.items():
            path = root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(body, encoding="utf-8")
        units = build_ledger(root)
    got = {(u["surface"], u["name"]): u for u in units}
    want = [
        ("net_event", "res:server:afterUrl"),
        ("net_event", "res:server:multiline"),
        ("net_event", "<dynamic:name>"),
        ("net_handler", "res:server:pay"),
        ("command", "heal"),
        ("command", "tp"),
        ("inventory_hook", "swapItems"),
        ("state_bag", ""),
        ("usable_item", "bread"),
        ("xss", ""),
    ]
    for key in want:
        if key not in got:
            print(f"selftest FAIL: surface {key} not seeded")
            ok = False
    if got.get(("net_event", "res:server:multiline"), {}).get("line") != 2:
        print("selftest FAIL: multi-line call should point at its first line")
        ok = False
    if ("net_handler", "res:server:localOnly") in got or ("net_event", "res:dead:block") in got:
        print("selftest FAIL: a local-only handler or a block-commented event was seeded")
        ok = False
    xss_files = sorted(u["file"] for u in units if u["surface"] == "xss")
    if xss_files != ["web/dist/assets/index.js"]:
        print(f"selftest FAIL: built NUI bundle scanning {xss_files}")
        ok = False
    return ok


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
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
