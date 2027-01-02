#!/usr/bin/env python3
"""Roll back application code files from a code-YYYYMMDD-HHMMSS backup directory.

Safety properties:
  - Only known code/static text files are restored (never media/uploads or DB files).
  - main.py must exist in the backup and compile before anything is changed.
  - --dry-run shows the plan without modifying the app directory.
  - Current files are snapshotted into <app-dir>/.rollback_safety_<timestamp>/ first.
  - With --service, stops the service, restores files atomically, restarts it, and on
    failure restores the safety snapshot and restarts the previous version.
  - Outputs only file names/counts/duration, never file contents.

Examples:
  python3 ops/rollback_release.py --backup-dir /opt/cuoti-backups/code-20270102-225053 --dry-run
  python3 ops/rollback_release.py --backup-dir /opt/cuoti-backups/code-20270102-225053 \
      --app-dir /opt/cuoti --yes --service cuoti --owner cuoti:cuoti
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Tuple

ROOT_FILES = {"main.py", "index.html", "admin.html", "export_render.js"}
STATIC_EXT = {".js", ".json", ".css", ".html"}
STATIC_FORBIDDEN_TOP = {"origin", "clean", "thumb", "anim", "figure", "page", "media"}


def _relative_files(backup_dir: Path) -> Tuple[List[Path], List[str]]:
    files: List[Path] = []
    ignored: List[str] = []
    for p in sorted(backup_dir.rglob("*")):
        if p.is_symlink():
            ignored.append(str(p.relative_to(backup_dir)))
            continue
        if not p.is_file():
            continue
        rel = p.relative_to(backup_dir)
        if "__pycache__" in rel.parts or rel.name.startswith("."):
            ignored.append(str(rel))
            continue
        if len(rel.parts) == 1 and rel.name in ROOT_FILES:
            files.append(rel)
            continue
        if len(rel.parts) == 2 and rel.parts[0] == "static":
            # static/export_render.js etc.
            if p.suffix.lower() in STATIC_EXT and rel.parts[1] not in STATIC_FORBIDDEN_TOP:
                files.append(rel)
                continue
        if (len(rel.parts) == 4 and rel.parts[0] == "static"
                and rel.parts[1] == "i18n" and rel.parts[2] == "locales"
                and p.suffix.lower() == ".json"):
            files.append(rel)
            continue
        ignored.append(str(rel))
    return files, ignored


def plan_rollback(backup_dir: str, app_dir: str) -> Dict[str, Any]:
    bdir = Path(backup_dir)
    if not bdir.is_dir():
        raise ValueError(f"backup directory not found: {bdir}")
    files, ignored = _relative_files(bdir)
    if Path("main.py") not in files:
        raise ValueError("backup directory does not contain main.py")
    # Validate Python syntax before touching anything.
    try:
        src = (bdir / "main.py").read_text(encoding="utf-8")
        compile(src, "main.py", "exec")
    except Exception as e:
        raise ValueError(f"backup main.py is not valid Python: {e}")
    adir = Path(app_dir)
    if not adir.is_dir():
        raise ValueError(f"app directory not found: {adir}")
    return {"files": files, "ignored": ignored, "backup_dir": bdir, "app_dir": adir}


def _run_service(action: str, service: str) -> None:
    r = subprocess.run(["systemctl", action, service], capture_output=True, text=True, timeout=60)
    if r.returncode != 0:
        raise RuntimeError(f"systemctl {action} {service} failed: {(r.stderr or r.stdout).strip()[:200]}")


def _is_active(service: str) -> bool:
    r = subprocess.run(["systemctl", "is-active", "--quiet", service], timeout=30)
    return r.returncode == 0


def rollback_release(backup_dir: str, app_dir: str, *, yes: bool = False,
                     dry_run: bool = False, service: str = "",
                     owner: str = "") -> Dict[str, Any]:
    started = time.perf_counter()
    plan = plan_rollback(backup_dir, app_dir)
    files: List[Path] = plan["files"]
    bdir: Path = plan["backup_dir"]
    adir: Path = plan["app_dir"]
    rel_names = [str(x).replace(os.sep, "/") for x in files]
    if dry_run:
        return {"ok": True, "dry_run": True, "files": rel_names,
                "ignored": plan["ignored"], "backup_dir": str(bdir),
                "app_dir": str(adir), "duration_ms": int((time.perf_counter() - started) * 1000)}
    if not yes:
        raise ValueError("refusing to roll back without --yes confirmation")

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    safety_dir = adir / f".rollback_safety_{stamp}"
    safety_files: List[str] = []
    orig_owners: Dict[Path, Tuple[int, int]] = {}
    tmp_paths: List[Tuple[Path, Path]] = []
    replaced: List[Path] = []
    stopped = False
    try:
        if service:
            _run_service("stop", service)
            stopped = True
        for rel in files:
            dst = adir / rel
            if dst.is_file():
                try:
                    st = dst.stat()
                    orig_owners[dst] = (st.st_uid, st.st_gid)
                except OSError:
                    pass
        # 1) safety snapshot of current files to be overwritten
        for rel in files:
            dst = adir / rel
            if dst.is_file():
                s = safety_dir / rel
                s.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(dst, s)
                if os.geteuid() == 0 and dst in orig_owners:
                    try:
                        os.chown(s, *orig_owners[dst])
                    except OSError:
                        pass
                safety_files.append(str(rel).replace(os.sep, "/"))
        # 2) stage copies beside targets, then atomic replace
        tmp_root = adir / f".rollback_tmp_{os.getpid()}_{int(time.time())}"
        for rel in files:
            src = bdir / rel
            dst = adir / rel
            tmp = tmp_root / rel
            tmp.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, tmp)
            if owner:
                user, _, group = owner.partition(":")
                shutil.chown(tmp, user=user, group=(group or None))
            elif os.geteuid() == 0 and dst in orig_owners:
                os.chown(tmp, *orig_owners[dst])
            tmp_paths.append((tmp, dst))
        for tmp, dst in tmp_paths:
            dst.parent.mkdir(parents=True, exist_ok=True)
            os.replace(tmp, dst)
            replaced.append(dst)
        if service:
            _run_service("start", service)
            if not _is_active(service):
                raise RuntimeError(f"service {service} is not active after rollback")
            stopped = False
        elapsed_ms = int((time.perf_counter() - started) * 1000)
        return {
            "ok": True,
            "dry_run": False,
            "files": rel_names,
            "ignored": plan["ignored"],
            "safety_dir": str(safety_dir) if safety_files else "",
            "safety_files": safety_files,
            "backup_dir": str(bdir),
            "app_dir": str(adir),
            "service": service,
            "duration_ms": elapsed_ms,
        }
    except Exception as e:
        # Best effort: put the pre-rollback files back and restart the service.
        for rel in files:
            dst = adir / rel
            s = safety_dir / rel
            try:
                if s.is_file():
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(s, dst)
                    if os.geteuid() == 0 and dst in orig_owners:
                        os.chown(dst, *orig_owners[dst])
                elif dst in replaced:
                    try:
                        dst.unlink()
                    except OSError:
                        pass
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
            for tmp, _dst in tmp_paths:
                if tmp.exists():
                    tmp.unlink()
            # remove empty temp dirs if any
            for p in adir.glob(".rollback_tmp_*"):
                if p.is_dir():
                    shutil.rmtree(p, ignore_errors=True)
        except Exception:
            pass


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Roll back cuoti code files from a code backup directory.")
    ap.add_argument("--backup-dir", required=True, help="path to code-YYYYMMDD-HHMMSS directory")
    ap.add_argument("--app-dir", default="/opt/cuoti", help="application directory (default /opt/cuoti)")
    ap.add_argument("--yes", action="store_true", help="confirm replacing app files")
    ap.add_argument("--dry-run", action="store_true", help="show what would be restored")
    ap.add_argument("--service", default="", help="systemd service to stop/start/check")
    ap.add_argument("--owner", default="", help="optional user[:group] for restored files")
    args = ap.parse_args(argv)
    try:
        out = rollback_release(
            args.backup_dir, args.app_dir, yes=args.yes, dry_run=args.dry_run,
            service=args.service, owner=args.owner)
        print(json.dumps(out, ensure_ascii=False))
        return 0
    except Exception as e:
        print(json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
