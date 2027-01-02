#!/usr/bin/env python3
"""Tests for encrypted offsite backup script (D2-1b)."""
import hashlib
import io
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ART = Path(__file__).resolve().parent / ".artifacts" / "offsite_backup_test"
shutil.rmtree(ART, ignore_errors=True)
ART.mkdir(parents=True, exist_ok=True)
SCRIPT = ROOT / "ops" / "offsite_backup.py"
PASSPHRASE = "unit-test-offsite-passphrase-9f3a"
checks = 0


def check(name, cond, detail=None):
    global checks
    if not cond:
        raise AssertionError(f"{name}: {detail}")
    checks += 1
    print("ok", name)


def run(*args):
    p = subprocess.run([sys.executable, str(SCRIPT), *map(str, args)],
                       capture_output=True, text=True, timeout=120)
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


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def make_db(path: Path, user_name="u1"):
    conn = sqlite3.connect(str(path))
    try:
        conn.execute("CREATE TABLE users(id INTEGER PRIMARY KEY, username TEXT)")
        conn.execute("CREATE TABLE mistakes(id INTEGER PRIMARY KEY, user_id INTEGER)")
        conn.execute("INSERT INTO users(id, username) VALUES (1, ?)", (user_name,))
        conn.execute("INSERT INTO mistakes(id, user_id) VALUES (1, 1)")
        conn.commit()
    finally:
        conn.close()
    os.chmod(path, 0o600)


def gpg_decrypt(enc: Path, dst: Path, pass_file: Path):
    with tempfile.TemporaryDirectory(prefix="gcl-test-gpg-") as td:
        home = Path(td) / "gnupg"
        home.mkdir(mode=0o700)
        r = subprocess.run([
            "gpg", "--batch", "--yes", "--no-tty", "--quiet",
            "--pinentry-mode", "loopback", "--homedir", str(home),
            "--passphrase-file", str(pass_file), "--decrypt",
            "--output", str(dst), str(enc)], capture_output=True, text=True, timeout=120)
        if r.returncode != 0:
            raise RuntimeError("test decrypt failed: " + r.stderr[:200])


backup_dir = ART / "backups"
backup_dir.mkdir()
old_db = backup_dir / "mistakes_20270101_031700.db"
latest_db = backup_dir / "mistakes_20270103_031700.db"
make_db(old_db, "old_user")
time.sleep(0.01)
make_db(latest_db, "latest_user")
# Symlink with a newer-looking name must be ignored by latest-backup selection.
link_db = backup_dir / "mistakes_99991231_235959.db"
try:
    link_db.symlink_to(latest_db)
except OSError:
    pass

pass_file = ART / "passphrase.txt"
pass_file.write_text(PASSPHRASE + "\n", encoding="utf-8")
os.chmod(pass_file, 0o600)
dest = ART / "dest"
status = ART / "status.json"

# dry-run: validates everything, writes nothing
rc, out, err, raw = run("--backup-dir", backup_dir, "--dest", dest,
                        "--passphrase-file", pass_file, "--status-file", status, "--dry-run")
check("dry-run succeeds without writing",
      rc == 0 and out and out.get("dry_run") is True
      and out.get("encrypted_name") == latest_db.name + ".gpg"
      and not dest.exists() and not status.exists(), raw)

# real run: picks latest real db, encrypts, verifies, writes status
rc, out, err, raw = run("--backup-dir", backup_dir, "--dest", dest,
                        "--passphrase-file", pass_file, "--status-file", status)
enc = dest / (latest_db.name + ".gpg")
check("encrypts latest db backup",
      rc == 0 and out and out["ok"] and out["kind"] == "db"
      and out["source"] == str(latest_db) and out["verified"] is True
      and out["encrypted_name"] == latest_db.name + ".gpg"
      and enc.is_file() and enc.stat().st_size > 0
      and (enc.stat().st_mode & 0o777) == 0o600
      and not list(dest.glob(".tmp-*")), raw[:500])
check("source hash recorded and passed encryption check",
      out["sha256_source"] == sha(latest_db) and out["sha256_encrypted"] == sha(enc)
      and out["encrypted_bytes"] == enc.stat().st_size, out)
check("output/status contain no passphrase",
      PASSPHRASE not in raw and PASSPHRASE not in status.read_text(encoding="utf-8"), "leak")
st = json.loads(status.read_text(encoding="utf-8"))
check("status file records success metadata",
      st["ok"] is True and st["verified"] is True and st["encrypted_name"] == enc.name
      and st["sha256_source"] == sha(latest_db) and "error" not in st, st)

