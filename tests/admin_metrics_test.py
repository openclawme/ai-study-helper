#!/usr/bin/env python3
"""Tests for admin system metrics endpoint (requests/p95/5xx/AI/upload/store/backup)."""
import json
import os
import shutil
import sys
import time
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ART = Path(__file__).resolve().parent / ".artifacts" / "admin_metrics_test"
shutil.rmtree(ART, ignore_errors=True)
ART.mkdir(parents=True, exist_ok=True)
os.environ["DEEPSEEK_API_KEY"] = "sk-local-unit-test"
sys.path.insert(0, str(ROOT))
import main  # noqa: E402

main.DB_PATH = str(ART / "metrics.db")
main.init_db()
now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
today = datetime.now().strftime("%Y-%m-%d")
checks = 0


def check(name, cond, detail=None):
    global checks
    if not cond:
        raise AssertionError(f"{name}: {detail}")
    checks += 1
    print("ok", name)


with closing(main.get_conn()) as conn:
    cols = {r[1] for r in conn.execute("PRAGMA table_info(request_log)")}
check("request_log schema has no sensitive columns",
      {"request_id", "method", "path", "status", "latency_ms", "uid", "error_type"} <= cols
      and not ({"query", "body", "headers", "cookie", "ip"} & cols), cols)

# Static asset paths are skipped by request metric recorder.
main._record_request_metric("rid-static", "GET", "/vendor/katex/katex.min.js", 200, 5, 0)
with closing(main.get_conn()) as conn:
    n = conn.execute("SELECT COUNT(*) FROM request_log").fetchone()[0]
check("static asset metric skipped", n == 0, n)

# Seed request_log with deterministic latencies/statuses.
req_rows = []
for i in range(1, 101):
    req_rows.append((now, today, f"rid-ok-{i}", "GET", "/api/mistakes", 200, i, 7, ""))
for i in range(1, 6):
    req_rows.append((now, today, f"rid-err-{i}", "POST", "/api/upload", 500, 100 + i, 7, "RuntimeError"))
for i in range(1, 4):
    req_rows.append((now, today, f"rid-404-{i}", "GET", "/login", 404, 10 + i, 0, ""))
