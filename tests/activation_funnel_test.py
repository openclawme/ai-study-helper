#!/usr/bin/env python3
"""Tests for first-day activation funnel (admin aggregate API)."""
import json
import os
import shutil
import sys
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ART = Path(__file__).resolve().parent / ".artifacts" / "activation_funnel_test"
shutil.rmtree(ART, ignore_errors=True)
ART.mkdir(parents=True, exist_ok=True)
os.environ["DEEPSEEK_API_KEY"] = "sk-local-unit-test"
sys.path.insert(0, str(ROOT))
import main  # noqa: E402

main.DB_PATH = str(ART / "funnel.db")
main.init_db()
now = datetime.now()
base_day = (now - timedelta(days=3)).replace(hour=10, minute=0, second=0, microsecond=0)
day1 = base_day.strftime("%Y-%m-%d")
day2 = (base_day + timedelta(days=1)).strftime("%Y-%m-%d")
checks = 0


def check(name, cond, detail=None):
    global checks
    if not cond:
        raise AssertionError(f"{name}: {detail}")
    checks += 1
    print("ok", name)


def ts(dt):
    return dt.strftime("%Y-%m-%d %H:%M:%S")


def add_user(uid, username, created, guest=0):
    with closing(main.get_conn()) as conn, conn:
        conn.execute(
            "INSERT INTO users (id, username, pw_hash, created_at, is_guest)"
            " VALUES (?,?,?,?,?)", (uid, username, "x", ts(created), guest))


def add_mistake(mid, uid, created, variant_done=""):
    with closing(main.get_conn()) as conn, conn:
        conn.execute(
            "INSERT INTO mistakes (id, user_id, subject, created_at, variant_done_at)"
            " VALUES (?,?,?,?,?)", (mid, uid, "数学", ts(created), ts(variant_done) if variant_done else ""))


def add_chat(uid, mid, role, created):
    with closing(main.get_conn()) as conn, conn:
        conn.execute(
            "INSERT INTO chats (mistake_id, role, content, created_at, user_id)"
            " VALUES (?,?,?,?,?)", (mid, role, "hi", ts(created), uid))


def add_event(uid, mid, etype, created):
    with closing(main.get_conn()) as conn, conn:
        conn.execute(
            "INSERT INTO learning_events (user_id, mistake_id, event_type, created_at, source)"
            " VALUES (?,?,?,?,?)", (uid, mid, etype, ts(created), "test"))


# Day 1 cohort: full activation, upload only, guest with no activity.
u1 = 101
add_user(u1, "alice_secret_name", base_day)
add_mistake(1001, u1, base_day + timedelta(hours=1))
add_chat(u1, 1001, "user", base_day + timedelta(hours=2))
add_event(u1, 1001, "review_right", base_day + timedelta(hours=5))

u2 = 102
add_user(u2, "bob_secret_name", base_day + timedelta(minutes=20))
add_mistake(1002, u2, base_day + timedelta(hours=1, minutes=20))
add_chat(u2, 1002, "user", base_day + timedelta(hours=30))
add_mistake(1003, u2, base_day + timedelta(hours=1, minutes=30),
            variant_done=base_day + timedelta(hours=28))  # legacy fallback, outside 24h

u3 = 103
add_user(u3, "guest_secret_name", base_day + timedelta(hours=3), guest=1)

# Day 2 cohort: normal review, late upload, guide-event help without chat rows.
u4 = 201
d2 = base_day + timedelta(days=1)
add_user(u4, "carol_secret_name", d2)
add_mistake(2001, u4, d2 + timedelta(hours=1))
add_event(u4, 2001, "review_wrong", d2 + timedelta(hours=10))

u5 = 202
add_user(u5, "dave_secret_name", d2 + timedelta(hours=2))
add_mistake(2002, u5, d2 + timedelta(hours=30))  # outside 24h, ever only

u6 = 203
add_user(u6, "erin_secret_name", d2 + timedelta(hours=1))
add_mistake(2003, u6, d2 + timedelta(hours=2))
add_event(u6, 2003, "guide_message", d2 + timedelta(hours=3))
add_event(u6, 2003, "review_right", d2 + timedelta(hours=6))

# Old user outside the requested window.
add_user(301, "old_secret_name", base_day - timedelta(days=20))

