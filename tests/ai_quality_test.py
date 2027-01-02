#!/usr/bin/env python3
"""AI 答案/变式题/绘图质量门禁单元测试（不调用真实 API）。

验证：
  - 生成 → 独立复核 → 通过才返回并按 verified 缓存
  - 复核失败 → 带复核意见修正一次 → 再次复核
  - 两次复核都不通过 / 复核置信度不足 → 抛错，绝不返回未复核答案
  - 解题图必须通过确定性 FigureSpec 校验与复核员 figures_valid；错误图形不放行
  - 变式题同样走独立复核，不通过不返回
  - 旧版缓存（无 verified）一律视为不可用
  - 复核员看不到既有错因分析，避免被错误分析带偏
"""
import json
import os
import shutil
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ART = Path(__file__).resolve().parent / ".artifacts" / "ai_quality_unit"
if ART.exists():
    shutil.rmtree(ART)
(ART / "static").mkdir(parents=True, exist_ok=True)
os.environ["DEEPSEEK_API_KEY"] = "sk-local-unit-test"
sys.path.insert(0, str(ROOT))

import main  # noqa: E402

main.DB_PATH = str(ART / "quality.db")
main.STATIC_DIR = str(ART / "static")
main.ORIGIN_DIR = str(ART / "static" / "origin")
main.CLEAN_DIR = str(ART / "static" / "clean")
main.THUMB_DIR = str(ART / "static" / "thumb")
main.ANIM_DIR = str(ART / "static" / "anim")
main.FIGURE_DIR = str(ART / "static" / "figure")
for _d in (main.ORIGIN_DIR, main.CLEAN_DIR, main.THUMB_DIR, main.ANIM_DIR, main.FIGURE_DIR):
    os.makedirs(_d, exist_ok=True)
main.init_db()

ITEM = {
    "id": 42, "subject": "数学", "tag": "一元一次方程", "kind": "mistake",
    "analysis": "SECRET_ANALYSIS_SHOULD_NOT_REACH_VERIFIER：移项时忘变号",
    "clean_text": "解方程：$x+2=5$。",
    "orig_path": "", "clean_path": "",
}
GOOD_SOL = {
    "answer": "$x=3$",
    "methods": [{"title": "方法一：移项", "content": "由 $x+2=5$ 得 $x=5-2=3$。"}],
    "notes": "代入检验成立。", "confidence": "high", "self_check": "3+2=5",
}
GOOD_FIG = {
    "kind": "geometry", "title": "等腰三角形三线合一",
    "viewBox": [0, 0, 640, 400],
    "elements": [
        {"type": "point", "id": "A", "x": 320, "y": 60, "label": "A"},
        {"type": "point", "id": "B", "x": 80, "y": 320, "label": "B"},
        {"type": "point", "id": "C", "x": 560, "y": 320, "label": "C"},
        {"type": "point", "id": "D", "x": 320, "y": 320, "label": "D"},
        {"type": "segment", "id": "AB", "a": "A", "b": "B"},
        {"type": "segment", "id": "AC", "a": "A", "b": "C"},
        {"type": "segment", "id": "BC", "a": "B", "b": "C"},
        {"type": "segment", "id": "AD", "a": "A", "b": "D", "dash": True},
    ],
    "constraints": [
        {"type": "equal", "segments": ["AB", "AC"]},
        {"type": "right_angle", "at": "D", "arms": ["A", "B"]},
    ],
}
BAD_FIG = {
    "kind": "geometry", "title": "错误直角",
    "viewBox": [0, 0, 640, 400],
    "elements": [
        {"type": "point", "id": "A", "x": 100, "y": 100, "label": "A"},
        {"type": "point", "id": "B", "x": 300, "y": 300, "label": "B"},
        {"type": "point", "id": "C", "x": 400, "y": 200, "label": "C"},
        {"type": "segment", "id": "AB", "a": "A", "b": "B"},
        {"type": "segment", "id": "AC", "a": "A", "b": "C"},
    ],
    "constraints": [{"type": "right_angle", "at": "A", "arms": ["B", "C"]}],
}
PASS_VER = {
    "verdict": "pass", "independent_answer": "$x=3$", "answer_correct": True,
    "methods_valid": True, "figures_valid": True, "confidence": "high",
    "issues": [], "reason": "代入成立",
}
FAIL_VER = {
    "verdict": "fail", "independent_answer": "$x=3$", "answer_correct": False,
    "methods_valid": False, "figures_valid": False, "confidence": "high",
    "issues": ["移项符号错误，答案应为 x=3"],
    "reason": "候选答案 x=4 代回不成立",
}