with closing(main.get_conn()) as conn, conn:
    conn.executemany(
        "INSERT INTO request_log (created_at, day, request_id, method, path, status,"
        " latency_ms, uid, error_type) VALUES (?,?,?,?,?,?,?,?,?)", req_rows)
    # Seed AI call log + store orders with sensitive token/raw to verify aggregate redaction.
    conn.execute(
        "INSERT INTO ai_call_log (created_at, day, user_id, kind, model, attempt, stream,"
        " ok, error_type, latency_ms, prompt_tokens, completion_tokens, reasoning_tokens,"
        " total_tokens, estimated_cost) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (now, today, 7, "chat", "deepseek-flash", 1, 0, 0, "timeout", 900, 100, 20, 5, 120, 0.00036))
    conn.execute(
        "INSERT INTO store_orders (user_id, sku, purchase_token, kind, status, verified, created_at, raw)"
        " VALUES (?,?,?,?,?,?,?,?)",
        (7, "gcl_pro_monthly", "collections:SECRET_TOKEN_ABC", "subscription",
         "granted", 1, now, '{"raw":"SECRET_RAW_ORDER"}'))
    conn.execute(
        "INSERT INTO store_orders (user_id, sku, purchase_token, kind, status, verified, created_at, raw)"
        " VALUES (?,?,?,?,?,?,?,?)",
        (8, "gcl_boost", "collections:SECRET_TOKEN_DEF", "boost",
         "granted", 0, now, '{"raw":"SECRET_RAW_ORDER"}'))
    conn.execute(
        "INSERT INTO store_orders (user_id, sku, purchase_token, kind, status, verified, created_at, raw)"
        " VALUES (?,?,?,?,?,?,?,?)",
        (8, "gcl_boost", "verified:failed-token", "boost",
         "failed", 0, now, '{"raw":"SECRET_RAW_ORDER"}'))

# Upload jobs snapshot (in-memory).
old_jobs = dict(main.UPLOAD_JOBS)
old_q = main._UPLOAD_QUEUE
try:
    with main._UPLOAD_JOBS_LOCK:
        main.UPLOAD_JOBS.clear()
        main.UPLOAD_JOBS.update({
            "j1": {"status": "processing", "created_at": time.time() - 30},
            "j2": {"status": "queued", "created_at": time.time() - 5},
            "j3": {"status": "done", "created_at": time.time() - 60},
            "j4": {"status": "error", "created_at": time.time() - 50},
        })
    # backup status file: fresh
    status_path = ART / "backup_status.json"
    os.environ["BACKUP_STATUS_FILE"] = str(status_path)
    status_path.write_text(json.dumps({
        "last_db_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "last_db_file": "mistakes_20270102_031703.db",
        "last_db_size": 724992,
        "last_media_at": "2027-01-01T03:23:00+08:00",
    }), encoding="utf-8")
    m = main._admin_system_metrics(days=7)
    r = m["requests"]
    check("request summary counts",
          r["total"] == 108 and r["ok"] == 100 and r["errors_5xx"] == 5
          and r["errors_4xx"] == 3, r)
    check("request latency p50/p95/p99/max",
          r["p50_latency_ms"] >= 50 and r["p95_latency_ms"] >= 95
          and r["p99_latency_ms"] >= 99 and r["max_latency_ms"] == 105, r)
    check("request breakdowns",
          any(x["status"] == 500 and x["n"] == 5 for x in r["by_status"])
          and any(x["path"] == "/api/upload" and x["errors_5xx"] == 5 for x in r["by_path"])
          and len(r["by_day"]) == 1, r)
    api = m["api_requests"]
    check("api subset excludes pages", api["total"] == 105 and api["errors_5xx"] == 5, api)
    check("upload requests summary",
          m["uploads"]["requests"]["total"] == 5 and m["uploads"]["requests"]["errors_5xx"] == 5,
          m["uploads"]["requests"])
    uj = m["uploads"]["jobs"]
    check("upload job snapshot",
          uj["tracked"] == 4 and uj["processing"] == 1 and uj["queued"] == 1
          and uj["done"] == 1 and uj["error"] == 1 and uj["oldest_active_age_s"] >= 25, uj)
    ai = m["ai"]
    check("ai metrics embedded", ai["calls"] >= 1 and ai["errors"] >= 1
          and ai["estimated_cost"] > 0, ai)
    st = m["store"]
    check("store aggregates",
          st["orders_total"] == 3 and st["orders_granted"] == 2
          and st["orders_verified"] == 1 and st["orders_unverified"] == 1
          and any(x["status"] == "failed" for x in st["by_status"])
          and any(x["sku"] == "gcl_boost" and x["n"] == 2 for x in st["by_sku"]), st)
    b = m["backups"]
    check("backup metrics fresh status",
          b["status"] == "ok" and b["stale"] is False and b["source"] == "status_file"
          and b["last_db_file"] == "mistakes_20270102_031703.db"
          and b["last_db_size"] == 724992 and b["age_hours"] is not None
          and b["last_media_at"].startswith("2027-01-01"), b)
    blob = json.dumps(m, ensure_ascii=False)
    check("metrics output sanitized",
          "SECRET_TOKEN" not in blob and "SECRET_RAW_ORDER" not in blob
          and "purchase_token" not in blob and "raw" not in {k for k in m["store"]}, blob[:400])
    # stale backup status
    status_path.write_text(json.dumps({
        "last_db_at": (datetime.now() - timedelta(hours=48)).astimezone().isoformat(timespec="seconds"),
        "last_db_file": "old.db", "last_db_size": 1,
    }), encoding="utf-8")
    b2 = main._backup_metrics()
    check("backup metrics stale status",
          b2["status"] == "stale" and b2["stale"] is True and b2["age_hours"] >= 47, b2)
finally:
    with main._UPLOAD_JOBS_LOCK:
        main.UPLOAD_JOBS.clear()
        main.UPLOAD_JOBS.update(old_jobs)
    os.environ.pop("BACKUP_STATUS_FILE", None)

print(f"PASS admin metrics test ({checks} checks)")
