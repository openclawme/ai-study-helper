#!/usr/bin/env python3
"""Comprehensive API/integration test for the local isolated test server.

Run after starting api_test_server.py on 127.0.0.1:8011.
No production data, credentials, or real AI/SMS/email calls are used.
"""
import io
import json
import os
import re
import sqlite3
import time
import zipfile

import requests
from PIL import Image, ImageDraw

from pathlib import Path

BASE = os.environ.get("GCL_TEST_BASE", "http://127.0.0.1:8011")
TEST_DIR = str(Path(os.environ.get(
    "GCL_TEST_DIR", Path(__file__).resolve().parent / ".artifacts"
)).resolve())
LOG = os.path.join(TEST_DIR, "server.log")
OUTBOX = os.path.join(TEST_DIR, "outbox.jsonl")
DB = os.path.join(TEST_DIR, "api.db")
ADMIN_PASS = os.environ.get("GCL_TEST_ADMIN_PASS", "AdminTest-2026!")
PASSWORD = "Passw0rd!2026"
NEW_PASSWORD = "NewPassw0rd!2026"
results = []


def check(name, cond, detail=None):
    results.append({"name": name, "ok": bool(cond), "detail": detail})
    if not cond:
        raise AssertionError(f"{name}: {detail}")
    print("ok", name)


def req(session, method, path, **kw):
    r = session.request(method, BASE + path, timeout=30, **kw)
    return r


def json_req(session, method, path, expect=200, **kw):
    r = req(session, method, path, **kw)
    if r.status_code != expect:
        raise AssertionError(f"{method} {path}: {r.status_code} {r.text[:500]}")
    if "application/json" in r.headers.get("content-type", ""):
        return r.json()
    return r.text


def log_mark():
    try:
        return len(open(LOG, "r", encoding="utf-8", errors="replace").read())
    except FileNotFoundError:
        return 0


def sms_code(purpose, mark, timeout=8):
    end = time.time() + timeout
    while time.time() < end:
        text = open(LOG, "r", encoding="utf-8", errors="replace").read()[mark:]
        lines = [l for l in text.splitlines() if "[SMS-MOCK]" in l and purpose in l]
        for line in reversed(lines):
            m = re.search(r"code=(\d{6})", line)
            if m:
                return m.group(1)
        time.sleep(0.15)
    raise AssertionError(f"SMS code not found for {purpose}; log tail: {text[-1000:]}")


def mail_mark():
    try:
        return len(open(OUTBOX, "r", encoding="utf-8", errors="replace").read())
    except FileNotFoundError:
        return 0


def mail_code(to, mark, timeout=8):
    end = time.time() + timeout
    while time.time() < end:
        text = open(OUTBOX, "r", encoding="utf-8", errors="replace").read()[mark:]
        for line in reversed(text.splitlines()):
            try:
                o = json.loads(line)
            except Exception:
                continue
            if o.get("to") != to:
                continue
            body = o.get("body", "")
            m = re.search(r"(?:验证码|code)[^0-9]{0,10}([0-9]{6})", body, re.I)
            if not m:
                m = re.search(r"\b([0-9]{6})\b", body)
            if m:
                return m.group(1)
        time.sleep(0.15)
    raise AssertionError(f"mail code not found for {to}; tail: {text[-1000:]}")


def register_phone(phone, username, password=PASSWORD):
    s = requests.Session()
    mark = log_mark()
    r = json_req(s, "POST", "/api/register", json={
        "username": username, "password": password, "phone": phone, "email": ""
    })
    check("register phone starts code flow", r.get("ok") and r.get("channel") == "sms", r)
    code = sms_code("signup", mark)
    r = json_req(s, "POST", "/api/register/verify", json={"username": username, "code": code})
    check("register phone verify", r.get("ok") and r.get("username") == username, r)
    r = json_req(s, "GET", "/api/session")
    check("register phone session", r.get("ok") and r.get("username") == username, r)
    return s


def register_email(email, username, password=PASSWORD):
    s = requests.Session()
    mark = mail_mark()
    r = json_req(s, "POST", "/api/register", json={
        "username": username, "password": password, "phone": "", "email": email
    })
    check("register email starts code flow", r.get("ok") and r.get("channel") == "email", r)
    code = mail_code(email, mark)
    r = json_req(s, "POST", "/api/register/verify", json={"username": username, "code": code})
    check("register email verify", r.get("ok") and r.get("username") == username, r)
    return s


def login(username, password=PASSWORD, expect=200):
    s = requests.Session()
    r = req(s, "POST", "/api/login", json={"username": username, "password": password})
    if r.status_code != expect:
        raise AssertionError(f"login {username}: {r.status_code} {r.text[:300]}")
    return s


def upload_image(s, mode, subject="数学"):
    im = Image.new("RGB", (900, 700), "white")
    d = ImageDraw.Draw(im)
    d.text((30, 30), "1+1=2", fill="black")
    buf = io.BytesIO()
    im.save(buf, format="JPEG", quality=88)
    r = req(s, "POST", "/api/upload",
            files={"file": ("test.jpg", buf.getvalue(), "image/jpeg")},
            data={"subject": subject, "mode": mode})
    if r.status_code != 200:
        raise AssertionError(f"upload {mode}: {r.status_code} {r.text[:500]}")
    job = r.json()["job_id"]
    end = time.time() + 20
    while time.time() < end:
        d = json_req(s, "GET", f"/api/upload/jobs/{job}")
        if d.get("status") in ("done", "error"):
            check(f"upload {mode} job done", d["status"] == "done",
                  {"status": d.get("status"), "error": d.get("error")})
            return d
        time.sleep(0.25)
    raise AssertionError("upload job timeout")


def parse_sse(text):
    out = []
    for line in text.splitlines():
        if not line.startswith("data:"):
            continue
        try:
            out.append(json.loads(line[5:].strip()))
        except Exception:
            pass
    return out