class FakeCompletions:
    def __init__(self, gen, ver, vgen=None, vver=None):
        self.queues = {
            "generate": list(gen), "verify": list(ver),
            "variant_generate": list(vgen or []), "variant_verify": list(vver or []),
        }
        self.calls = []

    def create(self, **kwargs):
        sys_msg = kwargs["messages"][0]["content"]
        user_msg = kwargs["messages"][1]["content"]
        if isinstance(user_msg, str):
            user_text = user_msg
        elif isinstance(user_msg, list):
            user_text = "\n".join(str(x.get("text") or "") for x in user_msg if isinstance(x, dict))
        else:
            user_text = json.dumps(user_msg, ensure_ascii=False)
        if sys_msg.startswith(main.SOLUTION_VERIFY_PROMPT):
            kind = "verify"
        elif sys_msg.startswith(main.SOLUTION_PROMPT):
            kind = "generate"
        elif sys_msg.startswith(main.VARIANT_VERIFY_PROMPT):
            kind = "variant_verify"
        elif sys_msg.startswith(main.VARIANT_PROMPT):
            kind = "variant_generate"
        else:
            raise AssertionError("unexpected system prompt")
        queue = self.queues[kind]
        self.calls.append({"kind": kind, "user": user_text, "temperature": kwargs.get("temperature")})
        if not queue:
            raise AssertionError(f"unexpected {kind} call")
        item = queue.pop(0)
        content = item if isinstance(item, str) else json.dumps(item, ensure_ascii=False)
        return types.SimpleNamespace(
            choices=[types.SimpleNamespace(message=types.SimpleNamespace(content=content),
                                           finish_reason="stop")],
            usage=None,
        )


def setup(gen, ver, vgen=None, vver=None):
    fake = FakeCompletions(gen, ver, vgen, vver)
    main._client = lambda: types.SimpleNamespace(
        chat=types.SimpleNamespace(completions=fake))
    return fake


def test_pass():
    fake = setup([GOOD_SOL], [PASS_VER])
    out = main.call_solution(dict(ITEM), uid=1)
    assert out["version"] == main.SOLUTION_VERSION == 5
    assert out["verified"] is True and out["answer"] == "$x=3$"
    assert out["verification"]["confidence"] == "high"
    assert main._solution_usable(out)
    assert [c["kind"] for c in fake.calls] == ["generate", "verify"]
    assert "SECRET_ANALYSIS_SHOULD_NOT_REACH_VERIFIER" not in fake.calls[1]["user"]
    assert "SECRET_ANALYSIS_SHOULD_NOT_REACH_VERIFIER" in fake.calls[0]["user"]
    assert '"has_figures": false' in fake.calls[1]["user"]
    print("PASS test_pass")


def test_repair_then_pass():
    bad = dict(GOOD_SOL, answer="$x=4$")
    fake = setup([bad, GOOD_SOL], [FAIL_VER, PASS_VER])
    out = main.call_solution(dict(ITEM), uid=1)
    assert out["answer"] == "$x=3$" and out["verified"] is True
    assert [c["kind"] for c in fake.calls] == ["generate", "verify", "generate", "verify"]
    assert "移项符号错误" in fake.calls[2]["user"]
    print("PASS test_repair_then_pass")


