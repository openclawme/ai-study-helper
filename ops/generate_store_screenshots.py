#!/usr/bin/env python3
"""Prepare localized demo rows and capture 5 Store screenshots for all 20 locales."""
import json
import sqlite3
import subprocess
import os
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "ops" / "store_demo_20.json"
DB = ROOT / "tests" / ".artifacts" / "api.db"
OUT = Path(os.environ.get("STORE_SHOT_OUT", "/home/admin/boardtool/storepkg/submission_20261216/localized_1_1_3/screenshots"))
CHROME = os.environ.get("CHROME_PATH", "/home/admin/.cache/puppeteer/chrome/linux-154.0.8037.57/chrome-linux64/chrome")
STORE_LOCALE = {
    "zh-CN": "zh-cn", "zh-TW": "zh-tw", "en-US": "en-us", "es": "es-es",
    "pt": "pt-br", "fr": "fr-fr", "de": "de-de", "it": "it-it",
    "nl": "nl-nl", "pl": "pl-pl", "ru": "ru-ru", "tr": "tr-tr",
    "ar": "ar-sa", "hi": "hi-in", "id": "id-id", "ms": "ms-my",
    "ja": "ja-jp", "ko": "ko-kr", "th": "th-th", "vi": "vi-vn",
}
ORDER = ["zh-CN", "zh-TW", "en-US", "es", "pt", "fr", "de", "it", "nl", "pl", "ru", "tr", "ar", "hi", "id", "ms", "ja", "ko", "th", "vi"]


def update_db(loc, demo):
    base = datetime.now()
    with sqlite3.connect(DB) as conn:
        conn.row_factory = sqlite3.Row
        u = conn.execute("SELECT id FROM users WHERE username='uitest'").fetchone()
        if not u:
            raise SystemExit("uitest missing; run tests/seed_ui_user.py first")
        uid = u["id"]
        rows = conn.execute("SELECT id, orig_path FROM mistakes WHERE user_id=? AND deleted_at='' ORDER BY id", (uid,)).fetchall()
        ids = [r["id"] for r in rows]
        # Prefer the row that has the seeded demo image for the first screenshot.
        with_img = next((r["id"] for r in rows if r["orig_path"]), ids[0] if ids else None)
        if with_img is not None:
            ids = [with_img] + [i for i in ids if i != with_img]
        kinds = ["mistake", "classic", "mistake", "classic", "mistake"]
        for i, q in enumerate(demo["questions"]):
            if i < len(ids):
                ts = (base - timedelta(minutes=i)).strftime("%Y-%m-%d %H:%M:%S")
                conn.execute(
                    "UPDATE mistakes SET subject=?, tag=?, title=?, clean_text=?, analysis=?, created_at=?,"
                    " kind=?, graded=0, ai_status='ok', deleted_at='',"
                    " orig_path=CASE WHEN id=? THEN orig_path ELSE '' END,"
                    " clean_path=CASE WHEN id=? THEN clean_path ELSE '' END WHERE id=?",
                    (q["subject"], q["tag"], q["title"], q["clean_text"], q["analysis"], ts,
                     kinds[i % len(kinds)], ids[0], ids[0], ids[i]))
        # Ensure score/graded rows don't confuse the first screenshot.
        if ids:
            conn.execute("UPDATE mistakes SET orig_path='', clean_path='' WHERE user_id=? AND id<>?", (uid, ids[0]))
            conn.execute("DELETE FROM chats WHERE user_id=?", (uid,))
            ts = base.strftime("%Y-%m-%d %H:%M:%S")
            for role in ("user", "assistant"):
                conn.execute(
                    "INSERT INTO chats(mistake_id, role, content, created_at, user_id) VALUES(?,?,?,?,?)",
                    (ids[0], role, demo["chat"][role], ts, uid))
        conn.commit()
    return ids


def main():
    demo = json.loads(DEMO.read_text(encoding="utf-8"))
    OUT.mkdir(parents=True, exist_ok=True)
    for code in ORDER:
        update_db(code, demo[code])
        sc = STORE_LOCALE[code]
        d = OUT / sc
        d.mkdir(parents=True, exist_ok=True)
        env = dict(os.environ, CHROME_PATH=CHROME)
        r = subprocess.run(["node", str(ROOT / "ops" / "capture_store_screenshot.js"), code, str(d)],
                           cwd=str(ROOT), env=env, capture_output=True, text=True, timeout=90)
        if r.returncode != 0:
            print(f"[{code}] FAIL\n{r.stdout}\n{r.stderr}")
            raise SystemExit(1)
        for fn in ["01-home.png", "02-detail.png", "03-clean.png", "04-export.png", "05-chat.png"]:
            src = d / fn
            dst = OUT / f"{sc}-{fn}"
            if src.exists():
                if dst.exists():
                    dst.unlink()
                src.rename(dst)
        try:
            d.rmdir()
        except OSError:
            pass
        print(f"[{code}] {sc} ok", flush=True)


if __name__ == "__main__":
    main()
