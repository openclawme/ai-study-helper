#!/usr/bin/env python3
"""Seed the isolated test DB with a deterministic UI account and five questions.

Run after tests/api_test_server.py has created the schema (or after integration_test.py).
"""
import hashlib
import os
import sqlite3
from datetime import datetime
from pathlib import Path

TEST_DIR = Path(os.environ.get(
    "GCL_TEST_DIR", Path(__file__).resolve().parent / ".artifacts"
)).resolve()
DB = TEST_DIR / "api.db"
PASSWORD = "TestPass123!"


def main():
    if not DB.exists():
        raise SystemExit(f"test DB not found: {DB}; start api_test_server.py first")
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", PASSWORD.encode(), salt, 120_000)
    pw_hash = f"pbkdf2_sha256$120000${salt.hex()}${digest.hex()}"
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with sqlite3.connect(DB) as conn:
        row = conn.execute("SELECT id FROM users WHERE username='uitest'").fetchone()
        if row:
            uid = row[0]
            conn.execute("UPDATE users SET pw_hash=? WHERE id=?", (pw_hash, uid))
        else:
            cur = conn.execute(
                "INSERT INTO users(username,pw_hash,created_at,email,locale) VALUES(?,?,?,?,?)",
                ("uitest", pw_hash, now, "uitest@example.com", "zh-CN"),
            )
            uid = cur.lastrowid
        conn.execute("DELETE FROM mistakes WHERE user_id=?", (uid,))
        rows = [
            ("数学", "二次函数", "已知抛物线 $y=x^2-2x-3$，求顶点坐标与对称轴。",
             "**错在哪**：配方时把 $-3$ 直接并进了完全平方。", "mistake", 0, "2026-12-06 21:40:00"),
            ("数学", "几何证明", "如图，在三角形 $ABC$ 中，$AB=AC$，求证 $AD\\perp BC$。",
             "**好在哪**：等腰三角形三线合一。", "classic", 0, "2026-12-06 19:10:00"),
            ("语文", "文言文阅读", "解释「先帝不以臣卑鄙」中「卑鄙」的古义。",
             "**错在哪**：古义指身份低微。", "mistake", 0, "2026-12-05 18:20:00"),
            ("英语", "完形填空", "The teacher asked us to ___ the text aloud.",
             "**批改结果**：第 2 题错。", "mistake", 1, "2026-12-06 20:05:00"),
            ("物理", "电路分析", "两个电阻串联接在 $6V$ 电源上，求电流。",
             "**批改结果**：全对。", "classic", 1, "2026-12-04 16:45:00"),
        ]
        for subj, tag, title, analysis, kind, graded, created in rows:
            conn.execute(
                "INSERT INTO mistakes(subject,tag,title,clean_text,analysis,kind,"
                "created_at,user_id,graded,ai_status) VALUES(?,?,?,?,?,?,?,?,?,?)",
                (subj, tag, title, title, analysis, kind, created, uid, graded, "ok"),
            )
    print(f"seeded uitest id={uid} questions=5 in {DB}")


if __name__ == "__main__":
    main()