def test_disagreement_needs_review():
    item = {
        "id": 43, "subject": "物理", "tag": "大气散射", "kind": "mistake",
        "analysis": "", "clean_text": "请用一句话说明为什么天空看起来是蓝色的。",
        "orig_path": "", "clean_path": "",
    }
    sol1 = {"answer": "太阳光中的蓝光更容易被空气分子散射。",
            "methods": [{"title": "方法一", "content": "蓝光波长短，更容易发生散射。"}],
            "notes": "", "confidence": "medium", "self_check": "与瑞利散射一致"}
    sol2 = dict(sol1, answer="太阳光进入大气后，波长较短的蓝光更容易被散射。")
    bad1 = dict(sol1, answer="因为海水反射蓝色的光。")
    bad2 = dict(sol2, answer="因为空气本身是蓝色的。")
    fake = setup([bad1, bad2], [FAIL_VER, FAIL_VER])
    out = main.call_solution(dict(item), uid=1)
    assert out["version"] == 5
    assert out["verified"] is False and out.get("review_status") == "needs_review"
    assert out["answer"] == "因为空气本身是蓝色的。"
    assert out["verification"].get("status") == "needs_review"
    assert out["verification"].get("issues")
    assert main._solution_usable(out) is True
    assert [c["kind"] for c in fake.calls] == ["generate", "verify", "generate", "verify"]
    print("PASS test_disagreement_needs_review")


def test_low_confidence_needs_review_and_malformed_rejected():
    old = main.AI_SOLUTION_REPAIR_ATTEMPTS
    main.AI_SOLUTION_REPAIR_ATTEMPTS = 0
    try:
        low = dict(PASS_VER, confidence="low")
        setup([GOOD_SOL], [low])
        out = main.call_solution(dict(ITEM), uid=1)
        assert out["verified"] is False and out.get("review_status") == "needs_review"
        assert out["review_status"] != "verified" and main._solution_usable(out)
        assert out["verification"].get("status") == "needs_review"
        missing = dict(PASS_VER)
        missing.pop("answer_correct")
        setup([GOOD_SOL], [missing])
        try:
            main.call_solution(dict(ITEM), uid=1)
        except RuntimeError:
            pass
        else:
            raise AssertionError("missing answer_correct must be rejected/hidden")
    finally:
        main.AI_SOLUTION_REPAIR_ATTEMPTS = old
    print("PASS test_low_confidence_needs_review_and_malformed_rejected")


def test_review_status_parse_figures_and_export():
    # Legacy v5 verified without review_status remains verified; needs_review is usable; rejected is not.
    v = main.parse_solution_json(dict(GOOD_SOL, version=5, verified=True,
                                      verification={"verdict": "pass", "confidence": "high",
                                                    "figures_valid": True}))
    assert v["review_status"] == "verified" and main._solution_usable(v)
    nr = main.parse_solution_json({
        "version": 5, "answer": "$x=3$", "methods": [{"title": "方法一", "content": "移项得 x=3"}],
        "verified": False, "review_status": "needs_review",
        "verification": {"status": "needs_review", "verdict": "fail", "confidence": "low",
                         "issues": ["复核置信度低"], "reason": "存在分歧"},
    })
    assert nr and nr["review_status"] == "needs_review" and main._solution_usable(nr)
    assert nr["verification"]["status"] == "needs_review"
    rj = main.parse_solution_json({"version": 5, "answer": "$x=3$", "methods": [],
                                   "review_status": "rejected"})
    assert rj and not main._solution_usable(rj)

    # Validator disagreement with figure + failed figure review -> needs_review, figures stripped.
    old = main.AI_SOLUTION_REPAIR_ATTEMPTS
    main.AI_SOLUTION_REPAIR_ATTEMPTS = 0
    try:
        sol = dict(GOOD_SOL)
        sol["methods"] = [dict(GOOD_SOL["methods"][0], figure=GOOD_FIG)]
        fig_fail = dict(PASS_VER, verdict="fail", figures_valid=False,
                        issues=["解题图标注错误"])
        setup([sol], [fig_fail])
        out = main.call_solution(dict(ITEM), uid=1)
        assert out["review_status"] == "needs_review" and out["verified"] is False
        assert "figure" not in out and all("figure" not in m for m in out["methods"])
        assert main._solution_usable(out)
    finally:
        main.AI_SOLUTION_REPAIR_ATTEMPTS = old

    # Export HTML includes the needs_review status and localized warning labels.
    old_static = main.STATIC_DIR
    try:
        main.STATIC_DIR = str(ROOT / "static")
        item = {"id": 1, "subject": "数学", "tag": "一元一次方程", "kind": "mistake",
                "clean_text": "解方程：$x+2=5$。", "created_at": "2026-01-02 10:00:00",
                "orig_path": "", "clean_path": "", "analysis": "",
                "solution": nr}
        html_doc = main.build_export_html([item], with_answer_page=True)
        assert '"review_status": "needs_review"' in html_doc
        assert "review_needs_review_title" in html_doc
        assert "review_needs_review_note" in html_doc
        item_rej = dict(item, solution=rj)
        html_rej = main.build_export_html([item_rej], with_answer_page=True)
        assert '"review_status": "rejected"' not in html_rej
        # Confirm renderer contains warning insertion + conditional disclaimer.
        render_js = open(ROOT / "static" / "export_render.js", encoding="utf-8").read()
        assert "review-warning" in render_js and "review_needs_review_disclaimer" in render_js
    finally:
        main.STATIC_DIR = old_static
    print("PASS test_review_status_parse_figures_and_export")


