#!/usr/bin/env python3
"""Local drill/tests for ops/restore_db.py and ops/rollback_release.py."""
import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ART = Path(__file__).resolve().parent / ".artifacts" / "restore_rollback_test"
shutil.rmtree(ART, ignore_errors=True)
ART.mkdir(parents=True, exist_ok=True)
RESTORE = str(ROOT / "ops" / "restore_db.py")
ROLLBACK = str(ROOT / "ops" / "rollback_release.py")
checks = 0


def check(name, cond, detail=None):
    global checks
    if not cond:
        raise AssertionError(f"{name}: {detail}")
    checks += 1
    print("ok", name)


def run(script, *args):
    p = subprocess.run([sys.executable, script, *map(str, args)],
                       capture_output=True, text=True, timeout=30)
    out = None
    try:
        out = json.loads(p.stdout) if p.stdout.strip() else None
    except Exception:
        out = None
    err = None
    try:
        err = json.loads(p.stderr) if p.stderr.strip() else None
    except Exception:
        err = None
    return p.returncode, out, err, p.stdout + p.stderr


def make_db(path: Path, rows, tables=True, columns=True, wal=False):
    conn = sqlite3.connect(str(path))
    try:
        if wal:
            conn.execute("PRAGMA journal_mode=WAL")
        if tables:
            if columns:
                conn.execute("CREATE TABLE users(id INTEGER PRIMARY KEY, username TEXT)")
                conn.execute("CREATE TABLE mistakes(id INTEGER PRIMARY KEY, user_id INTEGER, title TEXT)")
            else:
                conn.execute("CREATE TABLE users(uid INTEGER PRIMARY KEY)")
                conn.execute("CREATE TABLE mistakes(mid INTEGER PRIMARY KEY)")
        else:
            conn.execute("CREATE TABLE foo(x)")
        for uid, name, title in rows:
            conn.execute("INSERT INTO users(id, username) VALUES (?,?)", (uid, name))
            conn.execute("INSERT INTO mistakes(id, user_id, title) VALUES (?,?,?)", (uid, uid, title))
        conn.commit()
    finally:
        conn.close()


def snapshot_db(src: Path, dst: Path):
    a = sqlite3.connect(str(src))
    b = sqlite3.connect(str(dst))
    try:
        a.backup(b)
        b.commit()
    finally:
        b.close()
        a.close()


