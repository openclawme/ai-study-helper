#!/usr/bin/env python3
"""24x7 health probe for the production deployment.

Checks:
  - https://goodgoodstudy.cc/login returns 200 with expected HTML
  - https://goodgoodstudy.cc/privacy/en is reachable
  - remote cuoti/caddy services are active
  - latest database backup is fresh
  - remote disk/memory are within headroom

Writes ops/improvement/state/health_latest.json and appends rotated history.
Never prints secrets; only checks public endpoints and read-only remote status.
"""
import json
import os
import ssl
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STATE_DIR = ROOT / "ops" / "improvement" / "state"
LATEST = STATE_DIR / "health_latest.json"
HISTORY = STATE_DIR / "health_history.jsonl"
SSH_KEY = Path.home() / ".ssh" / "cuoti_deploy"
SSH_HOST = "root@47.107.135.171"
BASE = "https://goodgoodstudy.cc"

BACKUP_MAX_AGE_S = 36 * 3600
DISK_MAX_PCT = 85
MEM_MIN_MB = 512
HTTP_MAX_MS = 5000


def _http_get(url: str, timeout: int = 15) -> dict:
    ctx = ssl.create_default_context()
    req = urllib.request.Request(url, headers={"User-Agent": "gcl-health/1.0"})
    started = time.time()
    out = {"url": url, "ok": False, "status": 0, "ms": 0, "bytes": 0, "error": ""}
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
            body = r.read(300000)
            out["status"] = int(r.status)
            out["bytes"] = len(body)
            out["ms"] = int((time.time() - started) * 1000)
            out["ok"] = int(r.status) == 200
            if url.endswith("/login"):
                low = body.lower()
                out["has_store_link"] = b"apps.microsoft.com/detail/9p41xljwdl44" in low
                out["has_html"] = b"<html" in low
                if not (out["has_store_link"] and out["has_html"]):
                    out["ok"] = False
                    out["error"] = "login page missing expected content"
    except urllib.error.HTTPError as e:
        out["status"] = int(e.code)
        out["ms"] = int((time.time() - started) * 1000)
        out["error"] = f"http {e.code}"
    except Exception as e:
        out["ms"] = int((time.time() - started) * 1000)
        out["error"] = f"{type(e).__name__}: {e}"
    return out


def _remote_check() -> dict:
    out = {"ok": False, "error": ""}
    if not SSH_KEY.exists():
        out["error"] = "deploy ssh key missing"
        return out
    script = (
        "set -e; "
        "echo service=$(systemctl is-active cuoti); "
        "echo caddy=$(systemctl is-active caddy); "
        "echo restarts=$(systemctl show cuoti -p NRestarts --value); "
        "echo backup_ts=$(ls -t /opt/cuoti-backups/mistakes_*.db 2>/dev/null | head -1 | xargs -r stat -c %Y); "
        "echo disk_pct=$(df --output=pcent /opt | tail -1 | tr -dc '0-9'); "
        "echo mem_avail_kb=$(awk '/MemAvailable/{print $2}' /proc/meminfo); "
        "echo cert_days=$(echo | openssl s_client -servername goodgoodstudy.cc -connect goodgoodstudy.cc:443 2>/dev/null | openssl x509 -noout -enddate 2>/dev/null | cut -d= -f2-)"
    )
    started = time.time()
    try:
        p = subprocess.run(
            ["ssh", "-i", str(SSH_KEY), "-o", "BatchMode=yes", "-o", "ConnectTimeout=8",
             "-o", "StrictHostKeyChecking=accept-new", SSH_HOST, script],
            capture_output=True, text=True, timeout=25,
        )
        out["ssh_ms"] = int((time.time() - started) * 1000)
        if p.returncode != 0:
            out["error"] = (p.stderr or p.stdout or f"ssh rc={p.returncode}").strip()[:300]
            return out
        data = {}
        for line in p.stdout.splitlines():
            if "=" in line:
                k, v = line.split("=", 1)
                data[k.strip()] = v.strip()
        out["raw"] = data
        out["service"] = data.get("service", "")
        out["caddy"] = data.get("caddy", "")
        try:
            out["restarts"] = int(data.get("restarts") or 0)
        except ValueError:
            out["restarts"] = None
        ts = data.get("backup_ts", "")
        out["backup_age_hours"] = round((time.time() - int(ts)) / 3600, 1) if ts.isdigit() else None
        try:
            out["disk_pct"] = int(data.get("disk_pct") or 0)
        except ValueError:
            out["disk_pct"] = None
        try:
            out["mem_avail_mb"] = int(int(data.get("mem_avail_kb") or 0) / 1024)
        except ValueError:
            out["mem_avail_mb"] = None
        cert_end = data.get("cert_days", "")
        out["cert_expires"] = cert_end
        if cert_end:
            try:
                from datetime import datetime as _dt
                exp = _dt.strptime(cert_end, "%b %d %H:%M:%S %Y %Z").replace(tzinfo=timezone.utc)
                out["cert_days_left"] = int((exp - datetime.now(timezone.utc)).total_seconds() / 86400)
            except Exception:
                pass
        out["ok"] = True
    except subprocess.TimeoutExpired:
        out["error"] = "ssh timeout"
    except Exception as e:
        out["error"] = f"{type(e).__name__}: {e}"
    return out