def test_figure_pass_and_verifier_sees_figure():
    sol = dict(GOOD_SOL)
    sol["methods"] = [dict(GOOD_SOL["methods"][0], figure=GOOD_FIG)]
    fake = setup([sol], [PASS_VER])
    out = main.call_solution(dict(ITEM), uid=1)
    assert out["verified"] is True and "figure" in out["methods"][0]
    assert '"figures"' in fake.calls[1]["user"] and "等腰三角形三线合一" in fake.calls[1]["user"]
    assert main._figure_spec_errors(GOOD_FIG) == []
    # 模型偶尔会把字段写成 list/嵌套数组：校验器必须返回错误，不能抛 TypeError
    malformed = [
        {"kind": "geometry", "elements": [{"type": "point", "id": "A", "x": 1, "y": 2},
                                          {"type": "segment", "id": "s", "a": ["A"], "b": "A"}]},
        {"kind": "geometry", "elements": [{"type": "point", "id": "A", "x": 1, "y": 2},
                                          {"type": "polygon", "id": "p", "points": [["A"], "A", "A"]}]},
        {"kind": "geometry", "elements": [{"type": "point", "id": "A", "x": 1, "y": 2},
                                          {"type": "point", "id": "B", "x": 2, "y": 2},
                                          {"type": "point", "id": "C", "x": 3, "y": 2}],
         "constraints": [{"type": "right_angle", "at": ["A"], "arms": [["B"], "C"]}]},
    ]
    for bad in malformed:
        errs = main._figure_spec_errors(bad)
        assert errs, bad
    print("PASS test_figure_pass_and_verifier_sees_figure")


def test_bad_figure_rejected_even_if_verifier_says_pass():
    sol = dict(GOOD_SOL)
    sol["methods"] = [dict(GOOD_SOL["methods"][0], figure=BAD_FIG)]
    assert main._figure_spec_errors(BAD_FIG), "bad figure must fail deterministic validation"
    fake = setup([sol, sol], [PASS_VER, PASS_VER])
    try:
        main.call_solution(dict(ITEM), uid=1)
    except RuntimeError as e:
        assert "未通过独立复核" in str(e)
    else:
        raise AssertionError("bad figure must be blocked even when verifier misses it")
    assert [c["kind"] for c in fake.calls] == ["generate", "verify", "generate", "verify"]
    assert "几何校验" in fake.calls[2]["user"]
    print("PASS test_bad_figure_rejected_even_if_verifier_says_pass")


