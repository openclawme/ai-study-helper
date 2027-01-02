#!/usr/bin/env python3
"""Unit tests for sanitized AI call observability (latency/tokens/errors/cost)."""
import json
import os
import shutil
import sys
import time
import types
from contextlib import closing
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ART = Path(__file__).resolve().parent / ".artifacts" / "ai_observability_unit"
shutil.rmtree(ART, ignore_errors=True)
ART.mkdir(parents=True, exist_ok=True)
os.environ["DEEPSEEK_API_KEY"] = "sk-local-unit-test"
sys.path.insert(0, str(ROOT))
import main  # noqa: E402

main.DB_PATH = str(ART / "obs.db")
main.init_db()
main.AI_COST_INPUT_PER_M = 2.0
main.AI_COST_OUTPUT_PER_M = 8.0
main.AI_COST_CURRENCY = "CNY"
TODAY = datetime.now().strftime("%Y-%m-%d")
checks = 0


def check(name, cond, detail=None):
    global checks
    if not cond:
        raise AssertionError(f"{name}: {detail}")
    checks += 1
    print("ok", name)


def reset_log():
    with closing(main.get_conn()) as conn, conn:
        conn.execute("DELETE FROM ai_call_log")


def install_fake(create_fn):
    fake = types.SimpleNamespace(chat=types.SimpleNamespace(
        completions=types.SimpleNamespace(create=create_fn)))
    old = main._client
    main._client = lambda: fake
    return old


def last_row():
    with closing(main.get_conn()) as conn:
        return dict(conn.execute("SELECT * FROM ai_call_log ORDER BY id DESC LIMIT 1").fetchone())


def usage_resp(content="ok", finish_reason="stop", prompt=100, completion=50, total=150, reasoning=20):
    return types.SimpleNamespace(
        choices=[types.SimpleNamespace(
            finish_reason=finish_reason,
            message=types.SimpleNamespace(content=content))],
        usage=types.SimpleNamespace(
            prompt_tokens=prompt, completion_tokens=completion, total_tokens=total,
            completion_tokens_details=types.SimpleNamespace(reasoning_tokens=reasoning)))


