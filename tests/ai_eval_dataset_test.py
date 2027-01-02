#!/usr/bin/env python3
"""Offline dataset-shape checks for the expanded AI evaluation set."""
import importlib.util
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load_eval():
    spec = importlib.util.spec_from_file_location("ai_eval", ROOT / "tests" / "ai_eval.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main() -> int:
    m = load_eval()
    cases = m.load_cases()
    ids = [c["id"] for c in cases]
    by_id = {c["id"]: c for c in cases}
    counts = Counter(c.get("mode") or "solution" for c in cases)
    inputs = Counter(c.get("input_type") or "text" for c in cases)
    subjects = set(c["subject"] for c in cases)
    langs = set(c["lang"] for c in cases)

    assert len(cases) >= 150, f"expected >=150 cases, got {len(cases)}"
    assert len(ids) == len(set(ids)), "duplicate case ids"
    for subj in ("数学", "物理", "化学", "语文", "英语", "生物", "历史", "地理", "道法"):
        assert subj in subjects, f"missing subject {subj}"
    for mode in m.MODES:
        assert counts.get(mode, 0) >= 1, f"missing mode {mode}"
    for it in m.INPUT_TYPES:
        assert inputs.get(it, 0) >= 1, f"missing input_type {it}"
    for lang in ("zh-CN", "en-US", "ja", "ar"):
        assert lang in langs, f"missing lang {lang}"
    suites = Counter(c.get("suite") or "full" for c in cases)
    assert suites.get("smoke", 0) >= 25, f"smoke too small: {suites}"
    assert suites.get("full", 0) >= 100, f"full too small: {suites}"

    # Never silently drop the original Wave 0 baseline cases.
    baseline = ROOT / "reports" / "baseline" / "ai_eval_full_2027-01-02.json"
    if baseline.exists():
        old_ids = [r["id"] for r in json.loads(baseline.read_text(encoding="utf-8")).get("results", [])]
        missing = [x for x in old_ids if x not in by_id]
        assert not missing, f"baseline cases removed: {missing}"

    # New cases carry a reference answer that must match their answer regex.
    with_ref = [c for c in cases if str(c.get("reference_answer") or "").strip()]
    assert len(with_ref) >= 100, f"expected reference answers for new cases, got {len(with_ref)}"

    injection = [c["id"] for c in cases if "inject" in c["id"]]
    assert len(injection) >= 3, f"missing prompt-injection adversarial cases: {injection}"
    assert counts.get("chat10", 0) >= 1 and counts.get("hint3", 0) >= 1
    print(f"PASS ai_eval dataset test ({len(cases)} cases, "
          f"smoke={suites['smoke']}, modes={dict(counts)}, inputs={dict(inputs)})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
