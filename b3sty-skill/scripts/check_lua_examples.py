#!/usr/bin/env python3
"""Syntax-check and lint every ```lua block in the skill docs.

Syntax: CfxLua extensions are rewritten to plain Lua 5.4 first (compound
assignment, backtick hashes) and the block is compiled, so the check proves the
example parses, not that it runs.

Lint: a block fails when it teaches a known-wrong pattern (comments are ignored):

- `== true` / `~= true` applied directly to a native-style call (a name that
  starts with a capital letter, or `Citizen.InvokeNative(...)`): natives return
  integers such as `1`, so the comparison is false when the native says yes;
- `RegisterCommand(..., false)` (or with no third argument) together with an `IsPlayerAceAllowed(...,
  "command.<name>")` check: an unrestricted command grants `command.<name>` to
  everyone, so that check always passes.

Markers, each on its own line directly above the fence (they may be stacked):

- `<!-- lua-check: skip -->` skips the syntax check for an intentionally
  partial block (the lint still runs);
- `<!-- lua-check: wrong-example -->` skips the lint for a block that shows the
  wrong pattern on purpose (the syntax check still runs).

Eval fixtures are not docs and are not checked.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DOC_GLOBS = ["SKILL.md", "skills/**/*.md", "memory/**/*.md", "modes/*.md"]
MARKER = re.compile(r"^<!-- lua-check: (?P<name>[\w-]+) -->$")
SKIP, WRONG_EXAMPLE = "skip", "wrong-example"
FENCE = re.compile(r"^(?P<indent>[ \t]*)```lua[ \t]*$")
NATIVE_CALL = re.compile(r"(?<![\w.:])(?P<name>Citizen\.InvokeNative|[A-Z]\w*)\s*\(")
EQ_TRUE_AFTER = re.compile(r"\s*(?P<op>[=~]=)\s*true\b")
EQ_TRUE_BEFORE = re.compile(r"\btrue\s*(?P<op>[=~]=)\s*$")
REGISTER_COMMAND = re.compile(r"(?<![\w.:])RegisterCommand\s*\(")
UNRESTRICTED_TAIL = re.compile(r",\s*(?:false|nil)\s*$")
COMMAND_ACE_CHECK = re.compile(r"(?<![\w.:])IsPlayerAceAllowed\s*\([^,]*,\s*[\"']command\.")
LONG_BRACKET = re.compile(r"\[(=*)\[")
COMPOUND = re.compile(
    r"^(?P<lhs>[ \t]*[A-Za-z_][\w.:\[\]\"']*)[ \t]*(?:\+|-|\*|/|<<|>>|&|\||\^)=(?!=)(?P<rhs>.*)$"
)
BACKTICK_HASH = re.compile(r"`[^`\n]*`")


def to_plain_lua(code: str) -> str:
    """Comments are dropped first, so `x += 1 -- note` does not become `x = (1 -- note)`."""
    lines = []
    for line in mask(code)[0].splitlines():
        line = BACKTICK_HASH.sub("0", line)
        match = COMPOUND.match(line)
        if match:
            line = f"{match.group('lhs')} = ({match.group('rhs').strip()})"
        lines.append(line)
    return "\n".join(lines) + "\n"


def mask(code: str) -> tuple[str, str]:
    """Return (code without comments, code without comments or string contents).

    Both keep every offset and newline of `code`, so a match in one view can be
    located in the other.
    """
    plain, masked = list(code), list(code)

    def blank(views, start, end):
        for view in views:
            for i in range(start, end):
                if view[i] != "\n":
                    view[i] = " "

    i = 0
    while i < len(code):
        if code.startswith("--", i):
            long = LONG_BRACKET.match(code, i + 2)
            if long:
                close = code.find("]" + long.group(1) + "]", long.end())
                end = len(code) if close < 0 else close + len(long.group(0))
            else:
                end = code.find("\n", i)
                end = len(code) if end < 0 else end
            blank((plain, masked), i, end)
            i = end
            continue
        long = LONG_BRACKET.match(code, i)
        if long:
            close = code.find("]" + long.group(1) + "]", long.end())
            end = len(code) if close < 0 else close
            blank((masked,), long.end(), end)
            i = end + len(long.group(0))
            continue
        if code[i] in "\"'`":
            quote, j = code[i], i + 1
            while j < len(code) and code[j] not in (quote, "\n"):
                j += 2 if code[j] == "\\" else 1
            blank((masked,), i + 1, min(j, len(code)))
            i = j + 1
            continue
        i += 1
    return "".join(plain), "".join(masked)


def closing_paren(masked: str, open_index: int) -> int:
    depth = 0
    for i in range(open_index, len(masked)):
        if masked[i] == "(":
            depth += 1
        elif masked[i] == ")":
            depth -= 1
            if depth == 0:
                return i
    return -1


def top_level_commas(masked: str, start: int, end: int) -> int:
    depth = count = 0
    for ch in masked[start:end]:
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        elif ch == "," and depth == 0:
            count += 1
    return count


def lint(code: str):
    """Yield (line within the block, message) for each wrong pattern."""
    plain, masked = mask(code)

    def line_of(offset):
        return masked.count("\n", 0, offset) + 1

    for call in NATIVE_CALL.finditer(masked):
        close = closing_paren(masked, call.end() - 1)
        if close < 0:
            continue
        compare = EQ_TRUE_AFTER.match(masked, close + 1) or EQ_TRUE_BEFORE.search(masked, 0, call.start())
        if compare:
            yield line_of(call.start()), (
                f"`{compare.group('op')} true` on `{call.group('name')}(...)`: natives return integers "
                "such as `1`, not `true`; test the result directly")

    if COMMAND_ACE_CHECK.search(plain):
        for call in REGISTER_COMMAND.finditer(masked):
            close = closing_paren(masked, call.end() - 1)
            if close > 0 and (UNRESTRICTED_TAIL.search(masked, call.end(), close)
                              or top_level_commas(masked, call.end(), close) < 2):
                yield line_of(call.start()), (
                    "`RegisterCommand(..., false)` (or no third argument) with an `IsPlayerAceAllowed(..., \"command.<name>\")` check: "
                    "an unrestricted command grants `command.<name>` to everyone, so the check always passes")


def lua_blocks(path: Path):
    """Yield (fence line, body, markers) for every ```lua block."""
    lines = path.read_text(encoding="utf-8").splitlines()
    index = 0
    while index < len(lines):
        match = FENCE.match(lines[index])
        if not match:
            index += 1
            continue

        markers = set()
        above = index - 1
        while above >= 0 and (marker := MARKER.match(lines[above].strip())):
            markers.add(marker.group("name"))
            above -= 1
        indent = len(match.group("indent"))
        start = index + 1
        body = []
        index += 1
        while index < len(lines) and lines[index].strip() != "```":
            body.append(lines[index][indent:] if lines[index][:indent].strip() == "" else lines[index])
            index += 1
        index += 1
        yield start, "\n".join(body), markers


