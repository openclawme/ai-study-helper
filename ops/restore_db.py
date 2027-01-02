#!/usr/bin/env python3
"""Safely verify/restore a SQLite database backup for 我的AI错题本.

Features:
  - --verify-only: read-only integrity + required-table check (never modifies anything)
  - restore: optional systemctl stop/start (--service), automatic safety copy of the
    current target, atomic replace, stale -wal/-shm cleanup, post-restore integrity check,
    and automatic rollback to the safety copy if any step fails.
  - prints only aggregate metadata (sizes/counts), never user data.

Examples:
  python3 ops/restore_db.py --backup /opt/cuoti-backups/mistakes_20270103_031700.db --verify-only
  python3 ops/restore_db.py --backup /opt/cuoti-backups/mistakes_20270103_031700.db \
      --target /opt/cuoti/mistakes.db --yes --service cuoti
"""
import argparse
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import time
import urllib.parse
from datetime import datetime
from pathlib import Path
from typing import Any, Dict

REQUIRED_TABLES = ("users", "mistakes")
RESTORE_CHMOD = 0o600


def inspect_backup(path: str) -> Dict[str, Any]:
    """Validate a SQLite backup file without modifying it."""
    p = Path(path)
    if not p.is_file():
        raise ValueError(f"backup file not found: {p}")
    if p.stat().st_size <= 0:
        raise ValueError(f"backup file is empty: {p}")
    try:
        uri = "file:" + urllib.parse.quote(str(p.resolve())) + "?mode=ro&immutable=1"
        conn = sqlite3.connect(uri, uri=True, timeout=10)
    except sqlite3.Error as e:
        raise ValueError(f"cannot open backup: {e}")
    try:
        try:
            row = conn.execute("PRAGMA integrity_check").fetchone()
        except sqlite3.Error as e:
            raise ValueError(f"backup is not a readable SQLite database: {e}")
        if not row or str(row[0]).lower() != "ok":
            raise ValueError(f"integrity_check failed: {row[0] if row else 'empty'}")
        tables = {str(r[0]) for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        missing = [t for t in REQUIRED_TABLES if t not in tables]
        if missing:
            raise ValueError("missing required tables: " + ", ".join(missing))
        # Ensure core columns expected by the app exist (guards against wrong DB file).
        for table, col in (("users", "id"), ("users", "username"),
                           ("mistakes", "id"), ("mistakes", "user_id")):
            cols = {str(r[1]) for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}
            if col not in cols:
                raise ValueError(f"missing required column: {table}.{col}")
        counts = {}
        for t in REQUIRED_TABLES:
            counts[t] = int(conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0])
        return {
            "ok": True,
            "path": str(p),
            "size_bytes": p.stat().st_size,
            "counts": counts,
        }
    finally:
        conn.close()


def _sqlite_copy(src: Path, dst: Path) -> None:
    """Consistent SQLite snapshot from src to dst using the online backup API."""
    src_conn = sqlite3.connect(str(src), timeout=10)
    try:
        dst_conn = sqlite3.connect(str(dst), timeout=10)
        try:
            src_conn.backup(dst_conn)
            dst_conn.commit()
        finally:
            dst_conn.close()
    finally:
        src_conn.close()


def _run_service(action: str, service: str) -> None:
    r = subprocess.run(["systemctl", action, service], capture_output=True, text=True, timeout=60)
    if r.returncode != 0:
        raise RuntimeError(f"systemctl {action} {service} failed: {(r.stderr or r.stdout).strip()[:200]}")


def _apply_owner(path: Path, owner: str) -> None:
    if not owner:
        return
    user, _, group = owner.partition(":")
    shutil.chown(path, user=user, group=(group or None))


