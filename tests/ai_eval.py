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


def normalize(s: str) -> str:
    s = str(s or "")
    # 处理 \text{N} / \mathrm{N} / \mathbf{N} 等（允许一层嵌套）
    for _ in range(2):
        s = re.sub(r"\\(?:text|mathrm|mathbf|mathit|operatorname)\{([^{}]*)\}", r"\1", s)
    s = s.replace("$", "")
    for cmd in ("\\left", "\\right", "\\,", "\\;", "\\!", "\\ "):
        s = s.replace(cmd, "")
    s = s.replace("{", "").replace("}", "")
    s = s.replace("，", ",").replace("。", ".")
    s = re.sub(r"\s+", "", s)
    return s.lower()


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
    return raw


def main_cli() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--variants", action="store_true",
                    help="同时评测变式题生成 + 独立复核（调用量约翻倍）")
    ap.add_argument("--only", action="append", default=[])
    args = ap.parse_args()
    cases = load_cases()
    if args.only:
        cases = [c for c in cases if c["id"] in set(args.only)]
        if not cases:
            raise SystemExit("--only 没有匹配的 id")
    print(f"cases: {len(cases)}")
    if args.dry_run:
        for c in cases:
            print(f"  - {c['id']} [{c['subject']}/{c['tag']}]")
        print("dry-run ok")
        return 0
    if not (os.getenv("DEEPSEEK_API_KEY") or "").strip():
        print("错误：需要设置 DEEPSEEK_API_KEY 才能跑真实评测", file=sys.stderr)
        return 2

    if ART.exists():
        shutil.rmtree(ART)
    (ART / "static").mkdir(parents=True, exist_ok=True)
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

    results = []
    for idx, c in enumerate(cases, 1):
        it = {
            "id": idx, "subject": c["subject"], "tag": c["tag"],
            "kind": "mistake", "analysis": "", "clean_text": c["clean_text"],
        }
        started = time.time()
        rec = {"id": c["id"], "ok": False, "elapsed_s": 0,
               "answer": "", "error": "", "verified": False}
        try:
            sol = main.call_solution(it, uid=0)
            rec["elapsed_s"] = round(time.time() - started, 1)
            rec["answer"] = str(sol.get("answer") or "")
            rec["verified"] = bool(sol.get("verified"))
            rec["has_figures"] = main._solution_has_figures(sol)
            rec["verification"] = sol.get("verification") or {}
            answer_norm = normalize(sol.get("answer") or "")
            matched = bool(re.search(c["answer_regex"], answer_norm, re.I))
            rec["matched"] = matched
            rec["ok"] = bool(rec["verified"] and matched)
            if not rec["ok"]:
                rec["error"] = "答案未匹配预期" if not matched else "未通过复核"
        except Exception as e:
            rec["elapsed_s"] = round(time.time() - started, 1)
            rec["error"] = f"{type(e).__name__}: {e}"
        results.append(rec)
        print(f"[{idx}/{len(cases)}] {c['id']}: {'PASS' if rec['ok'] else 'FAIL'} "
              f"({rec['elapsed_s']}s) {rec['answer'][:60]!r} {rec['error']}")

    passed = sum(1 for r in results if r["ok"])

    variant_results = []
    if args.variants:
        print("\n=== 变式题生成 + 独立复核 ===")
        for idx, c in enumerate(cases, 1):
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
            print(f"[V{idx}/{len(cases)}] {c['id']}: {'PASS' if rec['ok'] else 'FAIL'} "
                  f"({rec['elapsed_s']}s) {rec['variant_question'][:50]!r} {rec['error']}")

    variant_passed = sum(1 for r in variant_results if r["ok"])
    report = {
        "ran_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "model": main.MODEL_NAME,
        "prompt_version": main.SOLUTION_PROMPT_VERSION,
        "solution_version": main.SOLUTION_VERSION,
        "total": len(results),
        "passed": passed,
        "pass_rate": round(passed / len(results) * 100, 1) if results else 0,
        "results": results,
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
    if args.variants:
        print(f"VARIANT RESULT {variant_passed}/{len(variant_results)} passed ({report['variant_pass_rate']}%)")
    print(f"report: {REPORT}")
    all_ok = passed == len(results) and (not args.variants or variant_passed == len(variant_results))
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main_cli())
