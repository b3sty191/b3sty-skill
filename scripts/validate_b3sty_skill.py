#!/usr/bin/env python3
"""Validate b3sty-skill package wiring before publishing."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
# Codex lists skills by name only; this second name says FiveM and leads to SKILL.md.
CODEX_SIGNPOST = "codex/fivem-redm-lua/SKILL.md"
REQUIRED_PATHS = [
    "SKILL.md",
    "AGENTS.md",
    "README.md",
    "agents/openai.yaml",
    CODEX_SIGNPOST,
    "skills/common/lua-module.md",
    "skills/common/style.md",
    "skills/common/fxserver.md",
    "skills/common/native-rules.md",
    "skills/common/native-usage.md",
    "skills/common/resource-structure.md",
    "skills/common/security-performance.md",
    "skills/common/give-value-hardening.md",
    "skills/common/client-input-validation.md",
    "skills/common/server-hardening.md",
    "skills/common/performance.md",
    "skills/common/review-questions.md",
    "skills/common/fxserver-components.md",
    "skills/common/networking.md",
    "skills/common/nui.md",
    "skills/common/runtime.md",
    "skills/common/database.md",
    "skills/common/debugging.md",
    "skills/common/ox-lib.md",
    "skills/common/ox-ecosystem.md",
    "skills/common/input.md",
    "skills/common/streaming.md",
    "skills/common/locale.md",
    "skills/common/operations.md",
    "skills/common/multi-resource.md",
    "skills/common/asset-protection.md",
    "skills/common/frameworks.md",
    "modes/review.md",
    "modes/new-resource.md",
    "modes/perf.md",
    "modes/ideate.md",
    "scripts/b3sty_audit_ledger.py",
    "scripts/validate_audit_findings.py",
    "references/audit-findings-schema.md",
    "skills/common/network-performance.md",
    "skills/fivem/rules.md",
    "skills/redm/rules.md",
    "skills/redm/vorp.md",
    "memory/common/README.md",
    "memory/common/native-bugs.md",
    "memory/common/common-errors.md",
    "memory/common/cfx-patterns.md",
    "memory/common/security-performance.md",
    "memory/fivem/README.md",
    "memory/fivem/native-bugs.md",
    "memory/redm/README.md",
    "memory/redm/native-bugs.md",
    "references/natives/fivem-gta5-natives.md",
    "references/natives/redm-rdr3-natives.md",
    "references/natives/build_natives_doc.py",
    "references/natives/SOURCES.md",
    "references/server.cfg.example",
    ".github/workflows/validate.yml",
    ".claude-plugin/marketplace.json",
    ".claude-plugin/plugin.json",
]


def fail(message: str, failures: list[str]) -> None:
    failures.append(message)


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def check_required_paths(failures: list[str]) -> None:
    for relative in REQUIRED_PATHS:
        if not (ROOT / relative).exists():
            fail(f"Missing required path: {relative}", failures)


def check_skill_frontmatter(skill_text: str, failures: list[str]) -> None:
    match = re.match(r"^---\n(?P<body>.*?)\n---\n", skill_text, re.DOTALL)
    if not match:
        fail("SKILL.md is missing YAML frontmatter", failures)
        return

    frontmatter = match.group("body")
    if "name: b3sty-skill" not in frontmatter:
        fail("SKILL.md frontmatter must include name: b3sty-skill", failures)
    description = re.search(r"^description:\s*(.*)$", frontmatter, re.MULTILINE)
    if not description:
        fail("SKILL.md frontmatter must include description", failures)
    else:
        raw = description.group(1).strip()
        # An unquoted YAML scalar with ": " or " #" breaks strict parsers (the skills CLI skips the skill).
        if raw[:1] not in "\"'" and (": " in raw or " #" in raw):
            fail("SKILL.md description contains ': ' or ' #'; wrap it in double quotes", failures)
        text = raw[1:-1] if raw[:1] in "\"'" and raw[-1:] == raw[:1] else raw
        if len(text) > 1024:
            fail(f"SKILL.md description is {len(text)} characters; maximum is 1024", failures)
    if "RedM" not in frontmatter or "FiveM" not in frontmatter:
        fail("SKILL.md description should mention RedM and FiveM", failures)


def check_modes(failures: list[str]) -> None:
    # Modes, not nested SKILL.md files: claude.ai takes a zip with exactly one, so it has to leave the signpost out.
    allowed = {ROOT / "SKILL.md", ROOT / CODEX_SIGNPOST}
    nested = [p for p in ROOT.rglob("SKILL.md") if p not in allowed and ".git" not in p.parts]
    for path in nested:
        fail(f"Nested SKILL.md breaks skill upload: {path.relative_to(ROOT).as_posix()}", failures)
    for mode_path in sorted((ROOT / "modes").glob("*.md")):
        relative = mode_path.relative_to(ROOT).as_posix()
        text = read_text(mode_path)
        if not text.startswith("# "):
            fail(f"{relative} must start with a '# ' title line", failures)
        if not re.search(r"^Use when:\s*\S", text, re.MULTILINE):
            fail(f"{relative} needs a 'Use when:' trigger line", failures)


def check_routing_table(skill_text: str, failures: list[str]) -> None:
    """Routing rows use bare names for skills/common; make sure each resolves."""
    for line in skill_text.splitlines():
        if not line.startswith("| ") or line.startswith(("| Open", "| Request", "|---")):
            continue
        name = line.split("|")[1].strip()
        if "/" in name or "`" in name or " " in name:
            continue  # written-out path, or a Modes-table trigger phrase
        if not (ROOT / "skills" / "common" / f"{name}.md").exists():
            fail(f"SKILL.md routing row has no skills/common/{name}.md", failures)


# Hex values and CAPS names in the rules that are not natives (constants,
# placeholders, event/weapon/component names). Everything else must exist in
# references/natives/ so a typo or invented native cannot slip into a rule.
NON_NATIVE_HEX = {"0x7fffffff", "0x1234abcd"}
NON_NATIVE_NAMES = {
    "REQUEST_CONTROL_EVENT", "NATIVE_NAME", "SAVE_QUERY", "MAX_SAVE_FAILS",
    "INPUT_PUSH_TO_TALK", "ERR_STR_FAILURE",
    # data_file types
    "HANDLING_FILE", "VEHICLE_LAYOUTS_FILE", "VEHICLE_METADATA_FILE", "DLC_ITYP_REQUEST",
}
NON_NATIVE_PREFIXES = ("WEAPON_", "COMPONENT_", "TXHOST_")


def check_native_refs(paths: list[Path], failures: list[str]) -> None:
    reference_text = "".join(
        read_text(ROOT / "references" / "natives" / name)
        for name in ["fivem-gta5-natives.md", "redm-rdr3-natives.md"]
    )
    known_hex = {value.lower() for value in re.findall(r"0x[0-9A-Fa-f]+", reference_text)}
    known_names = set(re.findall(r"^#+\s+`(_?[A-Z0-9_]+)`", reference_text, re.MULTILINE))

    for path in paths:
        relative = path.relative_to(ROOT).as_posix()
        for number, line in enumerate(read_text(path).splitlines(), 1):
            for value in re.findall(r"\b0x[0-9A-Fa-f]{8}(?:[0-9A-Fa-f]{8})?\b", line):
                lowered = value.lower()
                cited = f"docs.fivem.net/natives/?_{lowered}" in line.lower()  # CFX native with its doc link
                if lowered not in known_hex and lowered not in NON_NATIVE_HEX and not cited:
                    fail(f"{relative}:{number} hash {value} is not in references/natives/", failures)
            for name in re.findall(r"`(_?[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+)`", line):
                if name in known_names or name in NON_NATIVE_NAMES or name.startswith(NON_NATIVE_PREFIXES):
                    continue
                fail(f"{relative}:{number} native {name} is not in references/natives/", failures)


def check_backticked_paths(markdown_path: Path, failures: list[str]) -> None:
    text = read_text(markdown_path)
    for value in re.findall(r"`([^`]+)`", text):
        normalized = value.replace("\\", "/")
        if not normalized.startswith(("skills/", "memory/", "references/", "agents/", "scripts/")):
            continue

        candidate = ROOT / normalized
        if not candidate.exists():
            relative = markdown_path.relative_to(ROOT).as_posix()
            fail(f"{relative} references missing path: {normalized}", failures)


SECTION_REF = re.compile(r"`((?:(?:skills|memory|references)/[^`]+|SKILL)\.md)` -> ([^\n]+)")
_HEADING_CACHE: dict[Path, set[str]] = {}


def _headings(path: Path) -> set[str]:
    if path not in _HEADING_CACHE:
        _HEADING_CACHE[path] = {
            line.lstrip("#").strip()
            for line in read_text(path).splitlines()
            if line.startswith("#")
        }
    return _HEADING_CACHE[path]


def check_section_references(markdown_path: Path, failures: list[str]) -> None:
    """Validate `path.md` -> Section cross-references against real headings.

    Section names may be followed by prose ("... for the full rules") or list
    several sections; only the first section is validated, using the longest
    word-prefix that matches a heading in the target file.
    """
    text = read_text(markdown_path)
    for match in SECTION_REF.finditer(text):
        target = ROOT / match.group(1)
        if not target.exists():
            continue  # reported by check_backticked_paths

        headings = _headings(target)
        words = match.group(2).strip().split(" ")
        if not any(
            " ".join(words[:end]).rstrip(",.;:)") in headings
            for end in range(len(words), 0, -1)
        ):
            relative = markdown_path.relative_to(ROOT).as_posix()
            shown = " ".join(words[:8])
            fail(
                f"{relative} references missing section: {match.group(1)} -> {shown}",
                failures,
            )


def check_openai_yaml(failures: list[str]) -> None:
    text = read_text(ROOT / "agents/openai.yaml")
    if "display_name:" not in text:
        fail("agents/openai.yaml is missing interface.display_name", failures)
    if "short_description:" not in text:
        fail("agents/openai.yaml is missing interface.short_description", failures)
    if "$b3sty-skill" not in text:
        fail("agents/openai.yaml default_prompt must mention $b3sty-skill", failures)


def check_marketplace_json(failures: list[str]) -> None:
    path = ROOT / ".claude-plugin/marketplace.json"
    if not path.exists():
        return  # reported by check_required_paths
    try:
        data = json.loads(read_text(path))
    except json.JSONDecodeError as exc:
        fail(f".claude-plugin/marketplace.json is not valid JSON: {exc}", failures)
        return

    if not data.get("name"):
        fail(".claude-plugin/marketplace.json is missing name", failures)
    if not (data.get("owner") or {}).get("name"):
        fail(".claude-plugin/marketplace.json is missing owner.name", failures)
    plugins = data.get("plugins") or []
    if not any(p.get("name") == "b3sty-skill" for p in plugins):
        fail(".claude-plugin/marketplace.json must define the b3sty-skill plugin", failures)


def check_plugin_json(failures: list[str]) -> None:
    path = ROOT / ".claude-plugin/plugin.json"
    if not path.exists():
        return  # reported by check_required_paths
    try:
        data = json.loads(read_text(path))
    except json.JSONDecodeError as exc:
        fail(f".claude-plugin/plugin.json is not valid JSON: {exc}", failures)
        return
    # Without this key Claude Code scans skills/ only and `claude plugin eval` runs with no skill at all.
    if data.get("skills") != ["./"]:
        fail('.claude-plugin/plugin.json must set "skills": ["./"], the root SKILL.md', failures)
    if "version" in data:
        fail(".claude-plugin/plugin.json must not pin a version: users would stop getting updates", failures)


def check_memory_readmes(failures: list[str]) -> None:
    for relative in ["memory/common/README.md", "memory/fivem/README.md", "memory/redm/README.md"]:
        text = read_text(ROOT / relative)
        if "Date:" not in text or "Game build:" not in text:
            fail(f"{relative} should include Date and Game build template fields", failures)


def check_reference_toc(failures: list[str]) -> None:
    for relative in ["skills/common/security-performance.md", "memory/common/cfx-patterns.md"]:
        text = read_text(ROOT / relative)
        if "## Contents" not in text:
            fail(f"{relative} is long and should include a Contents section", failures)


def check_eval_fixtures(failures: list[str]) -> None:
    """Eval fixtures must not name their own bugs: EXPECTATIONS.json is the answer key."""
    for path in sorted((ROOT / "evals" / "cases").rglob("*")):
        if path.is_file() and "planted" in read_text(path).lower():
            fail(f"Eval fixture leaks its answer key (remove the PLANTED hint): {path.relative_to(ROOT).as_posix()}", failures)


def main() -> int:
    failures: list[str] = []
    skill_text = read_text(ROOT / "SKILL.md")

    check_required_paths(failures)
    check_skill_frontmatter(skill_text, failures)
    check_openai_yaml(failures)
    check_marketplace_json(failures)
    check_plugin_json(failures)
    check_memory_readmes(failures)
    check_reference_toc(failures)
    check_modes(failures)
    check_routing_table(skill_text, failures)
    check_eval_fixtures(failures)

    # Validate cross-links (backticked skill/memory/references paths) everywhere
    # rules live, not only the top-level entry points. Skip the large generated
    # native reference dumps; they are searched with rg, not cross-linked.
    generated_natives = {
        ROOT / "references" / "natives" / "fivem-gta5-natives.md",
        ROOT / "references" / "natives" / "redm-rdr3-natives.md",
    }
    cross_link_files = [ROOT / "SKILL.md", ROOT / "README.md", ROOT / "AGENTS.md"]
    cross_link_files += sorted((ROOT / "skills").rglob("*.md"))
    cross_link_files += sorted((ROOT / "memory").rglob("*.md"))
    cross_link_files += sorted((ROOT / "modes").glob("*.md"))
    cross_link_files += [
        path for path in (ROOT / "references").rglob("*.md") if path not in generated_natives
    ]
    rule_files = [ROOT / "SKILL.md"] + sorted((ROOT / "skills").rglob("*.md"))
    rule_files += sorted((ROOT / "memory").rglob("*.md")) + sorted((ROOT / "modes").glob("*.md"))
    check_native_refs(rule_files, failures)

    for markdown_path in cross_link_files:
        check_backticked_paths(markdown_path, failures)
        check_section_references(markdown_path, failures)

    if failures:
        print("b3sty-skill validation failed:")
        for failure in failures:
            print(f"- {failure}")
        return 1

    print("b3sty-skill validation passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
