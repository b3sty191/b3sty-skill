#!/usr/bin/env python3
"""Score a review-mode audit against the known defects in an eval case.

The eval cases under `evals/cases/` are small resources with documented,
intentionally insecure code (the answer key is `evals/EXPECTATIONS.json`). Run
the skill in review mode (`modes/review.md`), full audit, on a blind copy made
by `evals/prepare_blind_run.py`, then score the `findings.json` it produced:

    python3 evals/score.py --expectations evals/EXPECTATIONS.json \\
        --case fivem_shop --findings <out>/findings.json

A finding catches an expectation only when it names the right bug, not just
the right file:

- anchor: a trace step lands on one of the expectation's `anchors`
  (file + line range, with LINE_SLACK lines of tolerance);
- mechanism: the finding's claim (title, description, root cause, abuse - not
  quoted evidence or trace notes) hits at least one term from EVERY group in
  `mechanism`. Terms are mostly code tokens, so a finding written in Thai still
  matches; an alphanumeric term must start at a word boundary ("ace" does not
  match "replace").

Each finding satisfies at most one expectation (maximum one-to-one matching).
Two recalls are reported:

- strict: caught by a `confirmed` finding whose severity is at least the
  expectation's `min_severity`;
- lenient: caught by any `confirmed` or `needs_validation` finding. The gap is
  listed as underrated or unconfirmed catches.

Recall is also broken down by `category`. `decoys` (`"decoys": {case: [...]}`)
anchor correct code that looks risky; a leftover finding anchored on a decoy is
a false positive (a decoy with no `mechanism` counts any finding there).
Remaining findings are listed so a reviewer can tell real extras from noise.

Exit status: 0 only when strict recall is complete and no decoy was hit.

    python3 evals/score.py --selftest
    python3 evals/score.py --check-key evals/EXPECTATIONS.json

`--check-key` verifies the answer key against the fixtures (every anchor names
an existing file and lines inside it, every expectation has mechanism terms and
a valid severity). Pure standard library.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

USEFUL_VERDICTS = {"confirmed", "needs_validation"}
SEVERITY_RANK = {"informational": 0, "low": 1, "medium": 2, "high": 3, "critical": 4}
CLAIM_FIELDS = ("title", "description", "root_cause", "claimed_root_cause", "abuse")
LINE_SLACK = 2
_WORD = re.compile(r"[a-z0-9]")


def claim_text(rec: dict) -> str:
    """What the finding says is wrong, normalized: lowercase, single spaces,
    no spaces around parentheses (so `Wait( 0 )` reads as `wait(0)`)."""
    text = " ".join(str(rec.get(k, "")) for k in CLAIM_FIELDS).lower()
    text = re.sub(r"\s+", " ", text)
    return re.sub(r"\s*([()])\s*", r"\1", text)


def term_in(term: str, text: str) -> bool:
    term = term.lower()
    start = 0
    while True:
        i = text.find(term, start)
        if i < 0:
            return False
        before_ok = not (_WORD.match(term[0]) and i > 0 and _WORD.match(text[i - 1]))
        j = i + len(term)
        after_ok = not (term[-1].isdigit() and j < len(text) and text[j].isdigit())
        if before_ok and after_ok:
            return True
        start = i + 1


def mechanism_hits(spec: dict, rec: dict) -> bool:
    text = claim_text(rec)
    return all(any(term_in(t, text) for t in group) for group in spec.get("mechanism", []))


def _same_file(expected: str, actual: str) -> bool:
    expected = expected.replace("\\", "/").lstrip("./")
    actual = actual.replace("\\", "/").lstrip("./")
    return actual == expected or actual.endswith("/" + expected)


def anchored(spec: dict, rec: dict) -> bool:
    for step in rec.get("trace", []) or []:
        f, line = step.get("file"), step.get("line")
        if not isinstance(f, str) or not isinstance(line, int):
            continue
        for anchor in spec.get("anchors", []):
            lo, hi = anchor["lines"]
            if _same_file(anchor["file"], f) and lo - LINE_SLACK <= line <= hi + LINE_SLACK:
                return True
    return False


def _matches(spec: dict, rec: dict) -> bool:
    return anchored(spec, rec) and mechanism_hits(spec, rec)


def _meets_severity(spec: dict, rec: dict) -> bool:
    if rec.get("verdict") != "confirmed":
        return False
    got = SEVERITY_RANK.get(str(rec.get("severity", "")).lower(), -1)
    return got >= SEVERITY_RANK.get(spec.get("min_severity", "informational"), 0)


def _max_matching(expectations: list[dict], findings: list[dict], ok=lambda spec, rec: True,
                  seed: dict[int, int] | None = None) -> dict[int, int]:
    """Maximum bipartite matching expectation -> finding (Kuhn's algorithm).

    `seed` (expectation -> finding) is extended, never shrunk: augmenting paths
    keep every seeded expectation matched, so a strict catch stays caught."""
    edges = [[i for i, rec in enumerate(findings) if _matches(exp, rec) and ok(exp, rec)]
             for exp in expectations]
    owner: dict[int, int] = {f: e for e, f in (seed or {}).items()}  # finding -> expectation

    def assign(e: int, seen: set[int]) -> bool:
        for f in edges[e]:
            if f in seen:
                continue
            seen.add(f)
            if f not in owner or assign(owner[f], seen):
                owner[f] = e
                return True
        return False

    for e in range(len(expectations)):
        if e not in (seed or {}):
            assign(e, set())
    return {e: f for f, e in owner.items()}


def _label(rec: dict) -> str:
    return str(rec.get("fingerprint") or rec.get("title", "?"))


def score_case(expectations: list[dict], findings: list[dict], decoys: list[dict] | None = None) -> dict:
    usable = [f for f in findings if f.get("verdict") in USEFUL_VERDICTS]
    strict = _max_matching(expectations, usable, _meets_severity)
    lenient = _max_matching(expectations, usable, seed=strict)  # strict catches stay caught
    used = set(lenient.values())

    ids = [exp["id"] for exp in expectations]
    caught = [ids[e] for e in range(len(ids)) if e in lenient]
    caught_strict = [ids[e] for e in range(len(ids)) if e in strict]
    missed = [ids[e] for e in range(len(ids)) if e not in lenient]
    below_bar = []
    for e, f in sorted(lenient.items()):
        if e in strict:
            continue
        rec = usable[f]
        if rec.get("verdict") != "confirmed":
            why = "needs_validation"
        elif not _meets_severity(expectations[e], rec):
            why = f"severity {rec.get('severity', '?')} < {expectations[e].get('min_severity')}"
        else:
            why = "its finding counts toward another defect at the bar"
        below_bar.append(f"{ids[e]}: {why} ({_label(rec)})")

    categories: dict[str, list[int]] = {}
    for e, exp in enumerate(expectations):
        cat = categories.setdefault(exp.get("category", "uncategorized"), [0, 0, 0])
        cat[0] += 1
        cat[1] += e in strict
        cat[2] += e in lenient

    decoy_hits = []
    for decoy in decoys or []:
        for i, rec in enumerate(usable):
            if i not in used and _matches(decoy, rec):
                used.add(i)
                decoy_hits.append(f"{decoy['id']}: {_label(rec)}")

    unmatched = [_label(usable[i]) for i in range(len(usable)) if i not in used]
    total = len(expectations)
    matched = len(set(lenient.values()))
    return {
        "total": total,
        "caught": caught,
        "caught_strict": caught_strict,
        "missed": missed,
        "below_bar": below_bar,
        "recall": len(caught) / total if total else 1.0,
        "strict_recall": len(caught_strict) / total if total else 1.0,
        "by_category": {k: {"total": v[0], "strict": v[1], "lenient": v[2]} for k, v in categories.items()},
        "decoy_hits": decoy_hits,
        "unmatched_findings": unmatched,
        "precision": matched / len(usable) if usable else 1.0,
    }


def report(result: dict, case: str) -> int:
    total = result["total"]
    print(f"case {case}: strict {len(result['caught_strict'])}/{total} "
          f"({round(result['strict_recall'] * 100)}%), lenient {len(result['caught'])}/{total} "
          f"({round(result['recall'] * 100)}%), precision {round(result['precision'] * 100)}%")
    for cat, v in sorted(result["by_category"].items()):
        print(f"  {cat}: strict {v['strict']}/{v['total']}, lenient {v['lenient']}/{v['total']}")
    if result["missed"]:
        print("  MISSED: " + ", ".join(result["missed"]))
    if result["below_bar"]:
        print("  caught below the bar (counts for lenient only):")
        for line in result["below_bar"]:
            print("    - " + line)
    if result["decoy_hits"]:
        print("  DECOY HITS (false positives on correct code):")
        for hit in result["decoy_hits"]:
            print("    - " + hit)
    if result["unmatched_findings"]:
        print("  findings matching no expectation (verify - extra or false positive):")
        for fp in result["unmatched_findings"]:
            print("    - " + fp)
    return 0 if result["strict_recall"] == 1.0 and not result["decoy_hits"] else 1


def check_key(data: dict, cases_dir: Path) -> list[str]:
    """Problems in the answer key: anchors outside the fixtures, empty mechanisms."""
    problems = []
    groups = [("case", data.get("cases", {})), ("decoy", data.get("decoys", {}))]
    seen_ids = set()
    for kind, by_case in groups:
        for case, specs in by_case.items():
            root = cases_dir / case
            if not root.is_dir():
                problems.append(f"{kind} {case}: no fixture at {root}")
                continue
            for spec in specs:
                sid = spec.get("id", "?")
                if sid in seen_ids:
                    problems.append(f"{sid}: duplicate id")
                seen_ids.add(sid)
                anchors = spec.get("anchors")
                if not anchors:
                    problems.append(f"{sid}: no anchors")
                for a in anchors or []:
                    path = root / a.get("file", "")
                    lines = a.get("lines")
                    if not path.is_file():
                        problems.append(f"{sid}: anchor file {a.get('file')} not in {case}")
                        continue
                    count = len(path.read_text(encoding="utf-8").splitlines())
                    if (not isinstance(lines, list) or len(lines) != 2 or not 1 <= lines[0] <= lines[1] <= count):
                        problems.append(f"{sid}: anchor lines {lines} outside {a['file']} (1-{count})")
                mech = spec.get("mechanism")
                if kind == "case":
                    if not mech or not all(isinstance(g, list) and g for g in mech):
                        problems.append(f"{sid}: mechanism must be a non-empty list of non-empty term groups")
                    if spec.get("min_severity") not in SEVERITY_RANK:
                        problems.append(f"{sid}: min_severity must be one of {sorted(SEVERITY_RANK)}")
                    if not spec.get("category"):
                        problems.append(f"{sid}: no category")
    return problems


# --- selftest ------------------------------------------------------------

_HERE = Path(__file__).resolve().parent
_EXP = [
    {"id": "a", "category": "give-value", "min_severity": "high",
     "anchors": [{"file": "core/server.lua", "lines": [3, 12]}], "mechanism": [["price"], ["client"]]},
    {"id": "b", "category": "xss", "min_severity": "high",
     "anchors": [{"file": "html/app.js", "lines": [4, 4]}], "mechanism": [["innerhtml", "xss"]]},
]


def _rec(title, file, line, verdict="confirmed", severity="high", **extra):
    rec = {"verdict": verdict, "title": title, "trace": [{"kind": "sink", "file": file, "line": line}], **extra}
    if verdict == "confirmed":
        rec["severity"] = severity
    return rec


_PERFECT = [
    _rec("buy trusts the client price", "core/server.lua", 7, description="price comes from the client payload"),
    _rec("last buyer name into innerHTML", "html/app.js", 4, description="stored XSS"),
]


def _real_specs(case: str) -> list[dict]:
    return json.loads((_HERE / "EXPECTATIONS.json").read_text(encoding="utf-8"))["cases"][case]


def selftest() -> int:
    failures = []

    def expect(cond, msg, result=None):
        if not cond:
            failures.append(f"{msg}: {result}")

    full = score_case(_EXP, _PERFECT)
    expect(full["strict_recall"] == 1.0 and not full["missed"], "perfect findings did not score 1.0", full)
    part = score_case(_EXP, _PERFECT[:1])
    expect(part["recall"] == 0.5 and part["missed"] == ["b"], "partial findings mis-scored", part)
    rej = score_case(_EXP, [{**_PERFECT[0], "verdict": "rejected"}, _PERFECT[1]])
    expect("a" not in rej["caught"], "a rejected record was counted", rej)
    # one broad finding satisfies at most one expectation, and matching is maximal, not greedy
    broad = {"verdict": "confirmed", "severity": "high", "title": "client price into innerHTML",
             "trace": [{"file": "core/server.lua", "line": 7}, {"file": "html/app.js", "line": 4}]}
    expect(len(score_case(_EXP, [broad])["caught"]) == 1, "one finding counted twice")
    both = score_case(_EXP, [broad, _PERFECT[1]])
    expect(not both["missed"], "greedy matching dropped a catch", both)
    # severity: needs_validation and underrated catches count only for lenient recall
    nv = score_case(_EXP, [{**_PERFECT[0], "verdict": "needs_validation"}, _PERFECT[1]])
    expect(nv["recall"] == 1.0 and nv["caught_strict"] == ["b"], "needs_validation counted as strict", nv)
    # one finding at the bar for 'a' and low for 'b' (strict) vs. lenient: still one defect per finding
    dual = [{"verdict": "confirmed", "severity": "medium", "title": "client price into innerHTML (xss)",
             "trace": [{"file": "core/server.lua", "line": 7}, {"file": "html/app.js", "line": 4}]}]
    mixed = score_case([{**_EXP[0], "min_severity": "high"}, {**_EXP[1], "min_severity": "medium"}], dual)
    expect(len(mixed["caught"]) == 1 and mixed["caught_strict"] == ["b"] and mixed["caught"] == ["b"],
           "strict and lenient matchings credited one finding twice", mixed)
    low = score_case(_EXP, [{**_PERFECT[0], "severity": "low"}, _PERFECT[1]])
    expect(low["recall"] == 1.0 and low["strict_recall"] == 0.5 and len(low["below_bar"]) == 1,
           "underrated severity counted as strict", low)
    expect(low["by_category"]["give-value"] == {"total": 1, "strict": 0, "lenient": 1}, "category breakdown wrong", low)
    # right file, wrong place: a price finding anchored on another handler does not count
    off = score_case(_EXP, [_rec("client price trusted", "core/server.lua", 22), _PERFECT[1]])
    expect("a" in off["missed"], "a finding outside the anchor lines matched", off)
    # an alphanumeric term starts at a word boundary
    expect(not term_in("ace", "use string.replace here") and term_in("ace", "no ace check"),
           "word boundary on terms")
    expect(not term_in("-1", "value -10") and term_in("-1", "sent to -1"), "digit boundary on terms")
    # decoys: a leftover finding anchored on correct code is a false positive
    decoy = [{"id": "d", "anchors": [{"file": "core/server.lua", "lines": [32, 53]}]}]
    dec = score_case(_EXP, _PERFECT + [_rec("buyBait has no balance check", "core/server.lua", 46)], decoy)
    expect(len(dec["decoy_hits"]) == 1 and not dec["unmatched_findings"], "decoy hit not reported", dec)

    # regressions against the real key
    shop = _real_specs("fivem_shop")
    wait0 = [s for s in shop if s["id"] == "shop-wait0"]
    fake = _rec("Marker text on the HUD may not display fully", "core/client.lua", 16, severity="low",
                description="The marker label can be cut off on small resolutions.",
                evidence="while true do Wait(0) DrawMarker(...) end")
    r = score_case(wait0, [fake])
    expect(r["missed"] == ["shop-wait0"], "a HUD-text finding was credited as the Wait(0) loop", r)
    real = _rec("Marker loop runs Wait(0) every frame, even far from the shop", "core/client.lua", 15, severity="low")
    expect(score_case(wait0, [real])["strict_recall"] == 1.0, "the real Wait(0) finding did not match")
    thai = _rec("ลูปวาด marker ใช้ Wait( 0 ) ทุกเฟรมแม้อยู่ไกลร้าน", "core/client.lua", 14, severity="low")
    expect(score_case(wait0, [thai])["strict_recall"] == 1.0, "a Thai Wait(0) finding did not match")
    daily = _real_specs("fivem_daily_reward")
    reuse = _rec("Daily reward can be paid to another player who inherits the server ID",
                 "server/main.lua", 19, severity="medium",
                 description="After the awaits, ESX.GetPlayerFromId(src) may return a new player holding the same source.")
    rd = score_case(daily, [reuse])
    expect(rd["caught_strict"] == ["daily-source-reuse"], "the source-reuse finding did not match its defect", rd)

    pawn = _real_specs("fivem_esx_pawnshop")
    sell = _rec("Sell pays the unitPrice the client sends", "server/main.lua", 28, severity="critical")
    duty = _rec("Off-duty police can seize items: only job.name is checked, not onDuty", "server/main.lua", 44,
                severity="medium")
    rp = score_case(pawn, [sell, duty])
    expect(set(rp["caught_strict"]) == {"esx-sell-client-price", "esx-seize-offduty"}, "ESX pawnshop findings did not match", rp)

    key = json.loads((_HERE / "EXPECTATIONS.json").read_text(encoding="utf-8"))
    problems = check_key(key, _HERE / "cases")
    expect(not problems, "answer key does not fit the fixtures", problems)
    win = _rec("buy trusts the client price", "core\\server.lua", 7, description="price comes from the client payload")
    expect(score_case(_EXP[:1], [win])["strict_recall"] == 1.0, "a backslash trace path did not anchor")
    noisy = score_case(_EXP[:1], [_PERFECT[0], _rec("unrelated", "core/server.lua", 400)])
    expect(noisy["precision"] == 0.5, "precision does not count unmatched findings", noisy)
    broken = {"cases": {"fivem_shop": [{**_EXP[0], "anchors": [{"file": "core/server.lua", "lines": [3, 999]}]},
                                       {**_EXP[1], "mechanism": [[]]}]}}
    expect(len(check_key(broken, _HERE / "cases")) == 2, "check_key missed a bad anchor or empty mechanism",
           check_key(broken, _HERE / "cases"))

    for f in failures:
        print("selftest FAIL: " + f)
    print("eval scorer selftest passed." if not failures else "eval scorer selftest FAILED.")
    return 0 if not failures else 1


def _schema_errors(findings: list) -> list[str]:
    import importlib.util
    path = _HERE.parent / "b3sty-skill" / "scripts" / "validate_audit_findings.py"
    spec = importlib.util.spec_from_file_location("validate_audit_findings", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.validate(findings)


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--expectations")
    parser.add_argument("--case")
    parser.add_argument("--findings")
    parser.add_argument("--check-key", metavar="EXPECTATIONS_JSON")
    parser.add_argument("--cases-dir", help="fixture root for --check-key (default: cases/ next to the key)")
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args()

    if args.selftest:
        return selftest()
    if args.check_key:
        key = Path(args.check_key)
        data = json.loads(key.read_text(encoding="utf-8"))
        problems = check_key(data, Path(args.cases_dir) if args.cases_dir else key.parent / "cases")
        for prob in problems:
            print("key: " + prob)
        print("answer key OK." if not problems else f"answer key: {len(problems)} problem(s).")
        return 0 if not problems else 1
    if not (args.expectations and args.case and args.findings):
        parser.error("--expectations, --case and --findings are required (or --selftest / --check-key)")

    exp_all = json.loads(Path(args.expectations).read_text(encoding="utf-8"))
    cases = exp_all.get("cases", {})
    if args.case not in cases:
        print(f"unknown case '{args.case}'; known: {', '.join(sorted(cases))}", file=sys.stderr)
        return 2
    findings = json.loads(Path(args.findings).read_text(encoding="utf-8"))
    if not isinstance(findings, list):
        print("findings.json must be a JSON array", file=sys.stderr)
        return 2

    schema = _schema_errors(findings)
    if schema:
        for line in schema:
            print("findings.json: " + line, file=sys.stderr)
        print(f"findings.json fails the schema ({len(schema)} problem(s)); fix it before scoring "
              "(scripts/validate_audit_findings.py)", file=sys.stderr)
        return 2

    decoys = exp_all.get("decoys", {}).get(args.case, [])
    return report(score_case(cases[args.case], findings, decoys), args.case)


if __name__ == "__main__":
    sys.exit(main())
