#!/usr/bin/env python3
"""Backend tests for today's review session summary + complete flow."""
import os
import shutil
import sys
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ART = Path(__file__).resolve().parent / ".artifacts" / "today_review_test"
shutil.rmtree(ART, ignore_errors=True)
ART.mkdir(parents=True, exist_ok=True)
os.environ["DEEPSEEK_API_KEY"] = "sk-local-unit-test"
sys.path.insert(0, str(ROOT))
import main  # noqa: E402

main.DB_PATH = str(ART / "review.db")
main.init_db()
now = datetime.now()
today = now.strftime("%Y-%m-%d")
yday = (now - timedelta(days=1)).strftime("%Y-%m-%d")
tomorrow = (now + timedelta(days=1)).strftime("%Y-%m-%d")
now_s = now.strftime("%Y-%m-%d %H:%M:%S")
checks = 0


def check(name, cond, detail=None):
    global checks
    if not cond:
        raise AssertionError(f"{name}: {detail}")
    checks += 1
    print("ok", name)


with closing(main.get_conn()) as conn, conn:
    uid = int(conn.execute(
        "INSERT INTO users(username,pw_hash,created_at,plan,quota_period,"
        " free_q_used,free_chat_used,free_anim_used,boost_q,boost_chat,boost_anim)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        ("reviewuser", "x", now_s, "free", main._quota_period(), 0, 0, 0, 0, 0, 0)).lastrowid)

    def add_mistake(title, due, deleted=""):
        return int(conn.execute(
            "INSERT INTO mistakes(subject,tag,title,clean_text,analysis,kind,source,"
            " user_id,ai_status,created_at,review_due_at,deleted_at)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            ("数学", "方程", title, f"题干 {title}", "", "mistake", "照片",
             uid, "ok", now_s, due, deleted)).lastrowid)

    m_today = add_mistake("今天到期", today)
    m_overdue = add_mistake("昨天到期", yday)
    m_empty = add_mistake("从未排期", "")
    m_future = add_mistake("明天到期", tomorrow)
    m_deleted = add_mistake("回收站题", today, deleted=now_s)

tok = main._uid.set(uid)
try:
    st = main._review_today_state(main.get_conn(), uid)
    check("initial plan includes due today/overdue/legacy only",
          st["planned"] == 3 and st["remaining"] == 3 and st["completed"] == 0
          and st["skipped"] == 0 and {r["id"] for r in st["items"]} == {m_today, m_overdue, m_empty},
          {"summary": {k: st[k] for k in ("planned", "remaining", "completed", "skipped")},
           "ids": [r["id"] for r in st["items"]]})
    rt = main.review_today()
    check("review/today endpoint payload",
          rt.get("ok") and rt["summary"]["planned"] == 3 and len(rt["items"]) == 3, rt.get("summary"))

    # right: completed today, due moves future
    r1 = main.record_review(m_today, main.ReviewReq(result="right", confidence="high", source="review"))
    check("right schedules future due", r1["item"]["review_due_at"] > today and not r1["item"]["due"], r1)
    st = main._review_today_state(main.get_conn(), uid)
    check("right updates today summary",
          st["planned"] == 3 and st["completed"] == 1 and st["remaining"] == 2
          and st["progress_pct"] == 33, {k: st[k] for k in ("planned", "completed", "remaining", "progress_pct")})

    # wrong: completed today, due tomorrow
    r2 = main.record_review(m_overdue, main.ReviewReq(result="wrong", confidence="low", source="review"))
    check("wrong returns tomorrow due", r2["item"]["review_due_at"][:10] > today, r2["item"]["review_due_at"])
    st = main._review_today_state(main.get_conn(), uid)
    check("wrong updates today summary",
          st["completed"] == 2 and st["remaining"] == 1 and st["progress_pct"] == 67,
          {k: st[k] for k in ("completed", "remaining", "progress_pct")})
    with closing(main.get_conn()) as conn:
        ev = conn.execute(
            "SELECT result, source, confidence FROM learning_events"
            " WHERE mistake_id=? ORDER BY id DESC LIMIT 1", (m_overdue,)).fetchone()
    check("review event records source/result/confidence",
          ev and ev["result"] == "wrong" and ev["source"] == "review" and ev["confidence"] == "low",
          ev and dict(ev))

    # skip: stays due but hidden from today's remaining queue and counted as skipped
    main.record_review(m_empty, main.ReviewReq(result="skip", confidence="high", source="review"))
    st = main._review_today_state(main.get_conn(), uid)
    check("skip counts and removes from today's queue",
          st["skipped"] == 1 and st["completed"] == 2 and st["remaining"] == 0
          and st["planned"] == 3 and st["handled"] == 3 and st["progress_pct"] == 100
          and len(st["items"]) == 0, {k: st[k] for k in ("planned", "completed", "skipped", "remaining", "progress_pct", "item_total")})
    with closing(main.get_conn()) as conn:
        row = conn.execute("SELECT review_due_at FROM mistakes WHERE id=?", (m_empty,)).fetchone()
    check("skip keeps original due date", row["review_due_at"] <= today, row["review_due_at"])

    stats = main.stats()
    check("stats embeds review_today summary",
          stats.get("review_today", {}).get("completed") == 2
          and stats["review_today"].get("skipped") == 1
          and stats["review_today"].get("planned") == 3, stats.get("review_today"))

    done = main.review_today_complete()
    check("complete endpoint stores summary + finished_at",
          done.get("ok") and done["summary"]["finished_at"]
          and done["summary"]["completed"] == 2 and done["summary"]["skipped"] == 1
          and done["summary"]["planned"] == 3, done.get("summary"))
    with closing(main.get_conn()) as conn:
        sess = conn.execute("SELECT * FROM review_sessions WHERE user_id=? AND day=?",
                            (uid, today)).fetchone()
    check("review_sessions row upserted",
          sess and sess["planned"] == 3 and sess["completed"] == 2 and sess["skipped"] == 1
          and bool(sess["finished_at"]), sess and dict(sess))

    # Skip then complete same item later today must count as completed, not skipped.
    m_skip_then_done = None
    with closing(main.get_conn()) as conn, conn:
        m_skip_then_done = int(conn.execute(
            "INSERT INTO mistakes(subject,tag,title,clean_text,analysis,kind,source,"
            " user_id,ai_status,created_at,review_due_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            ("数学", "方程", "跳过后再做", "题干", "", "mistake", "照片",
             uid, "ok", now_s, today)).lastrowid)
    main.record_review(m_skip_then_done, main.ReviewReq(result="skip", confidence="high", source="review"))
    st = main._review_today_state(main.get_conn(), uid)
    check("skipped new item counted",
          st["skipped"] == 2 and st["remaining"] == 0 and st["planned"] == 4, st["skipped"])
    main.record_review(m_skip_then_done, main.ReviewReq(result="right", confidence="high", source="review"))
    st = main._review_today_state(main.get_conn(), uid)
    check("completed overrides same-day skip",
          st["completed"] == 3 and st["skipped"] == 1 and st["planned"] == 4
          and st["remaining"] == 0 and st["progress_pct"] == 100,
          {k: st[k] for k in ("planned", "completed", "skipped", "remaining", "progress_pct")})
finally:
    main._uid.reset(tok)

print(f"PASS today review test ({checks} checks)")