def restore_database(backup: str, target: str, *, yes: bool = False,
                     service: str = "", make_safety: bool = True,
                     owner: str = "") -> Dict[str, Any]:
    if not yes:
        raise ValueError("refusing to restore without --yes confirmation")
    started = time.perf_counter()
    backup_path = Path(backup)
    target_path = Path(target)
    info = inspect_backup(str(backup_path))
    if target_path.exists() and target_path.resolve() == backup_path.resolve():
        raise ValueError("backup path and target path must be different files")

    target_path.parent.mkdir(parents=True, exist_ok=True)
    safety_path: Path | None = None
    tmp_path = target_path.with_name(
        target_path.name + f".restore-{os.getpid()}-{int(time.time())}.tmp")
    stopped = False
    replaced = False
    old_owner = None
    if target_path.exists():
        try:
            st = target_path.stat()
            old_owner = (st.st_uid, st.st_gid)
        except OSError:
            old_owner = None
    try:
        if service:
            _run_service("stop", service)
            stopped = True
        if target_path.exists() and make_safety:
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            safety_path = target_path.with_name(target_path.name + f".pre-restore-{stamp}")
            _sqlite_copy(target_path, safety_path)
            os.chmod(safety_path, RESTORE_CHMOD)
        _sqlite_copy(backup_path, tmp_path)
        inspect_backup(str(tmp_path))
        for suffix in ("-wal", "-shm"):
            side = Path(str(tmp_path) + suffix)
            if side.exists():
                try:
                    side.unlink()
                except OSError:
                    pass
        os.chmod(tmp_path, RESTORE_CHMOD)
        # Keep the live service account able to read/write the restored DB.
        if owner:
            _apply_owner(tmp_path, owner)
        elif old_owner and os.geteuid() == 0:
            os.chown(tmp_path, old_owner[0], old_owner[1])
        os.replace(tmp_path, target_path)
        replaced = True
        # Old WAL/SHM sidecars belong to the previous database and must not be replayed.
        for suffix in ("-wal", "-shm"):
            side = Path(str(target_path) + suffix)
            if side.exists():
                try:
                    side.unlink()
                except OSError:
                    pass
        post = inspect_backup(str(target_path))
        if service:
            _run_service("start", service)
            stopped = False
        elapsed_ms = int((time.perf_counter() - started) * 1000)
        return {
            "ok": True,
            "backup": str(backup_path),
            "target": str(target_path),
            "safety_copy": str(safety_path) if safety_path else "",
            "restored_bytes": info["size_bytes"],
            "counts": post["counts"],
            "duration_ms": elapsed_ms,
            "service": service,
        }
    except Exception as e:
        # Best effort: undo a partial replace, then restart the service if we stopped it.
        if replaced and safety_path and safety_path.exists():
            try:
                _sqlite_copy(safety_path, target_path)
                os.chmod(target_path, RESTORE_CHMOD)
            except Exception:
                pass
        if stopped:
            try:
                _run_service("start", service)
            except Exception:
                pass
        raise e
    finally:
        try:
            if tmp_path.exists():
                tmp_path.unlink()
        except OSError:
            pass


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Verify or restore a cuoti SQLite backup safely.")
    ap.add_argument("--backup", required=True, help="path to mistakes_*.db backup")
    ap.add_argument("--target", default="", help="target live DB path (e.g. /opt/cuoti/mistakes.db)")
    ap.add_argument("--verify-only", action="store_true", help="only validate the backup")
    ap.add_argument("--yes", action="store_true", help="confirm replacing the target database")
    ap.add_argument("--service", default="", help="systemd service to stop/start during restore")
    ap.add_argument("--no-safety", action="store_true", help="skip pre-restore safety copy")
    ap.add_argument("--owner", default="", help="optional user[:group] for restored DB (e.g. cuoti:cuoti)")
    args = ap.parse_args(argv)
    try:
        if args.verify_only:
            out = inspect_backup(args.backup)
            print(json.dumps(out, ensure_ascii=False))
            return 0
        if not args.target:
            raise ValueError("--target is required unless --verify-only is used")
        out = restore_database(
            args.backup, args.target, yes=args.yes, service=args.service,
            make_safety=not args.no_safety, owner=args.owner)
        print(json.dumps(out, ensure_ascii=False))
        return 0
    except Exception as e:
        print(json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
