#!/usr/bin/env python3
"""Offline regression test for the 2026-12-26 review blockers.

Covers maintenance page_path preservation, account deletion cleanup, hard quota
limits, and SVG sanitizer bypasses (no network/production data).
"""
import json
import os
import shutil
import sys
import time
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

OUT = Path(__file__).resolve().parent / ".artifacts" / "security_review_test"
shutil.rmtree(OUT, ignore_errors=True)
STATIC = OUT / "static"
for d in ("origin", "clean", "thumb", "figure", "anim"):
    (STATIC / d).mkdir(parents=True, exist_ok=True)

import main  # noqa: E402

main.DB_PATH = str(OUT / "test.db")
main.STATIC_DIR = str(STATIC)
main.ORIGIN_DIR = str(STATIC / "origin")
main.CLEAN_DIR = str(STATIC / "clean")
main.THUMB_DIR = str(STATIC / "thumb")
main.FIGURE_DIR = str(STATIC / "figure")
main.ANIM_DIR = str(STATIC / "anim")
main.QUOTA_ENFORCED = True
main.init_db()

checks = 0
def check(name, cond, detail=None):
    global checks
    if not cond:
        raise AssertionError(f"{name}: {detail}")
    checks += 1
    print("ok", name)

def touch(rel, old=True):
    p = STATIC / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b"x" * 64)
    if old:
        t = time.time() - 7200
        os.utime(p, (t, t))
    return p

now = time.strftime("%Y-%m-%d %H:%M:%S")
with closing(main.get_conn()) as conn, conn:
    cur = conn.execute(
        "INSERT INTO users(username,pw_hash,email,phone,created_at,plan,quota_period,"
        " free_q_used,free_chat_used,free_anim_used,boost_q,boost_chat,boost_anim)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
        ("reviews_user", "x", "rev@example.com", "+8613800001111", now,
         "free", main._quota_period(), 500, 20, 2, 0, 0, 0))
    uid = int(cur.lastrowid)
    fig = json.dumps({"figures": [
        {"kind": "spec", "box": [0.1, 0.1, 0.5, 0.5],
         "clean_crop": "figure/figure_1_0_1.png"}
    ]}, ensure_ascii=False)
    cur = conn.execute(
        "INSERT INTO mistakes(subject,tag,title,orig_path,clean_path,page_path,"
        " figure_json,clean_text,kind,source,user_id,ai_status,created_at)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
        ("数学", "", "测试", "origin/original_1.jpg", "clean/clean_1.jpg",
         "origin/page_1.jpg", fig, "题干", "mistake", "照片", uid, "ok", now))
    mid = int(cur.lastrowid)
    # key rows for verification code cleanup
    for key, em, ph, ip in [
        ("login:+8613800001111", "", "+8613800001111", "login"),
        ("gbind:%d" % uid, "", "", "guestbind"),
        ("rev@example.com", "rev@example.com", "", "reset"),
    ]:
        conn.execute(
            "INSERT INTO signups(username,email,phone,pw_hash,code_hash,expires_at,sent_at,ip)"
            " VALUES (?,?,?,?,?,?,?,?)",
            (key, em, ph, "", "h", now, now, ip))
    conn.execute(
        "INSERT INTO sms_codes(phone,purpose,created_at,expires_at) VALUES (?,?,?,?)",
        ("+8613800001111", "reset", now, now))

# files for the active mistake + orphan
active = [
    touch("origin/original_%d.jpg" % mid),
    touch("clean/clean_%d.jpg" % mid),
    touch("origin/page_%d.jpg" % mid),
    touch("thumb/thumb_%d.jpg" % mid),
    touch("figure/figure_%d_0_1.png" % mid),
]
orphan = touch("origin/orphan.jpg")
# fix paths if id isn't 1
with closing(main.get_conn()) as conn, conn:
    conn.execute("UPDATE mistakes SET orig_path=?, clean_path=?, page_path=? WHERE id=?",
                 (f"origin/original_{mid}.jpg", f"clean/clean_{mid}.jpg",
                  f"origin/page_{mid}.jpg", mid))

main.maintenance_cleanup()
check("maintenance keeps active page_path",
      (STATIC / f"origin/page_{mid}.jpg").exists(), mid)
check("maintenance keeps original/clean/figure/thumb",
      all(p.exists() for p in active), [str(p) for p in active if not p.exists()])
check("maintenance removes orphan", not orphan.exists())

res = main._delete_own_account(uid, "reviews_user")
check("account delete removes page_path",
      not (STATIC / f"origin/page_{mid}.jpg").exists(), res)
check("account delete removes all mistake media",
      all(not p.exists() for p in active), [str(p) for p in active if p.exists()])
with closing(main.get_conn()) as conn:
    check("account delete removes user and mistake rows",
          conn.execute("SELECT COUNT(*) FROM users WHERE id=?", (uid,)).fetchone()[0] == 0
          and conn.execute("SELECT COUNT(*) FROM mistakes WHERE user_id=?", (uid,)).fetchone()[0] == 0)
    check("account delete clears verification rows",
          conn.execute("SELECT COUNT(*) FROM signups WHERE username LIKE ? OR email=? OR phone=?",
                       ("login:%", "rev@example.com", "+8613800001111")).fetchone()[0] == 0
          and conn.execute("SELECT COUNT(*) FROM sms_codes WHERE phone=?",
                           ("+8613800001111",)).fetchone()[0] == 0)
check("delete reports no file errors", not res.get("file_errors"), res)

# hard quota: exhausted formal account returns None and blocks
with closing(main.get_conn()) as conn, conn:
    cur = conn.execute(
        "INSERT INTO users(username,pw_hash,created_at,plan,quota_period,"
        " free_q_used,free_chat_used,free_anim_used,boost_q,boost_chat,boost_anim)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        ("quota_user", "x", now, "free", main._quota_period(), 500, 20, 2, 0, 0, 0))
    quid = int(cur.lastrowid)
for kind in ("q", "chat", "anim"):
    check(f"exhausted formal quota blocks {kind}", main.quota_take(quid, kind) is None)
with closing(main.get_conn()) as conn, conn:
    conn.execute("UPDATE users SET free_q_used=499 WHERE id=?", (quid,))
r = main.quota_take(quid, "q")
check("quota take returns free receipt", r and r.get("source") == "free", r)
main.quota_refund(quid, r)
with closing(main.get_conn()) as conn:
    used = conn.execute("SELECT free_q_used FROM users WHERE id=?", (quid,)).fetchone()[0]
check("quota refund restores free bucket", used == 499, used)

# SVG sanitizer bypasses from review
for bad in [
    '<svg viewBox="0 0 10 10"><a href=javascript:alert(1)>x</a></svg>',
    '<svg viewBox="0 0 10 10"><a xlink:href=javascript:alert(1)>x</a></svg>',
    '<svg viewBox="0 0 10 10"><rect style=background:url(https://example.com/a) width=5 height=5 /></svg>',
]:
    out = main.sanitize_svg_for_output(bad)
    check("svg sanitizer blocks unquoted bypass",
          "javascript:" not in out.lower() and "example.com" not in out.lower()
          and "<a" not in out.lower(), out)

print(f"PASS security review test ({checks} checks)")
