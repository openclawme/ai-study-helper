#!/usr/bin/env python3
"""Encrypted offsite backup for 我的AI错题本 (D2-1b).

Takes a validated local backup (latest mistakes_*.db by default, or an explicit
source file), encrypts it with GPG symmetric AES256 using a passphrase file,
immediately decrypts it to a temp file and verifies SHA-256 before publishing,
writes it atomically to the destination directory (e.g. a mounted remote/NAS
volume), and prunes old encrypted copies.

Never prints or stores the passphrase. Output/status contain only file names,
sizes and hashes. Failure exits non-zero and records a sanitized failure status.

Example cron:
  17 3 * * * root /usr/local/bin/cuoti-backup.sh
  40 3 * * * root /opt/cuoti/.venv/bin/python /opt/cuoti/ops/offsite_backup.py \
      --backup-dir /opt/cuoti-backups --dest /mnt/offsite-backups \
      --passphrase-file /opt/cuoti/.offsite_passphrase --keep-days 30
"""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, Optional

OPS_DIR = Path(__file__).resolve().parent
if str(OPS_DIR) not in sys.path:
    sys.path.insert(0, str(OPS_DIR))
try:
    import restore_db  # noqa: E402
except Exception:  # pragma: no cover - fallback if imported differently
    restore_db = None

ENCRYPTED_PATTERNS = ("mistakes_*.db.gpg", "media_*.tar.gz.gpg")


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _check_passphrase_file(path: Path) -> None:
    if not path.is_file():
        raise ValueError(f"passphrase file not found: {path}")
    mode = path.stat().st_mode & 0o777
    if mode & 0o077:
        raise ValueError(f"passphrase file permissions too open ({oct(mode)}); use chmod 600")
    if path.stat().st_size <= 0 or path.stat().st_size > 4096:
        raise ValueError("passphrase file is empty or too large")


def _validate_media(path: Path) -> Dict[str, Any]:
    if not path.is_file() or path.stat().st_size <= 0:
        raise ValueError(f"media archive not found or empty: {path}")
    try:
        with tarfile.open(path, "r:gz") as tf:
            n = len(tf.getnames())
    except Exception as e:
        raise ValueError(f"media archive is not a readable tar.gz: {type(e).__name__}")
    if n <= 0:
        raise ValueError("media archive has no entries")
    return {"ok": True, "kind": "media", "path": str(path),
            "size_bytes": path.stat().st_size, "entries": n}


def validate_source(path: Path, kind: str = "auto") -> Dict[str, Any]:
    if not path.is_file():
        raise ValueError(f"source file not found: {path}")
    if kind == "auto":
        if path.name.startswith("media_") and path.name.endswith(".tar.gz"):
            kind = "media"
        else:
            kind = "db"
    if kind == "media":
        return _validate_media(path)
    if restore_db is None:
        raise ValueError("restore_db module unavailable; cannot validate database backup")
    info = restore_db.inspect_backup(str(path))
    info["kind"] = "db"
    return info


def find_latest_backup(backup_dir: Path) -> Path:
    if not backup_dir.is_dir():
        raise ValueError(f"backup directory not found: {backup_dir}")
    files = [p for p in backup_dir.glob("mistakes_*.db") if p.is_file() and not p.is_symlink()]
    if not files:
        raise ValueError(f"no mistakes_*.db backup found in {backup_dir}")
    files.sort(key=lambda p: (p.stat().st_mtime, p.name))
    return files[-1]


def _gpg_cmd(passphrase_file: Path, homedir: Path, args: list) -> subprocess.CompletedProcess:
    cmd = [
        "gpg", "--batch", "--yes", "--no-tty", "--quiet",
        "--pinentry-mode", "loopback", "--homedir", str(homedir),
        "--passphrase-file", str(passphrase_file),
        *args,
    ]
    return subprocess.run(cmd, capture_output=True, text=True, timeout=600)


def encrypt_and_verify(source: Path, dest_dir: Path, passphrase_file: Path) -> Dict[str, Any]:
    if shutil.which("gpg") is None:
        raise RuntimeError("gpg binary not found")
    dest_dir.mkdir(parents=True, exist_ok=True)
    final_path = dest_dir / (source.name + ".gpg")
    tmp_out = dest_dir / (".tmp-" + source.name + f"-{os.getpid()}.gpg")
    src_sha = _sha256(source)
    t0 = time.perf_counter()
    if tmp_out.exists():
        tmp_out.unlink()
    with tempfile.TemporaryDirectory(prefix="gcl-offsite-gpg-") as td:
        td_path = Path(td)
        gpg_home = td_path / "gnupg"
        gpg_home.mkdir(mode=0o700)
        verify_path = td_path / "verify.bin"
        try:
            enc = _gpg_cmd(passphrase_file, gpg_home, [
                "--symmetric", "--cipher-algo", "AES256", "--s2k-digest-algo", "SHA512",
                "--output", str(tmp_out), str(source)])
            if enc.returncode != 0 or not tmp_out.is_file() or tmp_out.stat().st_size <= 0:
                raise RuntimeError("gpg encryption failed")
            os.chmod(tmp_out, 0o600)
            dec = _gpg_cmd(passphrase_file, gpg_home, [
                "--decrypt", "--output", str(verify_path), str(tmp_out)])
            if dec.returncode != 0 or not verify_path.is_file():
                raise RuntimeError("encrypted backup failed decrypt verification")
            dec_sha = _sha256(verify_path)
            if dec_sha != src_sha:
                raise RuntimeError("decrypt verification sha256 mismatch")
            try:
                os.chmod(verify_path, 0o600)
            except OSError:
                pass
            os.replace(tmp_out, final_path)
            try:
                os.chmod(final_path, 0o600)
            except OSError:
                pass
            enc_sha = _sha256(final_path)
            return {
                "ok": True,
                "encrypted": str(final_path),
                "encrypted_name": final_path.name,
                "source_bytes": source.stat().st_size,
                "encrypted_bytes": final_path.stat().st_size,
                "sha256_source": src_sha,
                "sha256_encrypted": enc_sha,
                "verified": True,
                "duration_ms": int((time.perf_counter() - t0) * 1000),
            }
        finally:
            for p in (tmp_out, verify_path):
                try:
                    if p.exists():
                        p.unlink()
                except OSError:
                    pass


