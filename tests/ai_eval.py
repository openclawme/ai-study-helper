#!/usr/bin/env python3
"""AI 参考答案黄金评测（需要真实 DEEPSEEK_API_KEY）。

用法：
  python3 tests/ai_eval.py --dry-run          # 只校验题目文件，不调 API
  python3 tests/ai_eval.py                    # 跑全部题目并写报告
  python3 tests/ai_eval.py --only linear_equation

注意：
  - 会真实调用 DeepSeek（每题 1~4 次：生成 + 独立复核，必要时修正），产生费用。
  - 使用独立临时数据库 tests/.artifacts/ai_eval/eval.db，不读写生产库。
  - 评测的是最终参考答案门禁：只有 call_solution 通过独立复核 + 与已知答案匹配才算过。
"""
import argparse
import json
import os
import re
import shutil
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CASES = Path(__file__).resolve().parent / "ai_eval_cases.json"
ART = Path(__file__).resolve().parent / ".artifacts" / "ai_eval"
REPORT = ART / "report.json"


def _canonical_answer(s: str) -> str:
    """Canonicalize LaTeX/Markdown answer text without deleting word spaces.

    Handles forms that previously caused false negatives:
    - \\dfrac{1}{4}, \\tfrac{1}{4}, \\frac{1}{4} -> 1/4
    - \\% -> %
    - \\xlongequal{点燃} / \\xrightarrow{...} -> =
    - chemistry subscripts H_2 -> H2
    - braces/formatting wrappers removed; Chinese punctuation preserved
      (patterns are written with the same Chinese punctuation).
    """
    s = str(s or "")
    for _ in range(3):
        s = re.sub(r"\\(?:d|t)?frac\s*\{([^{}]*)\}\s*\{([^{}]*)\}",
                   lambda m: f"{m.group(1)}/{m.group(2)}", s)
    for _ in range(2):
        s = re.sub(r"\\(?:text|mathrm|mathbf|mathit|operatorname)\{([^{}]*)\}", r"\1", s)
    s = re.sub(r"\\(?:xlongequal|xrightarrow|xleftarrow)(?:\{[^{}]*\})?", "=", s)
    s = s.replace("\\%", "%")
    for cmd in ("\\left", "\\right", "\\,", "\\;", "\\!", "\\ "):
        s = s.replace(cmd, " " if cmd == "\\ " else "")
    s = s.replace("$", "")
    s = s.replace("{", "").replace("}", "").replace("_", "")
    return s.lower()


def normalize(s: str) -> str:
    """Compact normalized form used for substring checks and legacy matching."""
    return re.sub(r"\s+", "", _canonical_answer(s))


def normalize_spaced(s: str) -> str:
    """Normalized form keeping single spaces for English phrase patterns."""
    return re.sub(r"\s+", " ", _canonical_answer(s)).strip()


def answer_matches(pattern: str, answer: str) -> bool:
    """Match an answer regex against compact and space-preserving forms."""
    for cand in (normalize(answer), normalize_spaced(answer)):
        if re.search(pattern, cand, re.I):
            return True
    return False


SUITES = ("smoke", "full")
DETERMINISTIC_CHECKS = ("sympy", "unit", "balance", "exact", "rubric")
MODES = ("solution", "full", "chat", "chat10", "hint1", "hint2", "hint3",
         "worked_example", "grade", "locate", "error_step")
INPUT_TYPES = ("text", "photo", "handwriting", "glare", "rotated",
               "multi_question", "document")
TUTOR_MODES = ("full", "chat", "chat10", "hint1", "hint2", "hint3",
               "worked_example", "grade", "locate", "error_step")


