#!/usr/bin/env python3
"""Offline regression tests for AI eval answer normalization (no API calls).

Guards the false negatives found in the Wave 0 baseline:
LaTeX fractions, percent escape, chemistry subscripts/xlongequal,
English phrase spacing, and Chinese punctuation preservation.
"""
import importlib.util
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load_eval():
    spec = importlib.util.spec_from_file_location("ai_eval", ROOT / "tests" / "ai_eval.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main() -> int:
    m = load_eval()
    checks = []

    def check(name, cond, detail=None):
        checks.append((name, bool(cond), detail))
        if not cond:
            raise AssertionError(f"{name}: {detail}")

    fixtures = [
        ("dfrac fraction", r"1/4|0\.25|四分之一", r"$\dfrac{1}{4}$", True),
        ("tfrac fraction", r"1/4|0\.25", r"$\tfrac{1}{4}$", True),
        ("frac fraction", r"1/4|0\.25", r"$\frac{1}{4}$", True),
        ("wrong fraction rejected", r"1/4|0\.25", r"$\dfrac{1}{2}$", False),
        ("escaped percent", r"5\s*%", r"$5\%$", True),
        ("wrong percent rejected", r"5\s*%", r"$6\%$", False),
        ("english phrase spacing", r"was\s+written", "was written", True),
        ("english missing space rejected", r"was\s+written", "waswrite", False),
        ("english bike translation", r"(ride(s)? (a |my )?bike to school|go(es)? to school by bike)",
         "I ride a bike to school every day.", True),
        ("chinese comma preserved",
         r"(删去.*(通过|使)|通过这次活动，我明白了)",
         "修改为：通过这次活动，我明白了团结的重要性。", True),
        ("chemistry subscript + xlongequal",
         r"2\s*h2.*o2.*2\s*h2o",
         r"$2H_2+O_2\xlongequal{点燃}2H_2O$", True),
        ("chemistry wrong coefficient rejected",
         r"2\s*h2.*o2.*2\s*h2o|2H2\s*\+\s*O2\s*=\s*2H2O",
         r"$H_2+O_2\xlongequal{点燃}H_2O_2$", False),
        ("unit with space", r"(15cm|15平方厘米)", "15 cm", True),
        ("sqrt latex", r"6\s*(\\?sqrt\{?2\}?|√2)", r"$6\sqrt{2}$", True),
        ("word boundary in phrase", r"\bin\b", "in 2024", True),
    ]
    for name, pat, answer, expected in fixtures:
        got = m.answer_matches(pat, answer)
        check(name, got == expected, {"pattern": pat, "answer": answer, "got": got})

    # Replay every saved Wave 0 baseline answer through the new matcher offline.
    baseline = ROOT / "reports" / "baseline" / "ai_eval_full_2027-01-02.json"
    if baseline.exists():
        cases = {c["id"]: c for c in m.load_cases()}
        rep = json.loads(baseline.read_text(encoding="utf-8"))
        mismatches = []
        for rec in rep.get("results", []):
            c = cases.get(rec["id"])
            if not c or not rec.get("answer"):
                continue
            ans = rec["answer"]
            forms = (m.normalize(ans), m.normalize_spaced(ans))
            matched = m.answer_matches(c["answer_regex"], ans)
            missing = [x for x in (c.get("must_include") or [])
                       if not any(m.normalize(x) in f for f in forms)]
            forbidden = [x for x in (c.get("must_not") or [])
                         if m.normalize(x) and any(m.normalize(x) in f for f in forms)]
            dc = str(c.get("deterministic_check") or "rubric")
            det_ok = True if not dc.startswith("regex:") else m.answer_matches(dc[6:], ans)
            # Baseline answers were all marked verified by the independent reviewer;
            # after fixing normalization they must all satisfy rubric checks.
            if rec.get("verified") and not (matched and not missing and not forbidden and det_ok):
                mismatches.append({"id": rec["id"], "matched": matched,
                                   "missing": missing, "forbidden": forbidden, "det": det_ok})
        check("all verified Wave 0 baseline answers now match", not mismatches, mismatches)

    print(f"PASS ai_eval normalize test ({len(checks)} checks)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