def run() -> dict:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    checks = {
        "login": _http_get(BASE + "/login"),
        "privacy_en": _http_get(BASE + "/privacy/en"),
        "remote": _remote_check(),
    }
    alerts = []
    if not checks["login"]["ok"]:
        alerts.append(f"login endpoint unhealthy: {checks['login'].get('error') or checks['login'].get('status')}")
    elif checks["login"].get("ms", 0) > HTTP_MAX_MS:
        alerts.append(f"login latency high: {checks['login']['ms']}ms")
    if not checks["privacy_en"]["ok"]:
        alerts.append(f"privacy page unhealthy: {checks['privacy_en'].get('error') or checks['privacy_en'].get('status')}")
    r = checks["remote"]
    if not r.get("ok"):
        alerts.append(f"remote status unavailable: {r.get('error')}")
    else:
        if r.get("service") != "active":
            alerts.append(f"cuoti service={r.get('service')}")
        if r.get("caddy") != "active":
            alerts.append(f"caddy service={r.get('caddy')}")
        if r.get("backup_age_hours") is None or r["backup_age_hours"] > BACKUP_MAX_AGE_S / 3600:
            alerts.append(f"backup stale: {r.get('backup_age_hours')}h")
        if r.get("disk_pct") is not None and r["disk_pct"] > DISK_MAX_PCT:
            alerts.append(f"disk usage {r['disk_pct']}%")
        if r.get("mem_avail_mb") is not None and r["mem_avail_mb"] < MEM_MIN_MB:
            alerts.append(f"memory available {r['mem_avail_mb']}MB")
        if r.get("cert_days_left") is not None and r["cert_days_left"] < 10:
            alerts.append(f"TLS cert expires in {r['cert_days_left']}d")
        if r.get("restarts") is not None and r["restarts"] > 5:
            alerts.append(f"cuoti restarts={r['restarts']}")
    rec = {
        "checked_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "ok": not alerts,
        "alerts": alerts,
        "checks": checks,
    }
    LATEST.write_text(json.dumps(rec, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        with HISTORY.open("a", encoding="utf-8") as f:
            f.write(json.dumps({
                "t": rec["checked_at"], "ok": rec["ok"], "alerts": alerts,
                "login_ms": checks["login"].get("ms"),
                "login_ok": checks["login"].get("ok"),
                "remote_ok": bool(r.get("ok")),
                "disk_pct": r.get("disk_pct"),
                "mem_avail_mb": r.get("mem_avail_mb"),
                "backup_age_hours": r.get("backup_age_hours"),
            }, ensure_ascii=False) + "\n")
            lines = HISTORY.read_text(encoding="utf-8").splitlines()[-2000:]
            HISTORY.write_text("\n".join(lines) + "\n", encoding="utf-8")
    except Exception:
        pass
    return rec


if __name__ == "__main__":
    try:
        result = run()
    except Exception as e:  # never crash silently
        print(f"health_check fatal: {type(e).__name__}: {e}", file=sys.stderr)
        sys.exit(2)
    if result["alerts"]:
        print(result["checked_at"], "ALERT:", "; ".join(result["alerts"]))
        sys.exit(1)
    if "--verbose" in sys.argv:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    sys.exit(0)