def sha(path: Path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def count_rows(path: Path, table="mistakes"):
    conn = sqlite3.connect(str(path))
    try:
        return conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    finally:
        conn.close()


# ── restore_db.py ───────────────────────────────────────────────────────
src = ART / "source.db"
make_db(src, [(1, "u1", "t1"), (2, "u2", "t2"), (3, "u3", "t3")], wal=True)
backup = ART / "backups" / "mistakes_20270103_010000.db"
backup.parent.mkdir(parents=True, exist_ok=True)
snapshot_db(src, backup)

rc, out, err, raw = run(RESTORE, "--backup", backup, "--verify-only")
check("verify-only valid backup", rc == 0 and out and out["ok"] and out["counts"]["users"] == 3
      and out["counts"]["mistakes"] == 3 and out["size_bytes"] > 0, raw)

target = ART / "app" / "mistakes.db"
target.parent.mkdir(parents=True, exist_ok=True)
make_db(target, [(99, "old", "old-title")])
old_hash = sha(target)
rc, out, err, raw = run(RESTORE, "--backup", backup, "--target", target)
check("restore without --yes refused", rc != 0 and err and not err["ok"] and sha(target) == old_hash, raw)
rc, out, err, raw = run(RESTORE, "--backup", backup)
check("restore without target refused", rc != 0 and err and not err["ok"], raw)

# Sidecars present before restore must be removed after replacing the DB.
Path(str(target) + "-wal").write_bytes(b"stale-wal")
Path(str(target) + "-shm").write_bytes(b"stale-shm")
rc, out, err, raw = run(RESTORE, "--backup", backup, "--target", target, "--yes")
check("restore succeeds with metadata", rc == 0 and out and out["ok"]
      and out["counts"]["mistakes"] == 3 and out["duration_ms"] >= 0
      and out["safety_copy"] and Path(out["safety_copy"]).exists(), raw)
def first_username(path: Path):
    conn = sqlite3.connect(str(path))
    try:
        return conn.execute("SELECT username FROM users ORDER BY id").fetchone()[0]
    finally:
        conn.close()

check("restored target has backup data", count_rows(target) == 3 and first_username(target) == "u1")
check("safety copy holds previous target data", count_rows(Path(out["safety_copy"]), "users") == 1)
check("restore removes stale wal/shm and sets mode 600",
      not Path(str(target) + "-wal").exists() and not Path(str(target) + "-shm").exists()
      and (target.stat().st_mode & 0o777) == 0o600, oct(target.stat().st_mode & 0o777))
check("restore output has no user data", "u1" not in raw and "old-title" not in raw, raw)

# Restoring to a fresh target path works too.
fresh_target = ART / "fresh" / "mistakes.db"
rc, out, err, raw = run(RESTORE, "--backup", backup, "--target", fresh_target, "--yes")
check("restore to new target works", rc == 0 and out["ok"] and count_rows(fresh_target) == 3
      and out["safety_copy"] == "", raw)

# Corrupt / wrong / incomplete backups must fail without touching target.
bad = ART / "corrupt.db"
bad.write_bytes(b"this is not sqlite")
rc, out, err, raw = run(RESTORE, "--backup", bad, "--verify-only")
check("corrupt backup rejected by verify", rc != 0 and err and not err["ok"], raw)
before_hash = sha(target)
rc, out, err, raw = run(RESTORE, "--backup", bad, "--target", target, "--yes")
check("corrupt backup rejected by restore, target untouched",
      rc != 0 and sha(target) == before_hash and bool(err)
      and any(w in err["error"].lower() for w in ("sqlite", "integrity", "backup")), raw)

no_tables = ART / "no_tables.db"
make_db(no_tables, [], tables=False)
rc, out, err, raw = run(RESTORE, "--backup", no_tables, "--verify-only")
check("missing required tables rejected", rc != 0 and "missing required tables" in str(err), raw)

bad_cols = ART / "bad_cols.db"
make_db(bad_cols, [], columns=False)
rc, out, err, raw = run(RESTORE, "--backup", bad_cols, "--verify-only")
check("missing required columns rejected", rc != 0 and "missing required column" in str(err), raw)

missing = ART / "does_not_exist.db"
rc, out, err, raw = run(RESTORE, "--backup", missing, "--verify-only")
check("missing backup file rejected", rc != 0 and not err["ok"], raw)

# ── rollback_release.py ────────────────────────────────────────────────
app = ART / "fake_app"
bak = ART / "code-20270103-000000"
(app / "static" / "i18n" / "locales").mkdir(parents=True, exist_ok=True)
(bak / "static" / "i18n" / "locales").mkdir(parents=True, exist_ok=True)
(app / "main.py").write_text("VERSION = 2\n")
(app / "index.html").write_text("index v2")
(app / "admin.html").write_text("admin v2 untouched")
(app / "static" / "i18n" / "locales" / "en-US.json").write_text('{"v": 2}')

(bak / "main.py").write_text("VERSION = 1\n")
(bak / "index.html").write_text("index v1")
(bak / "static" / "i18n" / "locales" / "en-US.json").write_text('{"v": 1}')
(bak / "notes.bin").write_bytes(b"ignore me")

rc, out, err, raw = run(ROLLBACK, "--backup-dir", bak, "--app-dir", app, "--dry-run")
check("rollback dry-run lists allowed files only",
      rc == 0 and out["ok"] and out["dry_run"] is True
      and "main.py" in out["files"] and "index.html" in out["files"]
      and "static/i18n/locales/en-US.json" in out["files"]
      and "notes.bin" in out["ignored"]
      and (app / "main.py").read_text() == "VERSION = 2\n", raw)

rc, out, err, raw = run(ROLLBACK, "--backup-dir", bak, "--app-dir", app)
check("rollback without --yes refused", rc != 0 and (app / "main.py").read_text() == "VERSION = 2\n", raw)

rc, out, err, raw = run(ROLLBACK, "--backup-dir", bak, "--app-dir", app, "--yes")
check("rollback restores files and writes safety snapshot",
      rc == 0 and out["ok"] and (app / "main.py").read_text() == "VERSION = 1\n"
      and (app / "index.html").read_text() == "index v1"
      and json.loads((app / "static" / "i18n" / "locales" / "en-US.json").read_text())["v"] == 1
      and (app / "admin.html").read_text() == "admin v2 untouched"
      and not (app / "notes.bin").exists()
      and out["safety_dir"] and (Path(out["safety_dir"]) / "main.py").read_text() == "VERSION = 2\n"
      and out["duration_ms"] >= 0, raw)
check("rollback removes temp dirs and reports no content",
      not list(app.glob(".rollback_tmp_*")) and "VERSION =" not in raw, raw)

bad_bak = ART / "code-bad"
bad_bak.mkdir()
(bad_bak / "index.html").write_text("no main")
rc, out, err, raw = run(ROLLBACK, "--backup-dir", bad_bak, "--app-dir", app, "--yes")
check("rollback refuses backup missing main.py",
      rc != 0 and "main.py" in err["error"] and (app / "main.py").read_text() == "VERSION = 1\n", raw)

syntax_bak = ART / "code-syntax"
syntax_bak.mkdir()
(syntax_bak / "main.py").write_text("def broken(:\n")
rc, out, err, raw = run(ROLLBACK, "--backup-dir", syntax_bak, "--app-dir", app, "--yes")
check("rollback refuses invalid Python main.py",
      rc != 0 and "not valid Python" in err["error"] and (app / "main.py").read_text() == "VERSION = 1\n", raw)

rc, out, err, raw = run(ROLLBACK, "--backup-dir", bak, "--app-dir", ART / "nope", "--yes")
check("rollback refuses missing app directory", rc != 0 and not err["ok"], raw)

print(f"PASS restore/rollback test ({checks} checks)")