def test_verifier_figure_rejection_triggers_repair():
    sol_bad = dict(GOOD_SOL)
    sol_bad["methods"] = [dict(GOOD_SOL["methods"][0], figure=GOOD_FIG)]
    sol_ok = dict(GOOD_SOL)
    sol_ok["methods"] = [dict(GOOD_SOL["methods"][0], figure=GOOD_FIG)]
    fig_fail = dict(PASS_VER, figures_valid=False,
                    issues=["解题图字母标错：D 点应为垂足"], verdict="fail")
    fake = setup([sol_bad, sol_ok], [fig_fail, PASS_VER])
    out = main.call_solution(dict(ITEM), uid=1)
    assert out["verified"] is True
    assert [c["kind"] for c in fake.calls] == ["generate", "verify", "generate", "verify"]
    assert "解题图字母标错" in fake.calls[2]["user"]
    # 有图但复核忘填 figures_valid，也必须拒绝（不能默认放行）
    old = main.AI_SOLUTION_REPAIR_ATTEMPTS
    main.AI_SOLUTION_REPAIR_ATTEMPTS = 0
    try:
        no_flag = dict(PASS_VER)
        no_flag.pop("figures_valid")
        setup([sol_bad], [no_flag])
        try:
            main.call_solution(dict(ITEM), uid=1)
        except RuntimeError:
            pass
        else:
            raise AssertionError("figure without figures_valid=true must be blocked")
    finally:
        main.AI_SOLUTION_REPAIR_ATTEMPTS = old
    print("PASS test_verifier_figure_rejection_triggers_repair")


def test_variant_gate():
    vgen = {"variant_question": "变式题：已知 $x+2=5$，求 $x$。",
            "variant_analysis": "移项得 $x=3$。"}
    fake = setup([], [], vgen=[vgen], vver=[PASS_VER])
    out = main.call_variant(dict(ITEM), uid=1)
    assert out["verified"] is True and out["variant_question"].startswith("变式题")
    assert [c["kind"] for c in fake.calls] == ["variant_generate", "variant_verify"]
    # 不通过且修正后仍不通过 → 抛错
    bad1 = {"variant_question": "错题A", "variant_analysis": "错误解析"}
    bad2 = {"variant_question": "错题B", "variant_analysis": "仍然错误"}
    setup([], [], vgen=[bad1, bad2], vver=[FAIL_VER, FAIL_VER])
    try:
        main.call_variant(dict(ITEM), uid=1)
    except RuntimeError as e:
        assert "未通过独立复核" in str(e)
    else:
        raise AssertionError("unverified variant must not be returned")
    print("PASS test_variant_gate")


def test_legacy_cache_rejected_and_parse():
    legacy = main.parse_solution_json({"version": 3, "answer": "$x=3$", "methods": [],
                                       "verified": True})
    assert legacy is not None and not main._solution_usable(legacy)
    v4 = main.parse_solution_json(dict(GOOD_SOL, version=4, verified=True,
                                       verification={"verdict": "pass", "confidence": "high",
                                                     "figures_valid": True}))
    assert v4 is not None and not main._solution_usable(v4)
    verified = main.parse_solution_json(dict(GOOD_SOL, version=5, verified=True,
                                             verification={"verdict": "pass", "confidence": "high",
                                                           "figures_valid": True}))
    assert main._solution_usable(verified)
    fenced = '```json\n{"verdict":"pass","answer_correct":"true","methods_valid":1,"figures_valid":1,"confidence":"medium","issues":[]}\n```'
    v = main._parse_verification_json(fenced)
    assert v and v["answer_correct"] is True and v["methods_valid"] is True and v["figures_valid"] is True
    assert main._verification_passed(v)
    assert not main._verification_passed(dict(v, issues=["仍有疑点"]))
    print("PASS test_legacy_cache_rejected_and_parse")