def main():
    public = requests.Session()

    # ---------- public / static ----------
    r = public.get(BASE + "/", allow_redirects=False, timeout=10)
    check("root redirects to login", r.status_code == 302 and "/login" in r.headers.get("location", ""), r.status_code)
    r = public.get(BASE + "/login", timeout=10)
    check("login page", r.status_code == 200 and "pw-toggle" in r.text and "忘记密码" in r.text, r.status_code)
    rp = public.get(BASE + "/login", headers={"X-Request-ID": "it-req-12345678"}, timeout=10)
    check("request id header echoed",
          rp.status_code == 200 and rp.headers.get("x-request-id") == "it-req-12345678",
          rp.headers.get("x-request-id"))
    rp2 = public.get(BASE + "/login", headers={"X-Request-ID": "bad id!!"}, timeout=10)
    rid2 = rp2.headers.get("x-request-id", "")
    check("invalid request id replaced with generated",
          rid2.startswith("req_") and len(rid2) == 20, rid2)
    check("csp allows store payment", "https://store.microsoft.com" in r.headers.get("content-security-policy", ""),
          r.headers.get("content-security-policy", "")[:200])
    for path, must in [
        ("/privacy", "隐私"), ("/privacy/en", "Privacy"), ("/manifest.webmanifest", "name"),
        ("/sw.js", "gcl-shell-v9"), ("/i18n.js", "I18N"), ("/offline.html", "离线"),
        ("/favicon.svg", "<svg"), ("/pwa-icon-192.png", ""), ("/admin", "管理员"),
        ("/download/poster-50x80.jpg", ""),
        ("/download/MyAIErrorNotebook-1.0.2.msixbundle", ""),
        ("/i18n/locales/en-US.json", "messages"),
    ]:
        r = public.get(BASE + path, timeout=20)
        check("public " + path, r.status_code == 200 and (not must or must in r.text), r.status_code)
    r = public.get(BASE + "/paper", allow_redirects=False, timeout=10)
    check("paper redirects", r.status_code in (302, 307), r.status_code)
    j = json_req(public, "GET", "/api/sms_policy")
    check("sms policy mock", j.get("sms_ready") and j.get("mock") is True, j)
    j = json_req(public, "GET", "/api/mail_policy")
    check("mail policy mocked", j.get("mail_ready") is True, j)
    json_req(public, "GET", "/api/signup_policy")

    # ---------- registration ----------
    user1 = register_phone("13800000001", "apitest1")
    user2 = register_email("apitest2@example.com", "apitest2")
    user3 = register_email("apitest3@example.com", "apitest3")
    user4 = register_email("apitest4@example.com", "apitest4")

    # duplicate username / email
    json_req(public, "POST", "/api/register", expect=409, json={
        "username": "apitest1", "password": PASSWORD, "phone": "13800000009", "email": ""
    })

    # wrong login, logout, session
    login("apitest1", "wrong-password", expect=401)
    json_req(user1, "POST", "/api/logout")
    r = req(user1, "GET", "/api/session")
    check("logout clears session", r.status_code == 401, r.status_code)
    user1 = login("apitest1")
    r = json_req(user1, "GET", "/api/session")
    check("login session", r.get("username") == "apitest1", r)
    r = json_req(user1, "GET", "/api/quota")
    check("quota starts free", r.get("store_mode") and r["quota"]["total"]["q"] == 500, r)

    # password change + reset back
    old_session = login("apitest1")
    json_req(user1, "POST", "/api/password", expect=401, json={"old": "bad", "new": NEW_PASSWORD})
    json_req(user1, "POST", "/api/password", json={"old": PASSWORD, "new": NEW_PASSWORD})
    r = req(old_session, "GET", "/api/session")
    check("old session invalid after password change", r.status_code == 401, r.status_code)
    r = json_req(user1, "GET", "/api/session")
    check("current session renewed after password change", r.get("username") == "apitest1", r)
    user1 = login("apitest1", NEW_PASSWORD)
    check("password changed", True)
    json_req(user1, "POST", "/api/password", json={"old": NEW_PASSWORD, "new": PASSWORD})
    user1 = login("apitest1", PASSWORD)

    # reset via SMS (clear the signup throttle first; the reset path is what we test here)
    with sqlite3.connect(DB) as c:
        c.execute("DELETE FROM mail_log")
    pre_reset_session = login("apitest1", PASSWORD)
    mark = log_mark()
    j = json_req(public, "POST", "/api/reset/request", json={"account": "13800000001"})
    check("reset request generic", j.get("channel") == "sms", j)
    code = sms_code("reset", mark)
    r = json_req(public, "POST", "/api/reset/do", json={
        "account": "13800000001", "code": code, "new": NEW_PASSWORD
    })
    check("reset via sms", r.get("ok"), r)
    r = req(pre_reset_session, "GET", "/api/session")
    check("old session invalid after reset", r.status_code == 401, r.status_code)
    login("apitest1", NEW_PASSWORD)
    login("apitest1", PASSWORD, expect=401)
    user1 = login("apitest1", NEW_PASSWORD)
    json_req(user1, "POST", "/api/password", json={"old": NEW_PASSWORD, "new": PASSWORD})
    user1 = login("apitest1", PASSWORD)

    # bind phone for email user2
    mark = log_mark()
    j = json_req(user2, "POST", "/api/phone/bind/request", json={"phone": "13800000002"})
    check("bind request", j.get("ok"), j)
    code = sms_code("bind", mark)
    j = json_req(user2, "POST", "/api/phone/bind/verify", json={
        "phone": "13800000002", "code": code
    })
    check("bind verify", j.get("ok"), j)

    # ---------- uploads ----------
    jobs = {}
    for mode, label in [("mistake", "mistake"), ("classic", "classic"), ("grade", "grade")]:
        j = upload_image(user1, mode)
        items = j.get("items") or []
        check(f"upload {label} item count", len(items) == 1, j)
        it = items[0]
        jobs[mode] = it
        if mode == "grade":
            check("upload grade flag", it.get("graded") == 1, it)
        else:
            check(f"upload {label} kind", it.get("kind") == mode and it.get("graded") == 0, it)
        check(f"upload {label} media", bool(it.get("orig_url") and it.get("clean_url")), it)

    # document upload (text -> stub returns 2 problems)
    doc = "1. 已知 x+1=2，求 x。\n2. 已知 x-1=2，求 x。".encode()
    r = user1.post(BASE + "/api/upload_doc",
                   files={"file": ("worksheet.txt", doc, "text/plain")},
                   data={"subject": "数学", "mode": "mistake"}, timeout=30)
    check("doc upload status", r.status_code == 200, r.status_code)
    events = parse_sse(r.text)
    done = next((e for e in events if e.get("type") == "done"), None)
    check("doc upload done", done is not None and len(done.get("created", [])) == 2, events[-5:])

    # invalid uploads
    json_req(user1, "POST", "/api/upload", expect=400,
             files={"file": ("x.txt", b"x", "text/plain")},
             data={"subject": "not-a-subject", "mode": "mistake"})
    json_req(user1, "POST", "/api/upload", expect=400,
             files={"file": ("empty.jpg", b"", "image/jpeg")}, data={"subject": "数学"})

    # ---------- list / stats / media ----------
    lst = json_req(user1, "GET", "/api/mistakes")
    items = lst["items"]
    check("list has all uploads", len(items) == 5, {"count": len(items)})
    for kind in ("mistake", "classic"):
        got = json_req(user1, "GET", f"/api/mistakes?kind={kind}")["items"]
        check("list filter " + kind, got and all(x["kind"] == kind and not x["graded"] for x in got), len(got))
    graded = json_req(user1, "GET", "/api/mistakes?kind=graded")["items"]
    check("list filter graded", graded and all(x["graded"] == 1 for x in graded), len(graded))
    got = json_req(user1, "GET", "/api/mistakes?subject=数学")["items"]
    check("list filter subject", got and all(x["subject"] == "数学" for x in got), len(got))
    search_res = json_req(user1, "GET", "/api/mistakes?q=测试题干")
    got = search_res["items"]
    check("list search", got, len(got))
    check("list search via fts5", search_res.get("search_mode") == "fts5",
          search_res.get("search_mode"))
    got = json_req(user1, "GET", "/api/mistakes?order=time_asc")["items"]
    check("list order", got[0]["id"] <= got[-1]["id"], [x["id"] for x in got[:2]])

    stats = json_req(user1, "GET", "/api/stats")
    check("stats total", stats["total"] == 5 and stats["trash"] == 0, stats)
    check("stats graded", stats["by_kind"]["graded"] >= 1, stats["by_kind"])
    check("stats rhythm fields",
          stats.get("week_added", 0) >= 5 and stats.get("streak_days", 0) >= 1
          and stats.get("week_active_days", 0) >= 1 and "mastered" in stats, stats)
    check("stats learning summary",
          isinstance(stats.get("learning"), dict)
          and "concepts" in stats["learning"] and "target_retention" in stats["learning"],
          stats.get("learning"))

    target = next(x for x in items if x.get("orig_url"))
    mid = target["id"]
    for path in (target["orig_url"], target["clean_url"], f"/media/thumb/{mid}"):
        r = user1.get(BASE + path, timeout=10)
        check("media " + path, r.status_code == 200 and r.content, r.status_code)
    json_req(user2, "GET", f"/media/origin/{mid}", expect=404)
    json_req(user2, "GET", f"/media/orig/../../main.py", expect=404)

    # 旋转照片：原图/去红笔图一起转，并换 URL 版本号绕开图片缓存
    before_img = Image.open(io.BytesIO(user1.get(BASE + target["orig_url"]).content))
    before_size = before_img.size
    rot = json_req(user1, "POST", f"/api/mistakes/{mid}/rotate", json={"degrees": 90})
    check("rotate mistake", rot.get("ok") and rot.get("item", {}).get("img_rev") == 1
          and "?v=1" in rot["item"]["orig_url"], rot)
    after_img = Image.open(io.BytesIO(user1.get(BASE + rot["item"]["orig_url"]).content))
    check("rotate swaps dimensions", after_img.size == (before_size[1], before_size[0]),
          {"before": before_size, "after": after_img.size})
    json_req(user2, "POST", f"/api/mistakes/{mid}/rotate", expect=404, json={"degrees": 90})
    json_req(user1, "POST", f"/api/mistakes/{mid}/rotate", expect=400, json={"degrees": 45})

    # due scheduling
    with sqlite3.connect(DB) as c:
        c.execute("UPDATE mistakes SET review_due_at='2020-01-01' WHERE id=?", (mid,))
    due = json_req(user1, "GET", "/api/mistakes?due=true")["items"]
    check("due filter", any(x["id"] == mid for x in due), len(due))

    # patch
    j = json_req(user1, "PATCH", f"/api/mistakes/{mid}", json={"subject": "物理", "kind": "classic"})
    check("patch mistake", j.get("ok"), j)
    j = json_req(user1, "PATCH", f"/api/mistakes/{mid}", expect=400, json={"kind": "bad"})
    j = json_req(user1, "PATCH", f"/api/mistakes/{mid}", json={"error_tags": ["concept", "calculation"]})
    check("mistake error tags", j.get("ok") and j.get("error_tags") == ["concept", "calculation"], j)
    json_req(user1, "PATCH", f"/api/mistakes/{mid}", expect=400, json={"error_tags": ["nope"]})
    got = json_req(user1, "GET", "/api/mistakes?error_tag=calculation")["items"]
    check("list filter error tag", [x["id"] for x in got] == [mid], [x["id"] for x in got])
    json_req(user1, "GET", "/api/mistakes?error_tag=nope", expect=400)
    got = json_req(user1, "GET", "/api/mistakes", params={"tag": "数学-测试考点"})["items"]
    check("list filter tag exact", len(got) == 5, len(got))
    got = json_req(user1, "GET", "/api/mistakes?has_solution=false")["items"]
    check("list filter has_solution=false", len(got) == 5, len(got))
    got = json_req(user1, "GET", "/api/mistakes?mastered=false")["items"]
    check("list filter mastered=false", len(got) == 5, len(got))
    json_req(user1, "PATCH", f"/api/mistakes/{mid}", json={"subject": "数学", "kind": "mistake"})

    # ---------- variant / review / chat ----------
    j = json_req(user1, "POST", f"/api/variant/{mid}")
    check("variant generated", j.get("ok") and j.get("variant_q"), j)
    j = json_req(user1, "POST", f"/api/variant/{mid}")
    check("variant cached", j.get("cached") is True, j)
    j = json_req(user1, "POST", f"/api/mistakes/{mid}/review",
                 json={"result": "right", "confidence": "high",
                       "hint_level": 2, "time_spent_ms": 9000, "source": "variant"})
    check("review right", j.get("ok") and j.get("stage", 0) >= 1 and j.get("next_due"), j)
    check("review right schedules by stability",
          j.get("stability", 0) > 0 and j.get("interval_days", 0) >= 3, j)
    with sqlite3.connect(DB) as c:
        ev = c.execute(
            "SELECT hint_level, attempt_index, time_spent_ms, review_plan_date, prompt_version"
            " FROM learning_events WHERE mistake_id=? AND result='right'"
            " ORDER BY id DESC LIMIT 1", (mid,)).fetchone()
    check("review event analytics fields",
          ev is not None and ev[0] == 2 and ev[1] == 1 and ev[2] == 9000
          and bool(ev[3]) and ev[4] == "review_v1", ev)
    j = json_req(user1, "POST", f"/api/mistakes/{mid}/review", json={"result": "wrong", "confidence": "low"})
    check("review wrong resets", j.get("stage") == 0 and j.get("interval_days") == 1, j)
    j = json_req(user1, "POST", f"/api/mistakes/{mid}/ai-feedback",
                 json={"target": "solution", "reason": "wrong_answer", "detail": "API 测试反馈"})
    check("ai feedback api", j.get("ok") and j.get("id"), j)
    json_req(user2, "POST", f"/api/mistakes/{mid}/ai-feedback", expect=404,
             json={"target": "solution", "reason": "wrong_answer"})
    json_req(user1, "POST", f"/api/mistakes/{mid}/ai-feedback", expect=400,
             json={"target": "bad_target", "reason": "other"})
    json_req(user1, "POST", f"/api/mistakes/{mid}/review", expect=400, json={"result": "bad"})
    json_req(user1, "POST", f"/api/mistakes/{mid}/review", expect=400,
             json={"result": "right", "confidence": "bad"})
    ls = json_req(user1, "GET", "/api/learning/summary")
    check("learning summary api",
          ls.get("concept_count", 0) >= 1 and isinstance(ls.get("concepts"), list)
          and ls.get("reviewed_7d", 0) >= 2, ls)
    check("learning summary error tags",
          any(x.get("tag") == "concept" and x.get("count", 0) >= 1 for x in ls.get("error_tags", [])), ls)

    j = json_req(user1, "POST", "/api/chat", json={
        "id": mid, "message": "请提示我第一步", "mode": "guide"
    })
    check("post chat", "测试讲解" in j.get("reply", "") and j.get("messages"), j)
    j = json_req(user1, "GET", f"/api/chat/{mid}")
    check("get chat", len(j.get("messages", [])) >= 2, len(j.get("messages", [])))
    with sqlite3.connect(DB) as c:
        gev = c.execute(
            "SELECT hint_level, attempt_index, source FROM learning_events"
            " WHERE mistake_id=? AND event_type='guide_message' ORDER BY id DESC LIMIT 1",
            (mid,)).fetchone()
    check("guide chat records hint level", gev is not None and gev[0] == 1 and gev[2] == "guide", gev)
    j = json_req(user2, "GET", f"/api/chat/{mid}", expect=404)

    r = user1.post(BASE + "/api/chat/stream", json={
        "id": 0, "message": "什么是勾股定理？", "mode": "full"
    }, timeout=30)
    check("chat stream status", r.status_code == 200, r.status_code)
    ev = parse_sse(r.text)
    check("chat stream done", any(e.get("type") == "done" for e in ev) and any(e.get("type") == "delta" for e in ev), ev[-3:])

    r = user1.post(BASE + "/api/chat/stream", json={
        "id": mid, "message": "请画一个动画", "mode": "full", "want_anim": True
    }, timeout=30)
    ev = parse_sse(r.text)
    anim = next((e for e in ev if e.get("type") == "anim"), None)
    check("animation event", anim is not None, ev[-4:])
    if anim:
        r = user1.get(BASE + anim["url"], timeout=10)
        check("animation served", r.status_code == 200 and "sandbox" in r.headers.get("content-security-policy", ""), r.status_code)

    json_req(user1, "DELETE", f"/api/chat/{mid}")
    j = json_req(user1, "GET", f"/api/chat/{mid}")
    check("clear chat", j.get("messages") == [], j)

    # ---------- data portability export ----------
    r = user1.get(BASE + "/api/account/export", timeout=60)
    check("account export status", r.status_code == 200 and r.headers.get("content-type", "").startswith("application/zip"),
          {"status": r.status_code, "ct": r.headers.get("content-type"), "len": len(r.content)})
    zf = zipfile.ZipFile(io.BytesIO(r.content))
    names = set(zf.namelist())
    exported = json.loads(zf.read("data.json").decode("utf-8"))
    check("account export contents",
          "data.json" in names and exported.get("format") == "gcl-account-export-v1"
          and exported.get("account", {}).get("username") == "apitest1"
          and len(exported.get("mistakes", [])) >= 5
          and any(m.get("error_tags") == ["concept", "calculation"] for m in exported.get("mistakes", [])),
          {"names": sorted(names)[:8], "mistakes": len(exported.get("mistakes", []))})
    check("account export has media", any(n.startswith("media/") for n in names), sorted(names)[:12])
    check("account export cross-user isolated",
          "apitest2" not in json.dumps(exported, ensure_ascii=False), None)

    # ---------- guest trial / quick register / OTP login ----------
    def tiny_upload_bytes():
        im = Image.new("RGB", (640, 480), "white")
        d = ImageDraw.Draw(im)
        d.text((30, 30), "1+1=2", fill="black")
        b = io.BytesIO(); im.save(b, format="JPEG", quality=85)
        return b.getvalue()

    g = requests.Session()
    j = json_req(g, "POST", "/api/guest", json={})
    check("guest created", j.get("ok") and j.get("is_guest") is True
          and str(j.get("username", "")).startswith("u_"), j)
    guest_name = j.get("username")
    guest_token = j.get("guest_token") or ""
    check("guest resume token issued", len(guest_token) > 20, len(guest_token))
    # 同一台机器退出登录后点「先体验」，应恢复同一个体验账号
    g_resume = requests.Session()
    jr = json_req(g_resume, "POST", "/api/guest/resume", json={"token": guest_token})
    check("guest resume same account",
          jr.get("ok") and jr.get("username") == guest_name
          and jr.get("is_guest") is True and jr.get("resumed") is True, jr)
    r = g_resume.post(BASE + "/api/guest/resume",
                      json={"token": "guest.1.9999999999.0.deadbeef"}, timeout=30)
    check("guest resume rejects bad token", r.status_code == 401, r.status_code)
    sess = json_req(g, "GET", "/api/session")
    check("guest session", sess.get("is_guest") is True
          and (sess.get("guest_limits") or {}).get("q") == 5
          and bool(sess.get("guest_token")), sess)
    gj = upload_image(g, "mistake")
    check("guest upload works", len(gj.get("items", [])) >= 1, gj)
    r = g.post(BASE + "/api/store/purchase", json={"sku": "gcl_pro_monthly", "token": "x"}, timeout=30)
    check("guest cannot purchase", r.status_code == 403, r.status_code)

    mark = mail_mark()
    j = json_req(g, "POST", "/api/guest/bind/request", json={"account": "guest_bind@example.com"})
    code = mail_code("guest_bind@example.com", mark)
    j = json_req(g, "POST", "/api/guest/bind/verify",
                 json={"account": "guest_bind@example.com", "code": code})
    check("guest bind upgrades account",
          j.get("ok") and j.get("is_guest") is False and j.get("merged") is False, j)
    sess = json_req(g, "GET", "/api/session")
    check("guest upgraded session", sess.get("is_guest") is False
          and sess.get("has_password") is False, sess)
    check("guest bind keeps data", len(json_req(g, "GET", "/api/mistakes")["items"]) >= 1)
    r = requests.Session().post(BASE + "/api/guest/resume",
                                json={"token": guest_token}, timeout=30)
    check("guest resume invalid after bind", r.status_code in (401, 404), r.status_code)

    # 绑定到已有正式账号：合并体验数据并登录原账号
    g2 = requests.Session()
    json_req(g2, "POST", "/api/guest", json={})
    upload_image(g2, "mistake")
    mark = mail_mark()
    json_req(g2, "POST", "/api/guest/bind/request", json={"account": "apitest2@example.com"})
    code = mail_code("apitest2@example.com", mark)
    j = json_req(g2, "POST", "/api/guest/bind/verify",
                 json={"account": "apitest2@example.com", "code": code})
    check("guest bind merges into existing",
          j.get("ok") and j.get("merged") is True and j.get("username") == "apitest2", j)
    check("guest merge switches session",
          json_req(g2, "GET", "/api/session").get("username") == "apitest2")

    # 体验额度用尽必须真正拦截（不是只提示）
    g3 = requests.Session()
    json_req(g3, "POST", "/api/guest", json={})
    for _ in range(5):
        upload_image(g3, "mistake")
    r = g3.post(BASE + "/api/upload",
                files={"file": ("test.jpg", tiny_upload_bytes(), "image/jpeg")},
                data={"subject": "数学", "mode": "mistake"}, timeout=30)
    check("guest quota enforced", r.status_code == 402 and r.json().get("quota_exhausted") == "q",
          {"status": r.status_code, "body": r.text[:200]})

    # 方案二：手机号/邮箱验证码一步注册（自动用户名、无密码） + 验证码登录 + 后置设密码
    quick = requests.Session()
    mark = mail_mark()
    j = json_req(quick, "POST", "/api/register", json={"email": "quick1@example.com"})
    check("quick register starts",
          j.get("ok") and j.get("quick") is True and str(j.get("username", "")).startswith("u_"), j)
    qname = j["username"]
    code = mail_code("quick1@example.com", mark)
    j = json_req(quick, "POST", "/api/register/verify", json={"username": qname, "code": code})
    check("quick register verify",
          j.get("ok") and j.get("username") == qname and j.get("has_password") is False, j)
    s2 = requests.Session()
    mark = mail_mark()
    j = json_req(s2, "POST", "/api/login/code/request", json={"account": "quick1@example.com"})
    code = mail_code("quick1@example.com", mark)
    j = json_req(s2, "POST", "/api/login/code/verify",
                 json={"account": "quick1@example.com", "code": code})
    check("otp login", j.get("ok") and j.get("username") == qname
          and j.get("has_password") is False, j)
    j = json_req(s2, "POST", "/api/password", json={"old": "", "new": NEW_PASSWORD})
    check("passwordless account can set password", j.get("ok"), j)
    login(qname, NEW_PASSWORD)

    # ---------- export ----------
    ids = [x["id"] for x in items[:3]]
    r = user1.post(BASE + "/api/export_pdf", json={
        "ids": ids, "scope": "selected", "content": "redo", "layout": "roomy"
    }, timeout=60)
    check("export selected", r.status_code == 200 and r.content.startswith(b"%PDF") and len(r.content) > 1000,
          {"status": r.status_code, "len": len(r.content)})
    r = user1.post(BASE + "/api/export_pdf", json={
        "scope": "filter", "subject": "数学", "kind": "graded", "content": "clean"
    }, timeout=60)
    check("export filter", r.status_code == 200 and r.content.startswith(b"%PDF"), r.status_code)
    for lang in ("ja", "ar", "hi"):
        r = user1.post(BASE + "/api/export_pdf?lang=" + lang, json={
            "ids": ids[:1], "scope": "selected", "content": "new", "layout": "roomy"
        }, timeout=90)
        check("localized export PDF " + lang,
              r.status_code == 200 and r.content.startswith(b"%PDF") and len(r.content) > 1000,
              {"status": r.status_code, "len": len(r.content)})
    r = user1.post(BASE + "/api/export_pdf", json={"scope": "selected", "ids": list(range(1, 202))}, timeout=30)
    check("export over 200 rejected", r.status_code == 400, r.status_code)
    r = user2.post(BASE + "/api/export_pdf", json={"scope": "selected", "ids": ids}, timeout=30)
    check("cross-user export blocked", r.status_code == 404, r.status_code)

    # ---------- trash ----------
    trash_mid = items[1]["id"]
    j = json_req(user1, "DELETE", f"/api/mistakes/{trash_mid}")
    check("soft delete", j.get("trash") is True, j)
    lst = json_req(user1, "GET", "/api/mistakes")["items"]
    check("deleted hidden", all(x["id"] != trash_mid for x in lst), len(lst))
    trash = json_req(user1, "GET", "/api/mistakes/trash")["items"]
    check("trash contains", any(x["id"] == trash_mid for x in trash), len(trash))
    j = json_req(user1, "POST", "/api/mistakes/restore", json={"ids": [trash_mid]})
    check("restore", j.get("ok"), j)
    lst = json_req(user1, "GET", "/api/mistakes")["items"]
    check("restored visible", any(x["id"] == trash_mid for x in lst), len(lst))

    # batch delete + purge
    purge_mid = items[2]["id"]
    json_req(user1, "POST", "/api/mistakes/delete", json={"ids": [purge_mid]})
    j = json_req(user1, "POST", "/api/mistakes/purge", json={"ids": [purge_mid]})
    check("purge", j.get("purged", 0) >= 1, j)
    json_req(user1, "GET", f"/media/origin/{purge_mid}", expect=404)
    with sqlite3.connect(DB) as c:
        check("purged row gone", c.execute("SELECT COUNT(*) FROM mistakes WHERE id=?", (purge_mid,)).fetchone()[0] == 0)

    # empty trash
    json_req(user1, "DELETE", f"/api/mistakes/{trash_mid}")
    j = json_req(user1, "POST", "/api/mistakes/trash/empty")
    check("empty trash", j.get("ok"), j)

    # expired trash cleanup
    with sqlite3.connect(DB) as c:
        c.execute("UPDATE mistakes SET deleted_at='2020-01-01 00:00:00' WHERE id=?", (mid,))
    json_req(user1, "GET", "/api/mistakes/trash")
    with sqlite3.connect(DB) as c:
        check("expired trash purged", c.execute("SELECT COUNT(*) FROM mistakes WHERE id=?", (mid,)).fetchone()[0] == 0)

    # ---------- cross-user isolation ----------
    json_req(user2, "GET", "/api/mistakes")
    json_req(user2, "PATCH", f"/api/mistakes/{trash_mid}", expect=404, json={"kind": "classic"})
    json_req(user2, "DELETE", f"/api/mistakes/{trash_mid}", expect=404)
    json_req(user2, "POST", f"/api/variant/{trash_mid}", expect=404)

    # ---------- store (fail closed + external receipt verification) ----------
    VERIFY_URL = os.environ.get("GCL_TEST_VERIFY_URL") or f"http://127.0.0.1:{os.environ.get('GCL_TEST_VERIFY_PORT', '8012')}/verify"
    json_req(user2, "POST", "/api/_test/store_verify_url", params={"url": VERIFY_URL})
    j = json_req(user2, "POST", "/api/store/purchase", expect=400, json={"sku": "nope", "token": "x"})
    j = json_req(user2, "POST", "/api/store/purchase", expect=400, json={"sku": "gcl_pro_monthly", "token": ""})
    # 伪造 token：验证服务返回 false → 403，额度不变
    j = json_req(user2, "POST", "/api/store/purchase", expect=403, json={
        "sku": "gcl_pro_monthly", "token": "forged-token", "source": "native"
    })
    check("forged store purchase rejected", True)
    q = json_req(user2, "GET", "/api/quota")
    check("forged store purchase keeps free plan", q["quota"]["plan"] == "free", q)
    # 未配置服务端验证 URL：fail closed（503），不能凭任意 token 入账
    json_req(user2, "POST", "/api/_test/store_verify_url", params={"url": ""})
    json_req(user2, "POST", "/api/store/purchase", expect=503, json={
        "sku": "gcl_pro_monthly", "token": "verified:failclosed", "source": "native"
    })
    q = json_req(user2, "GET", "/api/quota")
    check("store purchase fails closed without verifier", q["quota"]["plan"] == "free", q)
    json_req(user2, "POST", "/api/_test/store_verify_url", params={"url": VERIFY_URL})
    q = json_req(user2, "GET", "/api/quota")
    check("store purchase_enabled reflects verifier", q.get("purchase_enabled") is True, q)
    # 已通过服务端验证的凭证：正常授予会员，重复回调幂等
    j = json_req(user2, "POST", "/api/store/purchase", json={
        "sku": "gcl_pro_monthly", "token": "verified:integration-token", "source": "native"
    })
    check("verified store purchase grants plan", j.get("quota", {}).get("plan") == "pro", j)
    exp1 = j.get("quota", {}).get("plan_expires_at")
    jdup = json_req(user2, "POST", "/api/store/purchase", json={
        "sku": "gcl_pro_monthly", "token": "verified:integration-token", "source": "native"
    })
    check("store purchase idempotent",
          jdup.get("ok") is True and jdup.get("already_granted") is True
          and jdup.get("quota", {}).get("plan_expires_at") == exp1, jdup)
    j = json_req(user2, "POST", "/api/store/sync", json={
        "items": [{"itemId": "gcl_pro_max_monthly"}]
    })
    check("store sync", j.get("ok") and j.get("quota"), j)
    # 伪造 listPurchases 返回值：没有历史验证流水时不能白拿会员
    j = json_req(user3, "POST", "/api/store/sync", json={
        "items": [{"itemId": "gcl_pro_max_monthly", "purchaseToken": "verified:fake"}]
    })
    check("forged store sync ignored", j.get("quota", {}).get("plan") == "free", j)
    # 原生壳的 source=native 不能绕过历史流水校验，不能白拿订阅/加量包
    j = json_req(user3, "POST", "/api/store/sync", json={
        "source": "native",
        "items": [
            {"itemId": "gcl_pro_max_monthly", "purchaseToken": "verified:native-license:gcl_pro_max_monthly"},
            {"itemId": "gcl_boost", "purchaseToken": "verified:native-restore:9P8RSXV8TR0V"},
        ],
    })
    check("forged native store sync ignored",
          j.get("quota", {}).get("plan") == "free"
          and (j.get("quota", {}).get("boost") or {}).get("q", 0) == 0, j)
    # 模拟本机会员态丢失：已存在 verified 订单，但验证失败/伪造凭证不能恢复权益
    with sqlite3.connect(DB) as c:
        c.execute("UPDATE users SET plan='free', plan_expires_at='' WHERE username='apitest2'")
    j_bad = json_req(user2, "POST", "/api/store/sync", json={
        "source": "native",
        "items": [{"itemId": "gcl_pro_monthly", "purchaseToken": "forged-sync"}],
    })
    check("store sync fails closed on bad receipt",
          j_bad.get("quota", {}).get("plan") == "free", j_bad)
    # 已有已验证订阅流水的账号，原生壳携带有效凭证可以恢复会员状态
    j2 = json_req(user2, "POST", "/api/store/sync", json={
        "source": "native",
        "items": [{"itemId": "gcl_pro_monthly", "purchaseToken": "verified:native-license:gcl_pro_monthly"}],
    })
    check("native store sync with history",
          j2.get("ok") and j2.get("quota", {}).get("plan") == "pro"
          and bool(j2.get("quota", {}).get("plan_expires_at")), j2)

    # ---------- admin ----------
    admin = requests.Session()
    json_req(admin, "POST", "/api/admin/login", expect=401, json={"password": "wrong"})
    j = json_req(admin, "POST", "/api/admin/login", json={"password": ADMIN_PASS})
    check("admin login", j.get("ok"), j)
    j = json_req(admin, "GET", "/api/admin/overview")
    check("admin overview", j.get("app", {}).get("users", 0) >= 4, j.get("app"))
    check("admin ai quality stats",
          isinstance(j.get("ai_quality"), dict)
          and "solution_verify_pass" in j["ai_quality"]
          and "variant_verify_pass" in j["ai_quality"]
          and "figure_verify_pass" in j["ai_quality"]
          and "user_feedback_total" in j["ai_quality"],
          j.get("ai_quality"))
    fb = json_req(admin, "GET", "/api/admin/ai-feedback?days=30")
    check("admin ai feedback api",
          isinstance(fb.get("by_target"), list) and isinstance(fb.get("recent"), list)
          and "total" in fb and isinstance(fb.get("by_model"), list)
          and isinstance(fb.get("by_prompt"), list)
          and isinstance(fb.get("repro_queue"), list)
          and "ai-feedback/export" in str(fb.get("export_url") or ""), fb)
    exp = admin.get(BASE + "/api/admin/ai-feedback/export?days=30", timeout=20)
    check("admin ai feedback csv export",
          exp.status_code == 200 and "text/csv" in exp.headers.get("content-type", "")
          and exp.content.startswith(b"\xef\xbb\xbf")
          and b"model_version" in exp.content and b"prompt_version" in exp.content, exp.status_code)
    unauth_m = public.get(BASE + "/api/admin/metrics?days=7", timeout=10)
    check("admin metrics requires admin auth", unauth_m.status_code == 404, unauth_m.status_code)
    mtr = json_req(admin, "GET", "/api/admin/metrics?days=7")
    check("admin system metrics api",
          isinstance(mtr.get("requests"), dict) and "p95_latency_ms" in mtr["requests"]
          and mtr["requests"].get("total", 0) >= 1
          and isinstance(mtr.get("ai"), dict) and "p95_latency_ms" in mtr["ai"]
          and isinstance(mtr.get("uploads"), dict) and "jobs" in mtr["uploads"]
          and isinstance(mtr.get("store"), dict) and "orders_total" in mtr["store"]
          and isinstance(mtr.get("backups"), dict) and "status" in mtr["backups"], mtr)
    mblob = json.dumps(mtr, ensure_ascii=False)
    check("admin metrics redacted",
          "purchase_token" not in mblob and "purchase_token" not in mtr.get("store", {})
          and "raw" not in mtr.get("store", {}), list(mtr.get("store", {}).keys()))
    unauth_fn = public.get(BASE + "/api/admin/activation-funnel?days=7", timeout=10)
    check("admin activation funnel requires admin auth", unauth_fn.status_code == 404,
          unauth_fn.status_code)
    fn = json_req(admin, "GET", "/api/admin/activation-funnel?days=7")
    check("admin activation funnel api",
          fn.get("metric") == "first_day_activation_24h"
          and isinstance(fn.get("by_day"), list)
          and isinstance(fn.get("totals"), dict)
          and fn["totals"].get("cohort", 0) >= 1
          and isinstance(fn["totals"].get("rates"), dict)
          and "upload_to_review_rate" in fn["totals"]["rates"]
          and "username" not in json.dumps(fn, ensure_ascii=False), fn.get("totals"))
    users = json_req(admin, "GET", "/api/admin/users")["users"]
    check("admin users", any(u["username"] == "apitest1" for u in users), len(users))
    llm_metrics = json_req(admin, "GET", "/api/admin/llm")
    check("admin llm api exposes observability",
          isinstance(llm_metrics.get("observability"), dict)
          and "p95_latency_ms" in llm_metrics["observability"]
          and "estimated_cost" in llm_metrics["observability"], llm_metrics.get("observability"))
    obs = json_req(admin, "GET", "/api/admin/ai-observability?days=30")
    check("admin ai observability api",
          isinstance(obs.get("by_kind"), list) and isinstance(obs.get("error_types"), list)
          and "calls" in obs and "p95_latency_ms" in obs and "estimated_cost" in obs
          and obs.get("currency"), obs)
    json_req(admin, "GET", "/api/admin/audit")
    uid2 = next(u["id"] for u in users if u["username"] == "apitest2")
    j = json_req(admin, "POST", f"/api/admin/users/{uid2}/reset_password",
                 headers={"X-Admin": "1"}, json={"password": NEW_PASSWORD})
    check("admin reset user password", j.get("ok"), j)
    user2b = login("apitest2", NEW_PASSWORD)
    check("reset password login", json_req(user2b, "GET", "/api/session").get("must_change_pw") is True, True)
    json_req(user2b, "POST", "/api/password", json={"old": NEW_PASSWORD, "new": PASSWORD})

    # admin delete disposable user4
    preview = json_req(admin, "GET", "/api/admin/users")
    uid4 = next(u["id"] for u in preview["users"] if u["username"] == "apitest4")
    j = json_req(admin, "GET", f"/api/admin/users/{uid4}/delete_preview")
    check("admin delete preview", j.get("user", {}).get("username") == "apitest4", j)
    j = json_req(admin, "POST", f"/api/admin/users/{uid4}/delete",
                 headers={"X-Admin": "1"}, json={"confirm": "apitest4"})
    check("admin delete user", j.get("ok"), j)
    login("apitest4", PASSWORD, expect=401)

    # 正式账号额度耗尽后服务端硬拦截
    with sqlite3.connect(DB) as c:
        c.execute("UPDATE users SET free_q_used=500, free_chat_used=20, free_anim_used=2"
                  " WHERE username='apitest3'")
    r_q = user3.post(BASE + "/api/upload",
                     files={"file": ("test.jpg", tiny_upload_bytes(), "image/jpeg")},
                     data={"subject": "数学", "mode": "mistake"}, timeout=30)
    check("formal account quota hard-block upload",
          r_q.status_code == 402 and r_q.json().get("quota_exhausted") == "q",
          {"status": r_q.status_code, "body": r_q.text[:200]})
    r_qd = user3.post(BASE + "/api/upload_doc",
                      files={"file": ("quota.txt", b"1. x+1=2", "text/plain")},
                      data={"subject": "数学", "mode": "mistake"}, timeout=30)
    check("formal account quota hard-block document before conversion",
          r_qd.status_code == 402 and r_qd.json().get("quota_exhausted") == "q",
          {"status": r_qd.status_code, "body": r_qd.text[:200]})
    r_c = user3.post(BASE + "/api/chat", json={
        "id": 0, "message": "hi", "mode": "full"
    }, timeout=30)
    check("formal account quota hard-block chat", r_c.status_code == 402, r_c.status_code)

    # self delete user3
    j = json_req(user3, "POST", "/api/account/delete", json={
        "username": "apitest3", "password": PASSWORD
    })
    check("self delete", j.get("ok"), j)
    login("apitest3", PASSWORD, expect=401)

    # 体验账号（无密码）可凭用户名 + 明确确认自助注销
    gdel = requests.Session()
    jg = json_req(gdel, "POST", "/api/guest", json={})
    gdel_name = jg.get("username")
    json_req(gdel, "POST", "/api/account/delete", expect=400,
             json={"username": gdel_name, "confirm": False})
    j = json_req(gdel, "POST", "/api/account/delete",
                 json={"username": gdel_name, "confirm": True})
    check("guest self delete requires confirm", j.get("ok") and j.get("deleted"), j)
    json_req(gdel, "GET", "/api/session", expect=401)

    # 快速注册/无密码正式账号也能自助注销
    qdel = requests.Session()
    mark = mail_mark()
    j = json_req(qdel, "POST", "/api/register", json={"email": "quickdel@example.com"})
    qdel_name = j["username"]
    code = mail_code("quickdel@example.com", mark)
    json_req(qdel, "POST", "/api/register/verify", json={"username": qdel_name, "code": code})
    json_req(qdel, "POST", "/api/account/delete", expect=400,
             json={"username": qdel_name, "confirm": False})
    j = json_req(qdel, "POST", "/api/account/delete",
                 json={"username": qdel_name, "confirm": True})
    check("passwordless self delete with confirm", j.get("ok") and j.get("deleted"), j)

    # ---------- locale / i18n ----------
    json_req(user1, "POST", "/api/locale", json={"locale": "en-US"})
    check("locale endpoint", True)
    r = user1.get(BASE + "/?lang=en-US", timeout=10)
    check("english app page", r.status_code == 200 and "i18n.js" in r.text, r.status_code)

    # ---------- locale-aware subject catalogs ----------
    h = json_req(user1, "GET", "/api/health?lang=ja-JP", headers={"Accept-Language": "ja-JP"})
    check("health exposes locale-aware subject catalog",
          "道法" not in h.get("subject_catalog", []) and "生物" in h.get("subject_catalog", [])
          and h.get("subject_labels", {}).get("信息技术") == "情報科学", h)
    hz = json_req(user1, "GET", "/api/health?lang=zh-CN", headers={"Accept-Language": "zh-CN"})
    check("Chinese health keeps mainland subject catalog",
          "道法" in hz.get("subject_catalog", []) and "生物" not in hz.get("subject_catalog", []), hz)
    items1 = json_req(user1, "GET", "/api/mistakes")["items"]
    check("user1 has mistakes for subject update", bool(items1), len(items1))
    mid1 = items1[0]["id"]
    j = json_req(user1, "PATCH", f"/api/mistakes/{mid1}", json={"subject": "生物"})
    check("subject update accepts international subject", j.get("subject") == "生物", j)
    j = json_req(user1, "PATCH", f"/api/mistakes/{mid1}", json={"subject": "Biology"})
    check("subject update resolves localized subject label", j.get("subject") == "生物", j)
    rbad = user1.patch(BASE + f"/api/mistakes/{mid1}", json={"subject": "not-a-subject"}, timeout=10)
    check("invalid subject still rejected", rbad.status_code == 400, rbad.status_code)

    # ---------- irregular recrop (polygon + erase + editable geometry) ----------
    rec_item = next((x for x in items1 if x.get("orig_url")), items1[0])
    rmid = rec_item["id"]
    check("legacy page_url falls back to original", rec_item.get("page_url") == rec_item.get("orig_url"), rec_item)
    before_page = Image.open(io.BytesIO(user1.get(BASE + rec_item["orig_url"]).content)).size

    def wait_recrop(job_id, session=user1, timeout=25):
        end = time.time() + timeout
        while time.time() < end:
            d = json_req(session, "GET", f"/api/recrop/jobs/{job_id}")
            if d.get("status") in ("done", "error"):
                return d
            time.sleep(0.2)
        raise AssertionError("recrop job timeout")

    json_req(user1, "POST", f"/api/mistakes/{rmid}/recrop", expect=400,
             json={"polygons": [], "mode": "crop_only"})
    json_req(user1, "POST", f"/api/mistakes/{rmid}/recrop", expect=400,
             json={"polygons": [[[0.0, 0.0], [0.1, 0.1]]], "mode": "crop_only"})
    j = json_req(user1, "POST", f"/api/mistakes/{rmid}/recrop", json={
        "polygons": [[[0.05, 0.03], [0.95, 0.03], [0.95, 0.45], [0.05, 0.45]],
                     [[0.55, 0.48], [0.92, 0.48], [0.92, 0.88], [0.55, 0.88]]],
        "erase_strokes": [{"points": [[0.8, 0.1], [0.8, 0.4]], "width": 0.05}],
        "mode": "crop_only", "bg": "white",
    })
    check("recrop job starts", j.get("ok") and j.get("job_id"), j)
    d = wait_recrop(j["job_id"])
    check("recrop crop_only done", d.get("status") == "done" and d.get("item"), d)
    rit = d["item"]
    check("recrop bumps version and exposes page url",
          rit.get("img_rev") == int(rec_item.get("img_rev") or 0) + 1
          and "/media/page/" in (rit.get("page_url") or ""), rit)
    page_size = Image.open(io.BytesIO(user1.get(BASE + rit["page_url"]).content)).size
    new_size = Image.open(io.BytesIO(user1.get(BASE + rit["orig_url"]).content)).size
    check("recrop keeps immutable full page", page_size == before_page, {"page": page_size, "before": before_page})
    check("recrop output is cropped", new_size[1] < before_page[1], {"new": new_size, "before": before_page})
    check("recrop clean media accessible",
          user1.get(BASE + rit["clean_url"], timeout=10).status_code == 200)
    u2r = login("apitest2", PASSWORD)
    json_req(u2r, "GET", rit["page_url"].split("?")[0], expect=404)
    json_req(u2r, "GET", f"/api/recrop/jobs/{j['job_id']}", expect=404)
    json_req(u2r, "POST", f"/api/mistakes/{rmid}/recrop", expect=404,
             json={"polygons": [[[0.1, 0.1], [0.9, 0.1], [0.9, 0.9]]], "mode": "crop_only"})

    # reprocess: AI 重新识别，版本号继续递增
    j = json_req(user1, "POST", f"/api/mistakes/{rmid}/recrop", json={
        "polygons": [[[0.05, 0.03], [0.95, 0.03], [0.95, 0.45], [0.05, 0.45]]],
        "erase_strokes": [{"points": [[0.5, 0.05], [0.5, 0.4]], "width": 0.04}],
        "mode": "reprocess", "bg": "white",
    })
    d = wait_recrop(j["job_id"])
    check("recrop reprocess done", d.get("status") == "done" and d.get("item"), d)
    rit2 = d["item"]
    check("recrop reprocess updates item",
          rit2.get("img_rev") == int(rit.get("img_rev") or 0) + 1
          and rit2.get("tag") == "数学-测试考点" and rit2.get("ai_ok") is True, rit2)

    # new_item: 用同一选区另建一条，原记录不动
    before_count = len(json_req(user1, "GET", "/api/mistakes")["items"])
    j = json_req(user1, "POST", f"/api/mistakes/{rmid}/recrop", json={
        "polygons": [[[0.05, 0.03], [0.95, 0.03], [0.95, 0.45], [0.05, 0.45]]],
        "erase_strokes": [], "mode": "new_item", "bg": "white",
    })
    d = wait_recrop(j["job_id"])
    check("recrop new_item done", d.get("status") == "done" and d.get("item"), d)
    nit = d["item"]
    check("recrop new item created with own page",
          nit.get("id") != rmid and "/media/page/" in (nit.get("page_url") or "")
          and len(json_req(user1, "GET", "/api/mistakes")["items"]) == before_count + 1, nit)
    check("recrop original record unchanged after new_item",
          json_req(user1, "GET", "/api/mistakes")["items"]
          and any(x["id"] == rmid and x.get("img_rev") == rit2.get("img_rev")
                  for x in json_req(user1, "GET", "/api/mistakes")["items"]), None)
    r_exp = user1.get(BASE + "/api/account/export", timeout=60)
    _names = set(zipfile.ZipFile(io.BytesIO(r_exp.content)).namelist())
    _page_arc = f"media/origin/page_{nit['id']}.jpg"
    check("account export includes immutable page_path",
          r_exp.status_code == 200 and _page_arc in _names,
          {"want": _page_arc, "have": sorted(n for n in _names if "page_" in n)})

    # ---------- figure extraction, enhanced crop, and region correction ----------
    with sqlite3.connect(DB) as c:
        c.execute("UPDATE mistakes SET clean_text=? WHERE id=?",
                  ("如图，在三角形中求面积。", rmid))
    j = json_req(user1, "POST", f"/api/mistakes/{rmid}/figure/generate")
    check("figure generate ok", j.get("ok") and j.get("item", {}).get("figure", {}).get("has_figure"), j)
    fig0 = (j["item"].get("figure") or {}).get("figures", [{}])[0]
    check("figure has enhanced crop url", bool(fig0.get("crop_url")), fig0)
    r_crop = user1.get(BASE + fig0["crop_url"], timeout=10)
    check("figure crop media accessible", r_crop.status_code == 200 and len(r_crop.content) > 500,
          r_crop.status_code)
    crop_im = Image.open(io.BytesIO(r_crop.content)).convert("RGB")
    check("figure crop is natural jpeg crop",
          "image/jpeg" in r_crop.headers.get("content-type", "") and min(crop_im.size) > 50,
          (r_crop.headers.get("content-type"), crop_im.size))
    j = json_req(user1, "PATCH", f"/api/mistakes/{rmid}/figure", json={"mode": "crop"})
    check("figure mode switch to crop", j.get("item", {}).get("figure", {}).get("mode") == "crop", j)
    j = json_req(user1, "POST", f"/api/mistakes/{rmid}/figure/region/0", json={
        "polygons": [[[0.05, 0.05], [0.8, 0.05], [0.8, 0.55], [0.05, 0.55]]],
        "erase_strokes": [{"points": [[0.4, 0.1], [0.4, 0.5]], "width": 0.04}],
        "bg": "white",
    })
    check("figure region correction ok",
          j.get("ok") and j.get("item", {}).get("figure", {}).get("mode") == "crop"
          and (j["item"]["figure"]["figures"][0].get("box") or [])[:2] == [0.05, 0.05], j)
    crop_url2 = j["item"]["figure"]["figures"][0].get("crop_url")
    check("figure region crop accessible",
          bool(crop_url2) and user1.get(BASE + crop_url2, timeout=10).status_code == 200, crop_url2)
    json_req(user1, "POST", f"/api/mistakes/{rmid}/figure/region/0", expect=400,
             json={"polygons": [], "bg": "white"})
    json_req(u2r, "POST", f"/api/mistakes/{rmid}/figure/region/0", expect=404,
             json={"polygons": [[[0.05, 0.05], [0.8, 0.05], [0.8, 0.55], [0.05, 0.55]]]})

    # ---------- OCR text edit / reanalyze ----------
    ocr_job = upload_image(user1, "mistake")
    ocr_mid = ocr_job["items"][0]["id"]
    j = json_req(user1, "POST", f"/api/mistakes/{ocr_mid}/ocr-text",
                 json={"clean_text": " 校正后的题干 $x=3$ ", "reanalyze": True})
    check("ocr text edit and reanalyze api",
          j.get("ok") and j.get("reanalyzed") is True
          and j["item"]["clean_text"] == "校正后的题干 $x=3$"
          and j["item"]["tag"] == "数学-重分析考点"
          and j["item"]["subject"] == "数学"
          and str(j["item"]["analysis"]).startswith("重分析")
          and j["item"].get("solution") is None
          and j["item"].get("variant_q") == "", j)
    j_saved = json_req(user1, "POST", f"/api/mistakes/{ocr_mid}/ocr-text",
                       json={"clean_text": "仅保存的新题干", "reanalyze": False})
    check("ocr text save-only api",
          j_saved.get("ok") and j_saved.get("reanalyzed") is False
          and j_saved["item"]["clean_text"] == "仅保存的新题干"
          and j_saved["item"]["tag"] == "数学-重分析考点", j_saved)
    graded_ocr = upload_image(user1, "grade")["items"][0]["id"]
    json_req(user1, "POST", f"/api/mistakes/{graded_ocr}/ocr-text", expect=400,
             json={"clean_text": "批改模式题干", "reanalyze": True})
    json_req(user1, "POST", f"/api/mistakes/{ocr_mid}/ocr-text", expect=400,
             json={"clean_text": "   ", "reanalyze": False})

    # ---------- result ----------
    passed = sum(1 for x in results if x["ok"])
    print(f"\nRESULT {passed}/{len(results)} passed")
    with open(os.path.join(TEST_DIR, "integration-report.json"), "w", encoding="utf-8") as f:
        json.dump({"passed": passed, "total": len(results), "results": results}, f,
                  ensure_ascii=False, indent=2)
    return passed == len(results)


if __name__ == "__main__":
    try:
        ok = main()
        raise SystemExit(0 if ok else 1)
    except Exception as e:
        print("FAILED:", e)
        try:
            with open(os.path.join(TEST_DIR, "integration-report.json"), "w", encoding="utf-8") as f:
                json.dump({"ok": False, "error": str(e), "results": results}, f,
                          ensure_ascii=False, indent=2)
        except Exception:
            pass
        raise SystemExit(1)