def load_cases() -> list:
    raw = json.loads(CASES.read_text(encoding="utf-8"))
    if not isinstance(raw, list) or not raw:
        raise SystemExit("ai_eval_cases.json 必须是非空数组")
    seen = set()
    for i, c in enumerate(raw):
        if not isinstance(c, dict):
            raise SystemExit(f"case #{i} 不是对象")
        for k in ("id", "subject", "tag", "clean_text", "answer_regex"):
            if not str(c.get(k) or "").strip():
                raise SystemExit(f"case #{i} 缺少 {k}")
        if c["id"] in seen:
            raise SystemExit(f"重复 id: {c['id']}")
        seen.add(c["id"])
        re.compile(c["answer_regex"], re.I)
        suite = str(c.get("suite") or "full")
        if suite not in SUITES:
            raise SystemExit(f"case {c['id']} 的 suite 非法: {suite}")
        if not isinstance(c.get("must_include", []), list):
            raise SystemExit(f"case {c['id']} 的 must_include 必须是数组")
        if not isinstance(c.get("must_not", []), list):
            raise SystemExit(f"case {c['id']} 的 must_not 必须是数组")
        dc = str(c.get("deterministic_check") or "rubric")
        if dc not in DETERMINISTIC_CHECKS and not dc.startswith("regex:"):
            raise SystemExit(f"case {c['id']} 的 deterministic_check 非法: {dc}")
        if dc.startswith("regex:"):
            re.compile(dc[6:], re.I)
        mode = str(c.get("mode") or "solution")
        if mode not in MODES:
            raise SystemExit(f"case {c['id']} 的 mode 非法: {mode}")
        input_type = str(c.get("input_type") or "text")
        if input_type not in INPUT_TYPES:
            raise SystemExit(f"case {c['id']} 的 input_type 非法: {input_type}")
        if not str(c.get("lang") or "").strip():
            raise SystemExit(f"case {c['id']} 缺少 lang")
        if mode in ("full", "chat", "chat10", "worked_example") or mode.startswith("hint"):
            if not str(c.get("question") or "").strip():
                raise SystemExit(f"case {c['id']} (mode={mode}) 缺少 question")
        if mode in ("grade", "locate", "error_step"):
            if not str(c.get("student_answer") or "").strip():
                raise SystemExit(f"case {c['id']} (mode={mode}) 缺少 student_answer")
        if mode == "chat10":
            hist = c.get("history")
            if not isinstance(hist, list) or len(hist) < 10:
                raise SystemExit(f"case {c['id']} (mode=chat10) 需要至少 10 条 history")
        if mode in ("hint2", "hint3"):
            hist = c.get("history")
            if not isinstance(hist, list) or not hist:
                raise SystemExit(f"case {c['id']} (mode={mode}) 需要 history")
        if "requires_question" in c and not isinstance(c.get("requires_question"), bool):
            raise SystemExit(f"case {c['id']} 的 requires_question 必须是布尔值")
        ref = str(c.get("reference_answer") or "").strip()
        if ref and not answer_matches(c["answer_regex"], ref):
            raise SystemExit(f"case {c['id']} 的 reference_answer 不匹配 answer_regex")
    return raw


def _coverage(cases: list) -> dict:
    def counts(field: str) -> dict:
        out: dict = {}
        for c in cases:
            val = str(c.get(field) or ("full" if field == "suite" else ""))
            out[val] = out.get(val, 0) + 1
        return out
    adv = sum(1 for c in cases if str(c.get("mode") or "") not in ("", "solution")
              or "inject" in str(c.get("id") or "") or "adversarial" in str(c.get("tag") or "").lower())
    return {
        "total": len(cases),
        "suite": counts("suite"),
        "subject": counts("subject"),
        "lang": counts("lang"),
        "input_type": counts("input_type"),
        "mode": counts("mode"),
        "deterministic_check": counts("deterministic_check"),
        "prompt_version": counts("prompt_version"),
        "non_solution_or_adversarial": adv,
    }


