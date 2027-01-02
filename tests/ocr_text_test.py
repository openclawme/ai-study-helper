#!/usr/bin/env python3
"""Tests for editable OCR text + re-analysis endpoint and helper."""
import os
import shutil
import sys
from contextlib import closing
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
ART = Path(__file__).resolve().parent / ".artifacts" / "ocr_text_test"
shutil.rmtree(ART, ignore_errors=True)
ART.mkdir(parents=True, exist_ok=True)
os.environ["DEEPSEEK_API_KEY"] = "sk-local-unit-test"
sys.path.insert(0, str(ROOT))
import main  # noqa: E402
from fastapi import HTTPException  # noqa: E402

main.DB_PATH = str(ART / "ocr.db")
main.FIGURE_DIR = str(ART / "figure")
os.makedirs(main.FIGURE_DIR, exist_ok=True)
main.init_db()
now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
checks = 0


def check(name, cond, detail=None):
    global checks
    if not cond:
        raise AssertionError(f"{name}: {detail}")
    checks += 1
    print("ok", name)


def mk_user(name):
    with closing(main.get_conn()) as conn, conn:
        return int(conn.execute(
            "INSERT INTO users(username,pw_hash,created_at,plan,quota_period,"
            " free_q_used,free_chat_used,free_anim_used,boost_q,boost_chat,boost_anim)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (name, "x", now, "free", main._quota_period(), 0, 0, 0, 0, 0, 0)).lastrowid)


def mk_mistake(uid, text="旧题干 $x+1=2$", graded=0, tag="数学-旧考点"):
    with closing(main.get_conn()) as conn, conn:
        mid = int(conn.execute(
            "INSERT INTO mistakes(subject,tag,title,clean_text,analysis,kind,source,"
            " user_id,ai_status,created_at,graded,solution_json,variant_q,variant_a,"
            " variant_verified,variant_result,variant_done_at,figure_json)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            ("数学", tag, "旧标题", text, "旧分析：移项错", "mistake", "照片",
             uid, "ok", now, graded, '{"answer":"1"}', "旧变式", "旧变式解析",
             1, "right", now, '{"status":"ok","has_figure":true,"figures":[]}')).lastrowid)
    return mid


uid = mk_user("ocr_u1")
other_uid = mk_user("ocr_u2")
mid1 = mk_mistake(uid)
mid2 = mk_mistake(uid)
mid3 = mk_mistake(uid, graded=1)
# figure file that should be cleaned when text is edited
fig_file = Path(main.FIGURE_DIR) / f"figure_{mid1}_0.png"
fig_file.write_bytes(b"png")

tok = main._uid.set(uid)
old_quota = main.QUOTA_ENFORCED
main.QUOTA_ENFORCED = False
old_call = main.call_text_reanalyze
calls = []


def fake_ok(clean_text, old_tag="", old_analysis="", kind="mistake", subject="数学", uid=None):
    calls.append({"clean_text": clean_text, "old_tag": old_tag, "old_analysis": old_analysis,
                  "kind": kind, "subject": subject, "uid": uid})
    return {"_status": "ok", "tag": "数学-新考点", "analysis": "新分析：按校正题干整理。"}


main.call_text_reanalyze = fake_ok
try:
    # 1) input validation
    for bad_name, bad_text in (("empty", "   "), ("too_long", "x" * 10001)):
        try:
            main.update_ocr_text(mid1, main.OcrTextReq(clean_text=bad_text, reanalyze=False))
            check(f"reject {bad_name}", False)
        except HTTPException as ex:
            check(f"reject {bad_name} text", ex.status_code == 400, ex.detail)
    try:
        main.update_ocr_text(999999, main.OcrTextReq(clean_text="x", reanalyze=False))
        check("missing mistake rejected", False)
    except HTTPException as ex:
        check("missing mistake 404", ex.status_code == 404, ex.detail)

    # 2) save-only: trims/updates text + title, keeps tag/analysis, clears stale caches/files
    resp = main.update_ocr_text(mid1, main.OcrTextReq(clean_text="  新题干 $x=1$  \r\n", reanalyze=False))
    check("save-only response",
          resp.get("ok") and resp.get("reanalyzed") is False
          and resp["item"]["clean_text"] == "新题干 $x=1$"
          and resp["item"]["tag"] == "数学-旧考点"
          and resp["item"]["analysis"] == "旧分析：移项错"
          and "新题干" in resp["item"]["title"], resp["item"])
    with closing(main.get_conn()) as conn:
        row = dict(conn.execute("SELECT * FROM mistakes WHERE id=?", (mid1,)).fetchone())
    check("save-only clears derived caches",
          row["solution_json"] == "" and row["variant_q"] == "" and row["variant_a"] == ""
          and int(row["variant_verified"] or 0) == 0 and row["variant_result"] == ""
          and row["variant_done_at"] == "" and row["figure_json"] == "", row)
    check("save-only response hides cleared caches",
          resp["item"]["solution"] is None and resp["item"]["variant_q"] == ""
          and resp["item"]["figure"] is None, resp["item"])
    check("save-only removes figure files", not fig_file.exists(), fig_file)
    check("save-only does not call AI", len(calls) == 0, calls)

    # 3) graded: save-only allowed, reanalyze rejected (can't infer handwriting from text)
    rg = main.update_ocr_text(mid3, main.OcrTextReq(clean_text="批改校正题干", reanalyze=False))
    check("graded save-only keeps grading analysis",
          rg["item"]["clean_text"] == "批改校正题干" and rg["item"]["analysis"] == "旧分析：移项错", rg["item"])
    try:
        main.update_ocr_text(mid3, main.OcrTextReq(clean_text="批改校正题干", reanalyze=True))
        check("graded reanalyze rejected", False)
    except HTTPException as ex:
        check("graded reanalyze 400", ex.status_code == 400, ex.detail)

    # 4) reanalyze success updates tag/subject/analysis and calls helper with old context
    r2 = main.update_ocr_text(mid2, main.OcrTextReq(clean_text="校正后：解方程 $2x=6$", reanalyze=True))
    check("reanalyze response",
          r2.get("ok") and r2.get("reanalyzed") is True
          and r2["item"]["tag"] == "数学-新考点"
          and r2["item"]["analysis"] == "新分析：按校正题干整理。"
          and r2["item"]["subject"] == "数学"
          and r2["item"]["clean_text"] == "校正后：解方程 $2x=6$"
          and r2["item"]["solution"] is None and r2["item"]["variant_q"] == "", r2["item"])
    check("reanalyze helper gets corrected text + old context",
          len(calls) == 1 and calls[0]["clean_text"] == "校正后：解方程 $2x=6$"
          and calls[0]["old_tag"] == "数学-旧考点" and calls[0]["old_analysis"] == "旧分析：移项错"
          and calls[0]["kind"] == "mistake" and calls[0]["subject"] == "数学"
          and calls[0]["uid"] == uid, calls)

    # tag prefix changes subject automatically
    main.call_text_reanalyze = lambda **kw: {"_status": "ok", "tag": "物理-浮力",
                                              "analysis": "浮力分析"}
    mid4 = mk_mistake(uid)
    r4 = main.update_ocr_text(mid4, main.OcrTextReq(clean_text="物理题干", reanalyze=True))
    check("reanalyze subject derived from new tag",
          r4["item"]["subject"] == "物理" and r4["item"]["tag"] == "物理-浮力", r4["item"])

    # 5) failure / error status refunds quota and leaves text untouched
    main.QUOTA_ENFORCED = True
    with closing(main.get_conn()) as conn, conn:
        conn.execute("UPDATE users SET free_q_used=0 WHERE id=?", (uid,))
    main.call_text_reanalyze = lambda **kw: (_ for _ in ()).throw(RuntimeError("boom"))
    try:
        main.update_ocr_text(mid2, main.OcrTextReq(clean_text="不应保存", reanalyze=True))
        check("reanalyze exception raises", False)
    except HTTPException as ex:
        check("reanalyze exception 502", ex.status_code == 502, ex.detail)
    with closing(main.get_conn()) as conn:
        used = int(conn.execute("SELECT free_q_used FROM users WHERE id=?", (uid,)).fetchone()[0])
        kept = conn.execute("SELECT clean_text FROM mistakes WHERE id=?", (mid2,)).fetchone()[0]
    check("failed reanalyze refunds quota and keeps old text",
          used == 0 and kept == "校正后：解方程 $2x=6$", (used, kept))

    main.call_text_reanalyze = lambda **kw: {"_status": "error:timeout"}
    try:
        main.update_ocr_text(mid2, main.OcrTextReq(clean_text="不应保存2", reanalyze=True))
        check("reanalyze error status raises", False)
    except HTTPException as ex:
        check("reanalyze error status 502", ex.status_code == 502, ex.detail)
    with closing(main.get_conn()) as conn:
        used = int(conn.execute("SELECT free_q_used FROM users WHERE id=?", (uid,)).fetchone()[0])
        kept = conn.execute("SELECT clean_text FROM mistakes WHERE id=?", (mid2,)).fetchone()[0]
    check("error status refunds quota and keeps old text", used == 0 and kept == "校正后：解方程 $2x=6$",
          (used, kept))

    # success charges one question quota
    main.call_text_reanalyze = fake_ok
    main.update_ocr_text(mid2, main.OcrTextReq(clean_text="最终校正题干", reanalyze=True))
    with closing(main.get_conn()) as conn:
        used = int(conn.execute("SELECT free_q_used FROM users WHERE id=?", (uid,)).fetchone()[0])
    check("successful reanalyze charges q quota", used == 1, used)

    # quota exhausted -> 402 and no AI call / no change
    with closing(main.get_conn()) as conn, conn:
        conn.execute("UPDATE users SET free_q_used=99999 WHERE id=?", (uid,))
    calls.clear()
    r402 = main.update_ocr_text(mid2, main.OcrTextReq(clean_text="额度耗尽不应保存", reanalyze=True))
    check("quota exhaustion returns 402", getattr(r402, "status_code", None) == 402, r402)
    with closing(main.get_conn()) as conn:
        kept = conn.execute("SELECT clean_text FROM mistakes WHERE id=?", (mid2,)).fetchone()[0]
    check("quota exhaustion does not call AI or modify text",
          len(calls) == 0 and kept == "最终校正题干", (calls, kept))

    # 6) API key missing -> 503 before charging
    with closing(main.get_conn()) as conn, conn:
        conn.execute("UPDATE users SET free_q_used=0 WHERE id=?", (uid,))
    old_key_ready = main.api_key_ready
    main.api_key_ready = lambda: False
    try:
        main.update_ocr_text(mid2, main.OcrTextReq(clean_text="无密钥", reanalyze=True))
        check("missing key raises", False)
    except HTTPException as ex:
        check("missing key 503", ex.status_code == 503, ex.detail)
    main.api_key_ready = old_key_ready
    with closing(main.get_conn()) as conn:
        used = int(conn.execute("SELECT free_q_used FROM users WHERE id=?", (uid,)).fetchone()[0])
    check("missing key does not charge quota", used == 0, used)

    # 7) ownership isolation
    main._uid.set(other_uid)
    try:
        main.update_ocr_text(mid1, main.OcrTextReq(clean_text="别人的题", reanalyze=False))
        check("other user rejected", False)
    except HTTPException as ex:
        check("other user 404", ex.status_code == 404, ex.detail)
    main._uid.set(uid)

    # 8) helper call_text_reanalyze: request shape, parsing, retry, failure
    main.QUOTA_ENFORCED = False
    main.call_text_reanalyze = old_call
    old_create = main._ai_chat_create
    old_sleep = main.time.sleep
    old_retry = main.AI_MAX_RETRY
    old_tick = main._llm_tick
    seen = []

    def fake_create(kind, uid=None, attempt=1, **kwargs):
        seen.append({"kind": kind, "uid": uid, "attempt": attempt, "kwargs": kwargs})
        content = '{"tag":"物理-浮力","analysis":"新分析"}'
        return SimpleNamespace(choices=[SimpleNamespace(
            message=SimpleNamespace(content=content), finish_reason="stop")])

    main._ai_chat_create = fake_create
    main.time.sleep = lambda s: None
    main._llm_tick = lambda kind, uid=None: None
    res = main.call_text_reanalyze("校正后的题干", "旧考点", "旧分析",
                                   kind="classic", subject="物理", uid=uid)
    check("helper parses json and calls wrapper kind=reanalyze",
          res == {"_status": "ok", "tag": "物理-浮力", "analysis": "新分析"}
          and seen and seen[0]["kind"] == "reanalyze" and seen[0]["uid"] == uid
          and seen[0]["attempt"] == 1
          and seen[0]["kwargs"].get("response_format") == {"type": "json_object"}
          and "校正后的题干" in seen[0]["kwargs"]["messages"][1]["content"]
          and "不要更改题型" in seen[0]["kwargs"]["messages"][1]["content"], (res, seen))

    seen.clear()
    bad_calls = {"n": 0}

    def bad_create(kind, uid=None, attempt=1, **kwargs):
        bad_calls["n"] += 1
        return SimpleNamespace(choices=[SimpleNamespace(
            message=SimpleNamespace(content="not json"), finish_reason="stop")])

    main._ai_chat_create = bad_create
    main.AI_MAX_RETRY = 2
    res_bad = main.call_text_reanalyze("题干", "旧", "旧")
    check("helper retries without json mode then fails cleanly",
          res_bad["_status"].startswith("error:") and bad_calls["n"] == 2,
          (res_bad, bad_calls))
    main._ai_chat_create = fake_create
    main.api_key_ready = lambda: False
    res_nokey = main.call_text_reanalyze("题干")
    check("helper returns no_key", res_nokey["_status"] == "no_key", res_nokey)
finally:
    main._uid.reset(tok)
    main.QUOTA_ENFORCED = old_quota
    main.call_text_reanalyze = old_call
    try:
        main._ai_chat_create = old_create
        main.time.sleep = old_sleep
        main.AI_MAX_RETRY = old_retry
        main._llm_tick = old_tick
        main.api_key_ready = old_key_ready
    except Exception:
        pass

print(f"PASS OCR text test ({checks} checks)")
