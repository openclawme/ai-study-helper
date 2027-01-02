#!/usr/bin/env python3
"""Tests for the guide hint escalation state machine + events."""
import os
import shutil
import sys
from contextlib import closing
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ART = Path(__file__).resolve().parent / ".artifacts" / "guide_escalation_test"
shutil.rmtree(ART, ignore_errors=True)
ART.mkdir(parents=True, exist_ok=True)
os.environ["DEEPSEEK_API_KEY"] = "sk-local-unit-test"
sys.path.insert(0, str(ROOT))
import main  # noqa: E402
from fastapi import HTTPException  # noqa: E402

main.DB_PATH = str(ART / "guide.db")
main.init_db()
now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
checks = 0


def check(name, cond, detail=None):
    global checks
    if not cond:
        raise AssertionError(f"{name}: {detail}")
    checks += 1
    print("ok", name)


def mk_user(name, chat_used=0):
    with closing(main.get_conn()) as conn, conn:
        return int(conn.execute(
            "INSERT INTO users(username,pw_hash,created_at,plan,quota_period,"
            " free_q_used,free_chat_used,free_anim_used,boost_q,boost_chat,boost_anim)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (name, "x", now, "free", main._quota_period(), 0, chat_used, 0, 0, 0, 0)).lastrowid)


def mk_mistake(uid, title="引导测试题"):
    with closing(main.get_conn()) as conn, conn:
        return int(conn.execute(
            "INSERT INTO mistakes(subject,tag,title,clean_text,analysis,kind,source,"
            " user_id,ai_status,created_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
            ("数学", "一元一次方程", title, "解方程：$2x+5=13$。", "移项错", "mistake",
             "照片", uid, "ok", now)).lastrowid)


uid = mk_user("guide_u1")
other_uid = mk_user("guide_u2")
mid = mk_mistake(uid)
tok = main._uid.set(uid)
old_quota = main.QUOTA_ENFORCED
main.QUOTA_ENFORCED = False
try:
    # 1) initial state: 0 hints
    st = main.get_guide_state(mid)
    check("initial guide state",
          st["hint_level"] == 0 and st["stage"] == "hint" and not st["offer_worked_example"]
          and not st["offer_variant"] and not st["offer_reveal_solution"]
          and st["offer_more_hint"] is True, st)

    # 2) two guide hints -> worked example offered, events traceable
    main._record_guide_hint_event(mid, uid, "guide", [])
    main._record_guide_hint_event(mid, uid, "guide", [
        {"role": "assistant", "content": "先移项", "mode": "guide"}])
    st = main.get_guide_state(mid)
    check("two hints offer worked example",
          st["hint_level"] == 2 and st["stage"] == "worked_example"
          and st["offer_worked_example"] is True and st["offer_variant"] is False
          and st["offer_reveal_solution"] is False, st)
    with closing(main.get_conn()) as conn:
        evs = [dict(r) for r in conn.execute(
            "SELECT event_type, hint_level, attempt_index, source FROM learning_events"
            " WHERE mistake_id=? AND event_type='guide_message' ORDER BY id", (mid,))]
    check("guide_message events track hint levels",
          len(evs) == 2 and [e["hint_level"] for e in evs] == [1, 2]
          and all(e["source"] == "guide" for e in evs), evs)

    # 3) worked example endpoint calls tutor mode worked_example + records event/chat
    calls = []

    def fake_tutor(it, history, question, mode="full", profile="chat", material=""):
        calls.append({"mode": mode, "q": question})
        return "例题：解方程 2x+3=9。第一步两边减 3 得 2x=6，第二步除以 2 得 x=3。"

    old_tutor = main.call_tutor
    main.call_tutor = fake_tutor
    resp = main.guide_worked_example(mid)
    check("worked example response",
          resp.get("ok") and "例题" in resp["reply"]
          and calls and calls[-1]["mode"] == "worked_example", resp)
    check("worked state advances to variant",
          resp["state"]["worked_example_done"] is True
          and resp["state"]["offer_worked_example"] is False
          and resp["state"]["offer_variant"] is True
          and resp["state"]["offer_reveal_solution"] is False, resp["state"])
    with closing(main.get_conn()) as conn:
        wev = conn.execute(
            "SELECT event_type, hint_level, attempt_index, prompt_version, source, result"
            " FROM learning_events WHERE mistake_id=? AND event_type='guide_worked_example'"
            " ORDER BY id DESC LIMIT 1", (mid,)).fetchone()
        chat = conn.execute(
            "SELECT role, mode, content FROM chats WHERE mistake_id=? AND mode='worked_example'"
            " ORDER BY id DESC LIMIT 1", (mid,)).fetchone()
    check("worked event fields traceable",
          wev and int(wev["hint_level"]) == 2 and wev["source"] == "guide"
          and wev["prompt_version"] == "guide_worked_v1" and wev["result"] == "delivered",
          wev and dict(wev))
    check("worked reply persisted to chat", chat and "例题" in chat["content"], chat and dict(chat))

    # 4) variant endpoint uses call_variant, caches, records event, offers reveal
    v_calls = []

    def fake_variant(it, uid=None):
        v_calls.append(1)
        return {"variant_question": "变式题：解方程 3x+1=10。",
                "variant_analysis": "移项得 3x=9，所以 x=3。"}

    old_variant = main.call_variant
    main.call_variant = fake_variant
    rv = main.guide_variant(mid)
    check("guide variant response",
          rv.get("ok") and rv["variant_q"].startswith("变式题") and len(v_calls) == 1
          and rv["state"]["variant_done"] is True
          and rv["state"]["offer_reveal_solution"] is True, rv)
    rv2 = main.guide_variant(mid)
    check("guide variant cached", rv2.get("cached") is True and len(v_calls) == 1, rv2)
    with closing(main.get_conn()) as conn:
        row = conn.execute("SELECT variant_q, variant_a, variant_verified FROM mistakes WHERE id=?",
                           (mid,)).fetchone()
        vev = conn.execute(
            "SELECT event_type, prompt_version, source FROM learning_events"
            " WHERE mistake_id=? AND event_type='guide_variant' ORDER BY id DESC LIMIT 1",
            (mid,)).fetchone()
    check("variant persisted + event",
          row["variant_q"].startswith("变式题") and int(row["variant_verified"] or 0) == 1
          and vev and vev["prompt_version"] == main.VARIANT_PROMPT_VERSION, row["variant_q"])

    # 5) full chat explanation records 「已看解析」 reveal event
    main._record_guide_hint_event(mid, uid, "full", [
        {"role": "assistant", "content": "提示一", "mode": "guide"},
        {"role": "assistant", "content": "提示二", "mode": "guide"}])
    st = main.get_guide_state(mid)
    check("full explanation marks solution_revealed",
          st["solution_revealed"] is True and st["stage"] == "solution_revealed"
          and bool(st["watched_solution_at"]) and st["offer_reveal_solution"] is False
          and st["offer_more_hint"] is False, st)
    with closing(main.get_conn()) as conn:
        rev = conn.execute(
            "SELECT event_type, result, hint_level, prompt_version, source"
            " FROM learning_events WHERE mistake_id=? AND event_type='guide_reveal_solution'"
            " ORDER BY id DESC LIMIT 1", (mid,)).fetchone()
    check("reveal event fields traceable",
          rev and rev["result"] == "watched" and int(rev["hint_level"]) == 2
          and rev["prompt_version"] == "chat_full_v1" and rev["source"] == "guide",
          rev and dict(rev))

    # 6) explicit stuck/direct request promotes state even at 0 hints
    mid2 = mk_mistake(uid, "明确求助")
    with closing(main.get_conn()) as conn, conn:
        conn.execute("INSERT INTO chats (mistake_id, role, content, created_at, user_id, mode)"
                     " VALUES (?,?,?,?,?,?)", (mid2, "user", "我还是不会，直接告诉我吧", now, uid, "guide"))
    st2 = main.get_guide_state(mid2)
    check("explicit request offers escalation early",
          st2["explicit_request"] is True and st2["offer_worked_example"] is True
          and st2["offer_variant"] is True and st2["offer_reveal_solution"] is True, st2)

    # 7) quota accounting on worked example (success charges, failure refunds)
    main.QUOTA_ENFORCED = True
    with closing(main.get_conn()) as conn, conn:
        conn.execute("UPDATE users SET free_chat_used=0 WHERE id=?", (uid,))
    def fail_tutor(*a, **k):
        raise RuntimeError("boom")
    main.call_tutor = fail_tutor
    try:
        main.guide_worked_example(mid)
        check("worked example failure raises", False)
    except HTTPException as ex:
        check("worked example failure is 502", ex.status_code == 502, ex.detail)
    with closing(main.get_conn()) as conn:
        used = conn.execute("SELECT free_chat_used FROM users WHERE id=?", (uid,)).fetchone()[0]
    check("failed worked example refunds quota", int(used or 0) == 0, used)
    main.call_tutor = fake_tutor
    main.guide_worked_example(mid)
    with closing(main.get_conn()) as conn:
        used2 = conn.execute("SELECT free_chat_used FROM users WHERE id=?", (uid,)).fetchone()[0]
    check("worked example charges chat quota", int(used2 or 0) == 1, used2)

    # 8) other user's mistake rejected
    main._uid.set(other_uid)
    try:
        main.get_guide_state(mid)
        check("other user rejected", False)
    except HTTPException as ex:
        check("other user rejected 404", ex.status_code == 404, ex.detail)
finally:
    main._uid.reset(tok)
    main.QUOTA_ENFORCED = old_quota
    main.call_tutor = old_tutor
    main.call_variant = old_variant

print(f"PASS guide escalation test ({checks} checks)")