def test_deterministic_unit_and_chem_gate():
    """Deterministic unit/chem checks must block bad answers even if verifier says pass."""
    old_attempts = main.AI_SOLUTION_REPAIR_ATTEMPTS
    main.AI_SOLUTION_REPAIR_ATTEMPTS = 0
    try:
        unit_item = {
            "id": 77, "subject": "物理", "tag": "体积", "kind": "mistake",
            "analysis": "", "clean_text": "一个长方体的长、宽、高分别是 5 cm、4 cm、3 cm，求它的体积。",
            "orig_path": "", "clean_path": "",
        }
        wrong_unit = dict(GOOD_SOL, answer="$60\\ \\text{cm}$")
        setup([wrong_unit], [PASS_VER])
        try:
            main.call_solution(dict(unit_item), uid=1)
        except RuntimeError as e:
            assert "单位量纲" in str(e), str(e)
        else:
            raise AssertionError("wrong unit answer must be blocked even when verifier passes")
        right_unit = dict(GOOD_SOL, answer="$60\\ \\text{cm}^3$")
        setup([right_unit], [PASS_VER])
        out = main.call_solution(dict(unit_item), uid=1)
        assert out["verified"] is True and out["version"] == 5

        chem_item = {
            "id": 78, "subject": "化学", "tag": "配平", "kind": "mistake",
            "analysis": "", "clean_text": "配平化学方程式：$\\text{CH}_4+\\text{O}_2 \\rightarrow \\text{CO}_2+\\text{H}_2O$。",
            "orig_path": "", "clean_path": "",
        }
        wrong_chem = dict(GOOD_SOL, answer="CH4+O2=CO2+H2O")
        setup([wrong_chem], [PASS_VER])
        try:
            main.call_solution(dict(chem_item), uid=1)
        except RuntimeError as e:
            assert "化学方程式" in str(e), str(e)
        else:
            raise AssertionError("unbalanced equation must be blocked even when verifier passes")
        right_chem = dict(GOOD_SOL, answer="$\\text{CH}_4+2\\text{O}_2\\xrightarrow{\\text{点燃}}\\text{CO}_2+2\\text{H}_2\\text{O}$")
        setup([right_chem], [PASS_VER])
        out = main.call_solution(dict(chem_item), uid=1)
        assert out["verified"] is True and out["version"] == 5
    finally:
        main.AI_SOLUTION_REPAIR_ATTEMPTS = old_attempts
    print("PASS test_deterministic_unit_and_chem_gate")


def test_cas_and_figure_verify_parsers():
    cas_ok = main._cas_verify_equation("解方程：$2x+5=13$。", "$x=4$")
    cas_bad = main._cas_verify_equation("解方程：$2x+5=13$。", "$x=5$")
    cas_quad = main._cas_verify_equation("解方程：$x^2-5x+6=0$。", "$x_1=2,\\ x_2=3$")
    cas_quad_bad = main._cas_verify_equation("解方程：$x^2-5x+6=0$。", "$x=2$")
    cas_fraction = main._cas_verify_equation("解方程：$\\frac{x}{2}+1=3$。", "$x=4$")
    cas_unsafe = main._cas_verify_equation('解方程：__import__("os").system("x")=1', "x=1")
    assert cas_ok and cas_ok["status"] == "ok"
    assert cas_bad and cas_bad["status"] == "mismatch"
    assert cas_quad and cas_quad["status"] == "ok"
    assert cas_quad_bad and cas_quad_bad["status"] == "mismatch"
    assert cas_fraction and cas_fraction["status"] == "ok"
    assert cas_unsafe is None

    fenced = '```json\n{"verdict":"pass","figures_valid":true,"confidence":"high","issues":[],"reason":"一致"}\n```'
    fv = main._parse_figure_verify_json(fenced)
    assert fv and main._figure_verification_passed(fv)
    assert not main._figure_verification_passed(dict(fv, confidence="low"))
    assert not main._figure_verification_passed(dict(fv, figures_valid=False))
    assert not main._figure_verification_passed(dict(fv, issues=["标错"]))
    bad = main._parse_figure_verify_json('{"verdict":"fail","figures_valid":false,"confidence":"high","issues":["混入红笔"]}')
    assert bad and bad["verdict"] == "fail" and bad["issues"] == ["混入红笔"]
    print("PASS test_cas_and_figure_verify_parsers")