# Independent decrypt proves the encrypted archive restores the original DB.
dec = ART / "decrypted.db"
gpg_decrypt(enc, dec, pass_file)
check("independent gpg decrypt matches original backup", sha(dec) == sha(latest_db)
      and sqlite3.connect(str(dec)).execute(
          "SELECT username FROM users WHERE id=1").fetchone()[0] == "latest_user")
dec.unlink()

# retention: old encrypted files pruned; recent and unrelated files kept
old_enc = dest / "mistakes_20261201_031700.db.gpg"
old_media = dest / "media_20261201.tar.gz.gpg"
old_other = dest / "notes.txt"
for p in (old_enc, old_media, old_other):
    p.write_bytes(b"old")
    old_t = time.time() - 40 * 86400
    os.utime(p, (old_t, old_t))
rc, out, err, raw = run("--backup-dir", backup_dir, "--dest", dest,
                        "--passphrase-file", pass_file, "--status-file", status,
                        "--keep-days", "30")
check("retention prunes only old encrypted backups",
      rc == 0 and sorted(out.get("pruned") or []) == sorted([old_enc.name, old_media.name])
      and not old_enc.exists() and not old_media.exists()
      and old_other.exists() and enc.exists(), (out and out.get("pruned"), raw[:300]))

# media archive validation + encryption
media = ART / "media_20270103.tar.gz"
with tarfile.open(media, "w:gz") as tf:
    info = tarfile.TarInfo("origin/sample.jpg")
    data = b"fake-image-bytes"
    info.size = len(data)
    tf.addfile(info, io.BytesIO(data))
rc, out, err, raw = run("--source", media, "--dest", dest,
                        "--passphrase-file", pass_file, "--status-file", status)
check("media archive encrypts as media kind",
      rc == 0 and out and out["kind"] == "media" and out["verified"] is True
      and (dest / (media.name + ".gpg")).is_file(), raw[:300])

# failure paths exit non-zero, write failure status, and leave no encrypted output
bad_db = backup_dir / "mistakes_20270104_000000.db"
bad_db.write_bytes(b"not a sqlite backup")
bad_status = ART / "bad_status.json"
rc, out, err, raw = run("--source", bad_db, "--dest", dest,
                        "--passphrase-file", pass_file, "--status-file", bad_status)
bst = json.loads(bad_status.read_text(encoding="utf-8"))
check("invalid db source rejected with failure status",
      rc != 0 and err and not err["ok"] and bst["ok"] is False and bst.get("error")
      and not (dest / (bad_db.name + ".gpg")).exists()
      and not list(dest.glob(".tmp-*")), raw)
bad_db.unlink()

open_pass = ART / "open_pass.txt"
open_pass.write_text(PASSPHRASE, encoding="utf-8")
os.chmod(open_pass, 0o644)
rc, out, err, raw = run("--backup-dir", backup_dir, "--dest", dest,
                        "--passphrase-file", open_pass)
check("world-readable passphrase file refused",
      rc != 0 and err and "permissions too open" in err["error"], raw)

missing_pass = ART / "no_such_pass"
rc, out, err, raw = run("--backup-dir", backup_dir, "--dest", dest,
                        "--passphrase-file", missing_pass)
check("missing passphrase file refused", rc != 0 and err and "not found" in err["error"], raw)

empty_pass = ART / "empty_pass"
empty_pass.write_text("", encoding="utf-8")
os.chmod(empty_pass, 0o600)
rc, out, err, raw = run("--backup-dir", backup_dir, "--dest", dest,
                        "--passphrase-file", empty_pass)
check("empty passphrase file refused", rc != 0 and err and "empty" in err["error"], raw)

bad_media = ART / "media_broken.tar.gz"
bad_media.write_bytes(b"broken")
rc, out, err, raw = run("--source", bad_media, "--dest", dest,
                        "--passphrase-file", pass_file)
check("corrupt media archive refused", rc != 0 and err and "tar.gz" in err["error"], raw)

missing_dir = ART / "no_backups"
missing_dir.mkdir()
rc, out, err, raw = run("--backup-dir", missing_dir, "--dest", dest,
                        "--passphrase-file", pass_file)
check("missing local backups refused", rc != 0 and err and "no mistakes_*.db" in err["error"], raw)

rc, out, err, raw = run("--backup-dir", backup_dir, "--passphrase-file", pass_file)
check("missing destination refused", rc != 0 and err and "--dest" in err["error"], raw)

print(f"PASS offsite backup test ({checks} checks)")