reset_log()
old_client = main._client
try:
    # 1) success records latency/tokens/cost/attempt/model
    def create_ok(**kwargs):
        time.sleep(0.015)
        return usage_resp()
    main._client = lambda: types.SimpleNamespace(chat=types.SimpleNamespace(
        completions=types.SimpleNamespace(create=create_ok)))
    resp = main._ai_chat_create("solution", uid=7, attempt=1, model="m-test", messages=[])
    check("success returns response", resp.choices[0].message.content == "ok")
    r = last_row()
    check("success row fields",
          r["kind"] == "solution" and r["model"] == "m-test" and r["attempt"] == 1
          and r["ok"] == 1 and r["error_type"] == "" and r["stream"] == 0
          and r["prompt_tokens"] == 100 and r["completion_tokens"] == 50
          and r["reasoning_tokens"] == 20 and r["total_tokens"] == 150
          and r["latency_ms"] >= 0 and r["user_id"] == 7, r)
    check("cost estimate formula",
          abs(float(r["estimated_cost"]) - (100 * 2.0 + 50 * 8.0) / 1e6) < 1e-9,
          r["estimated_cost"])

    # 2) retry attempt is preserved
    main._ai_chat_create("variant", uid=7, attempt=2, model="m-test", messages=[])
    r = last_row()
    check("retry attempt recorded", r["attempt"] == 2 and r["kind"] == "variant", r)

    # 3) exception classification + sanitization (no raw message stored)
    cases = [
        (TimeoutError("SECRET_PROMPT_TEXT should never be stored"), "timeout"),
    ]
    class _StatusErr(Exception):
        def __init__(self, status, msg=""):
            super().__init__(msg)
            self.status_code = status
    cases += [
        (_StatusErr(429, "SECRET_RATE_LIMIT"), "rate_limit"),
        (_StatusErr(401, "SECRET_AUTH"), "auth"),
        (_StatusErr(503, "SECRET_SERVER"), "server"),
        (_StatusErr(400, "SECRET_BAD"), "bad_request"),
        (ConnectionError("SECRET_CONN"), "network"),
        (ValueError("SECRET_OTHER"), "other"),
    ]
    for exc, expected in cases:
        def create_err(**kwargs):
            raise exc
        main._client = lambda: types.SimpleNamespace(chat=types.SimpleNamespace(
            completions=types.SimpleNamespace(create=create_err)))
        try:
            main._ai_chat_create("chat", uid=7, attempt=1, model="m-test", messages=[])
            raise AssertionError("expected exception")
        except Exception:
            pass
        r = last_row()
        check(f"error classified {expected}", r["ok"] == 0 and r["error_type"] == expected, r)
        raw = json.dumps(r, ensure_ascii=False, default=str)
        check(f"error sanitized {expected}", "SECRET" not in raw, raw)

    # 4) finish_reason length and empty content classified
    main._client = lambda: types.SimpleNamespace(chat=types.SimpleNamespace(
        completions=types.SimpleNamespace(create=lambda **kw: usage_resp(content="x", finish_reason="length"))))
    main._ai_chat_create("chat", uid=1, attempt=1, messages=[])
    check("length classified", last_row()["ok"] == 0 and last_row()["error_type"] == "length")
    main._client = lambda: types.SimpleNamespace(chat=types.SimpleNamespace(
        completions=types.SimpleNamespace(create=lambda **kw: usage_resp(content="   "))))
    main._ai_chat_create("chat", uid=1, attempt=1, messages=[])
    check("empty classified", last_row()["ok"] == 0 and last_row()["error_type"] == "empty")

    # 5) streaming success captures duration, usage, content
    class FakeStream:
        def __init__(self, events, fail=False):
            self.events = events
            self.fail = fail
            self.closed = False
        def __iter__(self):
            for ev in self.events:
                yield ev
            if self.fail:
                raise TimeoutError("SECRET_STREAM")
        def close(self):
            self.closed = True
    ev1 = types.SimpleNamespace(choices=[types.SimpleNamespace(
        delta=types.SimpleNamespace(content="hello"))], usage=None)
    ev2 = types.SimpleNamespace(choices=[], usage=types.SimpleNamespace(
        prompt_tokens=10, completion_tokens=20, total_tokens=30))
    fake_stream = FakeStream([ev1, ev2])
    main._client = lambda: types.SimpleNamespace(chat=types.SimpleNamespace(
        completions=types.SimpleNamespace(create=lambda **kw: fake_stream)))
    st = main._ai_chat_create("chat", uid=2, attempt=1, stream=True, messages=[])
    got = list(st)
    st.close()
    check("stream yields events", len(got) == 2 and fake_stream.closed)
    r = last_row()
    check("stream row ok + tokens", r["stream"] == 1 and r["ok"] == 1
          and r["prompt_tokens"] == 10 and r["completion_tokens"] == 20
          and r["total_tokens"] == 30, r)

    # cancelled stream (closed before iteration completes)
    fake2 = FakeStream([ev1])
    main._client = lambda: types.SimpleNamespace(chat=types.SimpleNamespace(
        completions=types.SimpleNamespace(create=lambda **kw: fake2)))
    st2 = main._ai_chat_create("chat", uid=2, attempt=1, stream=True, messages=[])
    next(iter(st2))
    st2.close()
    r = last_row()
    check("stream cancelled classified", r["stream"] == 1 and r["ok"] == 0
          and r["error_type"] == "cancelled", r)

    # stream error sanitized
    fake3 = FakeStream([], fail=True)
    main._client = lambda: types.SimpleNamespace(chat=types.SimpleNamespace(
        completions=types.SimpleNamespace(create=lambda **kw: fake3)))
    st3 = main._ai_chat_create("chat", uid=2, attempt=1, stream=True, messages=[])
    try:
        list(st3)
    except TimeoutError:
        pass
    r = last_row()
    check("stream timeout sanitized", r["ok"] == 0 and r["error_type"] == "timeout"
          and "SECRET" not in json.dumps(r, default=str), r)

    # 6) aggregate summary + admin read-only function + sanitized output
    with closing(main.get_conn()) as conn:
        s = main._ai_observability_summary(conn, TODAY)
    check("summary counts", s["calls"] >= 14 and s["errors"] >= 11 and s["ok"] >= 3
          and s["retries"] >= 1 and s["streams"] == 3, s)
    check("summary latency + p95", s["p95_latency_ms"] >= s["p50_latency_ms"]
          and s["avg_latency_ms"] >= 0 and s["max_latency_ms"] >= s["p95_latency_ms"], s)
    check("summary tokens + cost", s["prompt_tokens"] >= 210 and s["completion_tokens"] >= 120
          and s["estimated_cost"] > 0, s)
    kinds = {x["kind"]: x for x in s["by_kind"]}
    check("summary by kind", {"solution", "variant", "chat"} <= set(kinds)
          and kinds["chat"]["errors"] >= 1 and kinds["variant"]["retries"] == 1, kinds)
    errs = {x["error_type"]: x["count"] for x in s["error_types"]}
    check("summary error types", {"timeout", "rate_limit", "auth", "server",
                                  "bad_request", "network", "length", "empty",
                                  "cancelled", "other"} <= set(errs), errs)
    out = main.admin_ai_observability(days=30)
    blob = json.dumps(out, ensure_ascii=False, default=str)
    check("admin observability fields", out["calls"] == s["calls"]
          and out["currency"] == "CNY" and out["price_input_per_m"] == 2.0
          and "by_kind" in out and "error_types" in out, out)
    check("aggregate output sanitized", "SECRET" not in blob, blob[:300])
    # Ensure no prompt/content columns exist in log schema at all
    with closing(main.get_conn()) as conn:
        cols = {r[1] for r in conn.execute("PRAGMA table_info(ai_call_log)")}
    check("schema has no content columns",
          not ({"prompt", "content", "messages", "response", "error_message"} & cols), cols)
finally:
    main._client = old_client
print(f"PASS ai observability test ({checks} checks)")