f = main._activation_funnel(days=7)
by_day = {r["day"]: r for r in f["by_day"]}
check("window and shape",
      f["days"] == 7 and f["metric"] == "first_day_activation_24h"
      and f["since"] and isinstance(f["by_day"], list) and isinstance(f["totals"], dict), f)
check("cohort days only include signup window",
      set(by_day) == {day1, day2} and [r["day"] for r in f["by_day"]] == [day2, day1],
      list(by_day))

r1 = by_day[day1]
check("day1 cohort counts",
      r1["cohort"] == 3 and r1["registered"] == 2 and r1["guests"] == 1, r1)
check("day1 24h milestones",
      r1["first_mistake_24h"] == 2 and r1["first_help_24h"] == 1
      and r1["first_review_24h"] == 1, r1)
check("day1 ever milestones include late events and legacy fallback",
      r1["first_mistake_ever"] == 2 and r1["first_help_ever"] == 2
      and r1["first_review_ever"] == 2, r1)
check("day1 rates",
      r1["rates"]["upload_rate"] == 66.7
      and r1["rates"]["help_rate"] == 33.3
      and r1["rates"]["review_rate"] == 33.3
      and r1["rates"]["upload_to_review_rate"] == 50.0, r1["rates"])

r2 = by_day[day2]
check("day2 cohort counts",
      r2["cohort"] == 3 and r2["registered"] == 3 and r2["guests"] == 0, r2)
check("day2 24h milestones (guide event counts as help)",
      r2["first_mistake_24h"] == 2 and r2["first_help_24h"] == 1
      and r2["first_review_24h"] == 2, r2)
check("day2 ever milestones",
      r2["first_mistake_ever"] == 3 and r2["first_help_ever"] == 1
      and r2["first_review_ever"] == 2, r2)
check("day2 rates",
      r2["rates"]["upload_rate"] == 66.7
      and r2["rates"]["review_rate"] == 66.7
      and r2["rates"]["upload_to_review_rate"] == 100.0, r2["rates"])

t = f["totals"]
check("totals aggregation",
      t["cohort"] == 6 and t["registered"] == 5 and t["guests"] == 1
      and t["first_mistake_24h"] == 4 and t["first_help_24h"] == 2
      and t["first_review_24h"] == 3
      and t["first_mistake_ever"] == 5 and t["first_help_ever"] == 3
      and t["first_review_ever"] == 4, t)
check("totals rates",
      t["rates"]["upload_rate"] == 66.7
      and t["rates"]["help_rate"] == 33.3
      and t["rates"]["review_rate"] == 50.0
      and t["rates"]["upload_to_review_rate"] == 75.0, t["rates"])

check("definitions documented",
      "upload_to_review_rate" in f["definitions"] and "cohort" in f["definitions"],
      f["definitions"])
blob = json.dumps(f, ensure_ascii=False)
check("output is aggregate-only and privacy-safe",
      "secret_name" not in blob and "alice" not in blob
      and "username" not in blob and "email" not in blob, blob[:300])
check("malformed timestamps are skipped safely",
      f.get("skipped_malformed") == 0, f.get("skipped_malformed"))

f_short = main._activation_funnel(days=1)
check("short window excludes older cohorts",
      all(r["day"] >= (now - timedelta(days=0)).strftime("%Y-%m-%d")
          for r in f_short["by_day"]), f_short["by_day"])
check("days clamped to 90", main._activation_funnel(days=9999)["days"] == 90)
check("endpoint wrapper returns same shape",
      main.admin_activation_funnel(days=7)["totals"]["cohort"] == 6)

html = (ROOT / "admin.html").read_text(encoding="utf-8")
check("admin page wired to funnel API",
      "/api/admin/activation-funnel" in html and "renderFunnel" in html
      and 'id="funnel"' in html)

# Empty dataset produces zero rates rather than division errors.
main.DB_PATH = str(ART / "empty.db")
main.init_db()
f_empty = main._activation_funnel(days=14)
check("empty database safe",
      f_empty["by_day"] == [] and f_empty["totals"]["cohort"] == 0
      and f_empty["totals"]["rates"]["upload_to_review_rate"] == 0.0, f_empty["totals"])

print(f"PASS activation funnel test ({checks} checks)")