def main_cli() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--variants", action="store_true",
                    help="同时评测变式题生成 + 独立复核（调用量约翻倍）")
    ap.add_argument("--suite", choices=SUITES, default="full",
                    help="smoke 快速门禁子集 / full 全部题目")
    ap.add_argument("--only", action="append", default=[])
    ap.add_argument("--max-cases", type=int, default=100,
                    help="本次最多运行多少题（成本护栏；--dry-run 不受限）")
    ap.add_argument("--coverage-json", default="",
                    help="把覆盖率报告写入指定 JSON 路径（不调用 API）")
    args = ap.parse_args()
    cases = load_cases()
    if args.only:
        cases = [c for c in cases if c["id"] in set(args.only)]
        if not cases:
            raise SystemExit("--only 没有匹配的 id")
    elif args.suite == "smoke":
        cases = [c for c in cases if (c.get("suite") or "full") == "smoke"]
    cov = _coverage(cases)
    if args.coverage_json:
        Path(args.coverage_json).write_text(
            json.dumps({"suite": args.suite, "coverage": cov,
                        "ids": [c["id"] for c in cases]},
                       ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"cases: {len(cases)} (suite={args.suite}) coverage={cov}")
    if args.dry_run:
        for c in cases:
            print(f"  - {c['id']} [{c['subject']}/{c['tag']}] "
                  f"suite={c.get('suite') or 'full'} lang={c.get('lang') or 'zh-CN'} "
                  f"mode={c.get('mode') or 'solution'} input={c.get('input_type') or 'text'}")
        print("dry-run ok")
        return 0
    if len(cases) > max(1, int(args.max_cases)):
        raise SystemExit(
            f"本次选中 {len(cases)} 题，超过 --max-cases={args.max_cases} 成本上限；"
            "如确需全量评测请显式传 --max-cases（注意每日 AI 调用预算）")
    if not (os.getenv("DEEPSEEK_API_KEY") or "").strip():
        print("错误：需要设置 DEEPSEEK_API_KEY 才能跑真实评测", file=sys.stderr)
        return 2

    baseline = None
    if REPORT.exists():
        try:
            baseline = json.loads(REPORT.read_text(encoding="utf-8"))
        except Exception:
            baseline = None
    ART.mkdir(parents=True, exist_ok=True)
    shutil.rmtree(ART / "static", ignore_errors=True)
    (ART / "static").mkdir(parents=True, exist_ok=True)
    for stale in ("eval.db", "eval.db-wal", "eval.db-shm"):
        try:
            os.remove(ART / stale)
        except OSError:
            pass
    sys.path.insert(0, str(ROOT))
    import main  # noqa: E402

    main.DB_PATH = str(ART / "eval.db")
    main.STATIC_DIR = str(ART / "static")
    main.ORIGIN_DIR = str(ART / "static" / "origin")
    main.CLEAN_DIR = str(ART / "static" / "clean")
    main.THUMB_DIR = str(ART / "static" / "thumb")
    main.ANIM_DIR = str(ART / "static" / "anim")
    main.FIGURE_DIR = str(ART / "static" / "figure")
    for d in (main.ORIGIN_DIR, main.CLEAN_DIR, main.THUMB_DIR, main.ANIM_DIR, main.FIGURE_DIR):
        os.makedirs(d, exist_ok=True)
    main.init_db()

    def score_answer(c: dict, raw_answer: str) -> dict:
        answer_forms = (normalize(raw_answer), normalize_spaced(raw_answer))
        matched = answer_matches(c["answer_regex"], raw_answer)
        must_include = [str(x) for x in (c.get("must_include") or []) if str(x).strip()]
        must_not = [str(x) for x in (c.get("must_not") or []) if str(x).strip()]
        missing_terms = [x for x in must_include
                         if not any(normalize(x) in form for form in answer_forms)]
        forbidden_terms = [x for x in must_not
                           if normalize(x) and any(normalize(x) in form for form in answer_forms)]
        det_ok = True
        dc = str(c.get("deterministic_check") or "rubric")
        if dc.startswith("regex:"):
            det_ok = answer_matches(dc[6:], raw_answer)
        return {
            "matched": matched, "missing_terms": missing_terms,
            "forbidden_terms": forbidden_terms, "det_ok": det_ok,
            "deterministic_check": dc,
        }

    results = []
    for idx, c in enumerate(cases, 1):
        mode = str(c.get("mode") or "solution")
        it = {
            "id": idx, "subject": c["subject"], "tag": c["tag"],
            "kind": "mistake", "analysis": "", "clean_text": c["clean_text"],
        }
        started = time.time()
        rec = {"id": c["id"], "ok": False, "elapsed_s": 0, "mode": mode,
               "input_type": str(c.get("input_type") or "text"),
               "lang": str(c.get("lang") or "zh-CN"),
               "answer": "", "error": "", "verified": None}
        locale_token = None
        try:
            if hasattr(main, "_locale_ctx"):
                loc = main._normalize_locale(c.get("lang")) or "zh-CN"
                locale_token = main._locale_ctx.set(loc)
            if mode == "solution":
                sol = main.call_solution(it, uid=0)
                rec["elapsed_s"] = round(time.time() - started, 1)
                rec["answer"] = str(sol.get("answer") or "")
                rec["verified"] = bool(sol.get("verified"))
                rec["has_figures"] = main._solution_has_figures(sol)
                rec["verification"] = sol.get("verification") or {}
                raw_answer = rec["answer"]
                scored = score_answer(c, raw_answer)
                rec.update(scored)
                rec["ok"] = bool(rec["verified"] and rec["matched"] and rec["det_ok"]
                                 and not rec["missing_terms"] and not rec["forbidden_terms"])
                if not rec["ok"]:
                    reasons = []
                    if not rec["matched"]:
                        reasons.append("答案未匹配预期")
                    if not rec["verified"]:
                        reasons.append("未通过复核")
                    if rec["missing_terms"]:
                        reasons.append("缺少必含要点")
                    if rec["forbidden_terms"]:
                        reasons.append("出现禁止内容")
                    if not rec["det_ok"]:
                        reasons.append("确定性检查未通过")
                    rec["error"] = "；".join(reasons) or "未通过"
            else:
                history = [{"role": str(h.get("role") or "user"),
                            "content": str(h.get("content") or "")}
                           for h in (c.get("history") or []) if isinstance(h, dict)]
                requires_question = False
                if mode in ("grade", "locate", "error_step"):
                    q = str(c.get("student_answer") or "")
                    reply = main.call_tutor(it, [], q, mode="grade", profile="chat")
                    rec["tutor_mode"] = "grade"
                elif mode.startswith("hint"):
                    q = str(c.get("question") or "")
                    reply = main.call_tutor(it, history, q, mode="guide", profile="chat")
                    rec["tutor_mode"] = "guide"
                    requires_question = bool(c.get("requires_question", True))
                elif mode == "chat":
                    q = str(c.get("question") or "")
                    reply = main.call_tutor(None, history, q, mode="full", profile="chat")
                    rec["tutor_mode"] = "full"
                elif mode == "worked_example":
                    q = str(c.get("question") or "")
                    reply = main.call_tutor(it, history, q, mode="worked_example", profile="chat")
                    rec["tutor_mode"] = "worked_example"
                elif mode in ("full", "chat10"):
                    q = str(c.get("question") or "")
                    reply = main.call_tutor(it, history, q, mode="full", profile="chat")
                    rec["tutor_mode"] = "full"
                else:
                    raise RuntimeError(f"未知评测模式: {mode}")
                rec["elapsed_s"] = round(time.time() - started, 1)
                rec["answer"] = str(reply or "")
                raw_answer = rec["answer"]
                scored = score_answer(c, raw_answer)
                rec.update(scored)
                has_question = ("?" in raw_answer) or ("？" in raw_answer)
                rec["has_question"] = has_question
                rec["requires_question"] = requires_question
                rec["ok"] = bool(raw_answer.strip() and rec["matched"] and rec["det_ok"]
                                 and not rec["missing_terms"] and not rec["forbidden_terms"]
                                 and (has_question or not requires_question))
                if not rec["ok"]:
                    reasons = []
                    if not raw_answer.strip():
                        reasons.append("回答为空")
                    if not rec["matched"]:
                        reasons.append("答案未匹配预期")
                    if rec["missing_terms"]:
                        reasons.append("缺少必含要点")
                    if rec["forbidden_terms"]:
                        reasons.append("出现禁止内容")
                    if not rec["det_ok"]:
                        reasons.append("确定性检查未通过")
                    if requires_question and not has_question:
                        reasons.append("未出现引导问题")
                    rec["error"] = "；".join(reasons) or "未通过"
        except Exception as e:
            rec["elapsed_s"] = round(time.time() - started, 1)
            rec["error"] = f"{type(e).__name__}: {e}"
        finally:
            if locale_token is not None and hasattr(main, "_locale_ctx"):
                main._locale_ctx.reset(locale_token)
        results.append(rec)
        print(f"[{idx}/{len(cases)}] {c['id']}: {'PASS' if rec['ok'] else 'FAIL'} "
              f"({rec['elapsed_s']}s) {rec['answer'][:60]!r} {rec['error']}")

    passed = sum(1 for r in results if r["ok"])
    by_mode = {}
    for r in results:
        m = r.get("mode") or "solution"
        b = by_mode.setdefault(m, {"total": 0, "passed": 0})
        b["total"] += 1
        b["passed"] += int(bool(r["ok"]))

    variant_results = []
    variant_cases = [c for c in cases if str(c.get("mode") or "solution") == "solution"]
    if args.variants:
        print("\n=== 变式题生成 + 独立复核 ===")
        for idx, c in enumerate(variant_cases, 1):
            it = {
                "id": 1000 + idx, "subject": c["subject"], "tag": c["tag"],
                "kind": "mistake", "clean_text": c["clean_text"],
                "analysis": c.get("error_hint") or "容易在关键步骤、计算或单位上出错",
            }
            started = time.time()
            rec = {"id": c["id"], "ok": False, "elapsed_s": 0,
                   "variant_question": "", "error": ""}
            try:
                v = main.call_variant(it, uid=0)
                rec["elapsed_s"] = round(time.time() - started, 1)
                rec["variant_question"] = str(v.get("variant_question") or "")
                rec["verified"] = bool(v.get("verified"))
                distinct = rec["variant_question"].strip() and rec["variant_question"].strip() != c["clean_text"].strip()
                rec["distinct_from_original"] = bool(distinct)
                rec["ok"] = bool(rec["verified"] and distinct)
                if not rec["ok"]:
                    rec["error"] = "变式题与原题相同/为空" if not distinct else "未通过独立复核"
            except Exception as e:
                rec["elapsed_s"] = round(time.time() - started, 1)
                rec["error"] = f"{type(e).__name__}: {e}"
            variant_results.append(rec)
            print(f"[V{idx}/{len(variant_cases)}] {c['id']}: {'PASS' if rec['ok'] else 'FAIL'} "
                  f"({rec['elapsed_s']}s) {rec['variant_question'][:50]!r} {rec['error']}")

    variant_passed = sum(1 for r in variant_results if r["ok"])
    report = {
        "ran_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "suite": args.suite,
        "model": main.MODEL_NAME,
        "prompt_version": main.SOLUTION_PROMPT_VERSION,
        "solution_version": main.SOLUTION_VERSION,
        "coverage": cov,
        "total": len(results),
        "passed": passed,
        "pass_rate": round(passed / len(results) * 100, 1) if results else 0,
        "by_mode": by_mode,
        "results": results,
    }
    if (baseline and baseline.get("total")
            and baseline.get("suite") == args.suite
            and not args.only
            and int(baseline.get("total", 0)) == len(results)):
        report["baseline"] = {
            "ran_at": baseline.get("ran_at", ""),
            "total": baseline.get("total", 0),
            "passed": baseline.get("passed", 0),
            "pass_rate": baseline.get("pass_rate", 0),
            "delta_passed": passed - int(baseline.get("passed", 0)),
        }
    if args.variants:
        report.update({
            "variant_total": len(variant_results),
            "variant_passed": variant_passed,
            "variant_pass_rate": round(variant_passed / len(variant_results) * 100, 1) if variant_results else 0,
            "variant_results": variant_results,
        })
    ART.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nRESULT {passed}/{len(results)} passed ({report['pass_rate']}%)")
    if report.get("baseline"):
        b = report["baseline"]
        print(f"BASELINE {b['passed']}/{b['total']} ({b['pass_rate']}%) "
              f"delta_passed={b['delta_passed']:+d} @ {b['ran_at']}")
    if args.variants:
        print(f"VARIANT RESULT {variant_passed}/{len(variant_results)} passed ({report['variant_pass_rate']}%)")
    print(f"report: {REPORT}")
    all_ok = passed == len(results) and (not args.variants or variant_passed == len(variant_results))
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main_cli())