def prune_old_encrypted(dest_dir: Path, keep_days: int, now: Optional[float] = None) -> list:
    removed = []
    now_ts = time.time() if now is None else now
    cutoff = now_ts - max(1, int(keep_days)) * 86400
    for pattern in ENCRYPTED_PATTERNS:
        for p in dest_dir.glob(pattern):
            if p.is_symlink() or not p.is_file():
                continue
            try:
                if p.stat().st_mtime < cutoff:
                    p.unlink()
                    removed.append(p.name)
            except OSError:
                pass
    return sorted(removed)


def _write_status(status_file: Path, payload: Dict[str, Any]) -> None:
    try:
        status_file.parent.mkdir(parents=True, exist_ok=True)
        tmp = status_file.with_name(status_file.name + f".tmp-{os.getpid()}")
        tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        os.chmod(tmp, 0o644)
        os.replace(tmp, status_file)
    except Exception:
        pass


def run(args: argparse.Namespace) -> Dict[str, Any]:
    started = time.perf_counter()
    dest_dir = Path(args.dest)
    passphrase_file = Path(args.passphrase_file)
    status_file = Path(args.status_file) if args.status_file else None
    source = Path(args.source) if args.source else find_latest_backup(Path(args.backup_dir))
    src_info = validate_source(source, args.kind)
    _check_passphrase_file(passphrase_file)
    if args.dry_run:
        return {"ok": True, "dry_run": True, "source": str(source),
                "kind": src_info.get("kind"), "dest": str(dest_dir),
                "encrypted_name": source.name + ".gpg", "keep_days": args.keep_days,
                "duration_ms": int((time.perf_counter() - started) * 1000)}
    if not dest_dir.exists():
        dest_dir.mkdir(parents=True, exist_ok=True)
    if not os.access(dest_dir, os.W_OK):
        raise ValueError(f"destination not writable: {dest_dir}")
    res = encrypt_and_verify(source, dest_dir, passphrase_file)
    removed = prune_old_encrypted(dest_dir, args.keep_days)
    out = {
        "ok": True,
        "kind": src_info.get("kind"),
        "source": str(source),
        "dest": str(dest_dir),
        "kept_days": args.keep_days,
        "pruned": removed,
        **res,
        "total_duration_ms": int((time.perf_counter() - started) * 1000),
        "checked_at": datetime.now().astimezone().isoformat(timespec="seconds"),
    }
    if status_file:
        _write_status(status_file, {k: v for k, v in out.items() if k != "pruned"})
        out["status_file"] = str(status_file)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Encrypt and publish a verified backup offsite.")
    ap.add_argument("--backup-dir", default=os.getenv("OFFSITE_BACKUP_SRC", "/opt/cuoti-backups"),
                    help="directory containing local mistakes_*.db backups")
    ap.add_argument("--source", default="", help="explicit source backup file (db or media tar.gz)")
    ap.add_argument("--kind", choices=("auto", "db", "media"), default="auto")
    ap.add_argument("--dest", default=os.getenv("OFFSITE_BACKUP_DIR", ""),
                    help="offsite destination directory (mounted remote/NAS or staging)")
    ap.add_argument("--passphrase-file", default=os.getenv("OFFSITE_GPG_PASSPHRASE_FILE", ""),
                    help="path to a chmod 600 passphrase file")
    ap.add_argument("--keep-days", type=int, default=30)
    ap.add_argument("--status-file", default=os.getenv("OFFSITE_BACKUP_STATUS_FILE", ""))
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    status_file = Path(args.status_file) if args.status_file else None
    try:
        if not args.dest:
            raise ValueError("--dest (or OFFSITE_BACKUP_DIR) is required")
        if not args.passphrase_file:
            raise ValueError("--passphrase-file (or OFFSITE_GPG_PASSPHRASE_FILE) is required")
        out = run(args)
        print(json.dumps(out, ensure_ascii=False))
        return 0
    except Exception as e:
        err = str(e)
        # Sanitize: only type/message; never echo passphrase contents.
        err = err.replace(args.passphrase_file, "<passphrase-file>") if args.passphrase_file else err
        if status_file:
            _write_status(status_file, {
                "ok": False, "error": err[:300],
                "checked_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            })
        print(json.dumps({"ok": False, "error": err[:300]}, ensure_ascii=False), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