def test_review_scheduler():
    from datetime import datetime, timedelta
    now = datetime(2026, 1, 1, 12, 0, 0)
    row = {"review_stage": 0, "review_stability": 0, "review_difficulty": 0,
           "review_reps": 0, "review_lapses": 0, "review_last_at": "", "variant_done_at": ""}
    first = main._schedule_review_state(row, "right", now=now)
    assert first["stage"] == 1 and first["interval_days"] == 3
    assert first["stability"] >= 2.5 and first["due_date"] == "2026-01-04"
    row2 = dict(row, review_stage=first["stage"], review_stability=first["stability"],
                review_difficulty=first["difficulty"], review_reps=first["reps"],
                review_lapses=first["lapses"], review_last_at=first["reviewed_at"],
                variant_done_at=first["reviewed_at"])
    second = main._schedule_review_state(row2, "right", now=now + timedelta(days=3))
    assert second["interval_days"] > first["interval_days"]
    assert second["difficulty"] < first["difficulty"]
    wrong = main._schedule_review_state(row2, "wrong", now=now + timedelta(days=3))
    assert wrong["stage"] == 0 and wrong["interval_days"] == 1
    assert wrong["stability"] < first["stability"]
    assert wrong["difficulty"] > first["difficulty"]
    legacy = {"review_stage": 2, "review_stability": 0, "review_difficulty": 0,
              "review_reps": 0, "review_lapses": 0, "review_last_at": ""}
    migrated = main._schedule_review_state(legacy, "right", now=now)
    assert migrated["interval_days"] > 3
    high = main._schedule_review_state(row, "right", now=now, confidence="high")
    low = main._schedule_review_state(row, "right", now=now, confidence="low")
    assert low["stability"] < high["stability"] and low["interval_days"] <= high["interval_days"]
    assert low["difficulty"] > high["difficulty"]
    print("PASS test_review_scheduler")


def test_store_verify_hook():
    old_url, old_secret = main.STORE_VERIFY_URL, main.STORE_VERIFY_SECRET
    old_open = main.urllib.request.urlopen
    main.STORE_VERIFY_URL = "https://verify.example/purchase"
    main.STORE_VERIFY_SECRET = "s3cret"
    class _Resp:
        def __init__(self, body): self.body = body
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self, n=-1): return self.body
    try:
        main.urllib.request.urlopen = lambda req, timeout=8: _Resp(b'{"valid": true}')
        assert main._verify_store_purchase_external(1, "u", "gcl_pro_monthly", "subscription", "tok") is True
        main.urllib.request.urlopen = lambda req, timeout=8: _Resp(b'{"valid": false}')
        assert main._verify_store_purchase_external(1, "u", "gcl_pro_monthly", "subscription", "tok") is False
        def boom(req, timeout=8): raise RuntimeError("down")
        main.urllib.request.urlopen = boom
        assert main._verify_store_purchase_external(1, "u", "gcl_pro_monthly", "subscription", "tok") is False
        main.STORE_VERIFY_URL = ""
        assert main._verify_store_purchase_external(1, "u", "gcl_pro_monthly", "subscription", "tok") is None
    finally:
        main.STORE_VERIFY_URL, main.STORE_VERIFY_SECRET = old_url, old_secret
        main.urllib.request.urlopen = old_open
    print("PASS test_store_verify_hook")


if __name__ == "__main__":
    test_pass()
    test_repair_then_pass()
    test_disagreement_needs_review()
    test_low_confidence_needs_review_and_malformed_rejected()
    test_review_status_parse_figures_and_export()
    test_figure_pass_and_verifier_sees_figure()
    test_bad_figure_rejected_even_if_verifier_says_pass()
    test_verifier_figure_rejection_triggers_repair()
    test_variant_gate()
    test_legacy_cache_rejected_and_parse()
    test_deterministic_unit_and_chem_gate()
    test_cas_and_figure_verify_parsers()
    test_review_scheduler()
    test_store_verify_hook()
    print("ALL AI QUALITY TESTS PASSED")
