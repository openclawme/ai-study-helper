#!/usr/bin/env python3
"""Tests for request_id middleware and structured sanitized logs (no network)."""
import asyncio
import io
import json
import os
import shutil
import sys
import time
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ART = Path(__file__).resolve().parent / ".artifacts" / "request_logging_test"
shutil.rmtree(ART, ignore_errors=True)
ART.mkdir(parents=True, exist_ok=True)
os.environ["DEEPSEEK_API_KEY"] = "sk-local-unit-test"
sys.path.insert(0, str(ROOT))
import main  # noqa: E402
from starlette.requests import Request  # noqa: E402
from starlette.responses import JSONResponse  # noqa: E402

main.DB_PATH = str(ART / "logs.db")
main.init_db()
checks = 0


def check(name, cond, detail=None):
    global checks
    if not cond:
        raise AssertionError(f"{name}: {detail}")
    checks += 1
    print("ok", name, flush=True)


def make_request(headers=None, path="/api/mistakes/123/explain.pdf"):
    raw_headers = [(k.lower().encode(), str(v).encode()) for k, v in (headers or {}).items()]
    scope = {
        "type": "http", "method": "GET", "path": path, "raw_path": path.encode(),
        "query_string": b"token=SECRET_QUERY&q=private", "headers": raw_headers,
        "scheme": "https", "server": ("test", 443), "client": ("127.0.0.1", 1234),
        "state": {},
    }
    return Request(scope)


def json_lines(buf):
    out = []
    for line in buf.getvalue().splitlines():
        line = line.strip()
        if line.startswith("{"):
            try:
                out.append(json.loads(line))
            except Exception:
                pass
    return out


# 1) request id validation / generation
check("valid request id preserved", main._new_request_id("trace-abc-12345") == "trace-abc-12345")
bad1 = main._new_request_id("bad id!!")
bad2 = main._new_request_id("x" * 100)
check("invalid/long request id regenerated",
      bad1.startswith("req_") and len(bad1) == 20
      and bad2.startswith("req_") and len(bad2) == 20, (bad1, bad2))
check("empty request id regenerated", main._new_request_id(None).startswith("req_"))

# 2) normal request: header + structured log, no query/leak
buf = io.StringIO()
async def call_ok(req):
    req.state.uid = 7
    return JSONResponse({"ok": True}, status_code=200)

req = make_request({"X-Request-ID": "trace-ok-12345"})
with redirect_stdout(buf):
    resp = asyncio.run(main.request_context_middleware(req, call_ok))
logs = json_lines(buf)
http_logs = [x for x in logs if x.get("event") == "http_request"]
check("response carries request id header",
      resp.status_code == 200 and resp.headers.get("X-Request-ID") == "trace-ok-12345",
      dict(resp.headers))
check("structured http log emitted with request id",
      len(http_logs) == 1 and http_logs[0].get("request_id") == "trace-ok-12345"
      and http_logs[0].get("status") == 200 and http_logs[0].get("method") == "GET"
      and http_logs[0].get("path") == "/api/mistakes/123/explain.pdf"
      and http_logs[0].get("uid") == 7 and http_logs[0].get("latency_ms", -1) >= 0, http_logs)
raw_logs = buf.getvalue()
check("access log excludes query/secret",
      "SECRET_QUERY" not in raw_logs and "private" not in raw_logs and "token=" not in raw_logs,
      raw_logs[:300])

# 3) invalid incoming id is replaced
buf = io.StringIO()
req = make_request({"X-Request-ID": "bad id!!"})
with redirect_stdout(buf):
    resp = asyncio.run(main.request_context_middleware(req, call_ok))
rid = resp.headers.get("X-Request-ID", "")
check("invalid incoming request id replaced", rid.startswith("req_") and len(rid) == 20, rid)
check("log uses generated request id",
      json_lines(buf)[-1].get("request_id") == rid, json_lines(buf)[-1])

# 4) error injection: unhandled exception -> 500 JSON + correlated log, no raw error leaked
buf = io.StringIO()
async def call_boom(req):
    raise RuntimeError("SECRET_RAW_ERROR_should_not_log")

req = make_request({"X-Request-ID": "trace-boom-12345"})
with redirect_stdout(buf):
    resp = asyncio.run(main.request_context_middleware(req, call_boom))
body = json.loads(resp.body.decode("utf-8"))
logs = json_lines(buf)
elog = [x for x in logs if x.get("event") == "http_request"]
check("error injection returns 500 with request id",
      resp.status_code == 500 and resp.headers.get("X-Request-ID") == "trace-boom-12345"
      and body.get("request_id") == "trace-boom-12345" and "detail" in body, body)
check("error log correlated + sanitized",
      len(elog) == 1 and elog[0].get("request_id") == "trace-boom-12345"
      and elog[0].get("status") == 500 and elog[0].get("error_type") == "RuntimeError"
      and "SECRET_RAW_ERROR" not in buf.getvalue(), elog)

# 5) _log_structured sanitizes newlines/length and injects request_id
buf = io.StringIO()
tok = main._request_id_ctx.set("trace-helper-123")
try:
    with redirect_stdout(buf):
        main._log_structured("probe", note="line1\nline2\r\n" + "x" * 500, count=2)
finally:
    main._request_id_ctx.reset(tok)
rec = json_lines(buf)[-1]
check("structured helper injects request_id + cleans strings",
      rec.get("request_id") == "trace-helper-123" and rec.get("event") == "probe"
      and "\n" not in rec.get("note", "") and len(rec.get("note", "")) <= 300
      and rec.get("count") == 2, rec)

# 6) AI call observation log is correlatable by request_id and stores no content
buf = io.StringIO()
tok = main._request_id_ctx.set("trace-ai-12345")
try:
    with redirect_stdout(buf):
        main._record_ai_call("chat", 5, 1, "m-test", False, time.time() - 0.01,
                             False, "timeout", None)
finally:
    main._request_id_ctx.reset(tok)
ai_logs = [x for x in json_lines(buf) if x.get("event") == "ai_call"]
check("ai_call structured log correlated",
      len(ai_logs) == 1 and ai_logs[0].get("request_id") == "trace-ai-12345"
      and ai_logs[0].get("kind") == "chat" and ai_logs[0].get("error_type") == "timeout"
      and ai_logs[0].get("ok") is False and "SECRET" not in buf.getvalue(), ai_logs)

print(f"PASS request logging test ({checks} checks)")