def find_compiler():
    for name in ("luac5.4", "luac"):
        binary = shutil.which(name)
        if binary:
            version = subprocess.run([binary, "-v"], capture_output=True, text=True)
            if "5.4" in (version.stdout + version.stderr):
                return lambda source: compile_with_luac(binary, source)
    try:
        from lupa import lua54  # type: ignore

        runtime = lua54.LuaRuntime()
        loader = runtime.eval("function(s) local f, err = load(s, '=example') return err end")
        return lambda source: loader(source)
    except ImportError:
        return None


def compile_with_luac(binary: str, source: str):
    with tempfile.NamedTemporaryFile("w", suffix=".lua", delete=False, encoding="utf-8") as handle:
        handle.write(source)
        name = handle.name
    try:
        result = subprocess.run([binary, "-p", name], capture_output=True, text=True)
        return (result.stderr or result.stdout).replace(name, "example").strip() or None
    finally:
        Path(name).unlink()


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    compile_source = find_compiler()
    if compile_source is None:
        print("No Lua 5.4 compiler found: install lua5.4 (luac5.4) or `pip install lupa`.")
        return 2

    paths = sorted({path for pattern in DOC_GLOBS for path in ROOT.glob(pattern)})
    checked = linted = 0
    failures = []
    findings = []
    for path in paths:
        relative = path.relative_to(ROOT).as_posix()
        for line, code, markers in lua_blocks(path):
            if SKIP not in markers:
                checked += 1
                error = compile_source(to_plain_lua(code))
                if error:
                    failures.append(f"{relative}:{line}: {error}")
            if WRONG_EXAMPLE not in markers:
                linted += 1
                findings.extend(f"{relative}:{line + offset}: {message}" for offset, message in lint(code))

    if failures:
        print(f"Lua example check failed ({len(failures)} of {checked} blocks):")
        for failure in failures:
            print(f"- {failure}")
    if findings:
        print(f"Lua example lint failed ({len(findings)} finding(s) in {linted} blocks); "
              "mark an intentional wrong example with <!-- lua-check: wrong-example -->:")
        for finding in findings:
            print(f"- {finding}")
    if failures or findings:
        return 1

    print(f"Lua example check passed ({checked} blocks compiled, {linted} linted).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
