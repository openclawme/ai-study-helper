import json
import os
import shutil
import sys
from pathlib import Path

REPO_DIR = Path(__file__).resolve().parents[1]
TEST_DIR = Path(os.environ.get(
    "GCL_TEST_DIR", Path(__file__).resolve().parent / ".artifacts"
)).resolve()
STATIC = TEST_DIR / "static"
os.environ.setdefault("DEEPSEEK_API_KEY", "sk-local-integration-test")
os.environ["PNVS_MOCK"] = "1"
os.environ["QUOTA_ENFORCED"] = "1"
os.environ["ADMIN_PASS"] = os.environ.get("GCL_TEST_ADMIN_PASS", "AdminTest-2026!")
os.environ["PRIVACY_CONTACT"] = "test@example.com"
sys.path.insert(0, str(REPO_DIR))

# Build a tiny static tree for the test server. Never point the test database or
# media dirs at the real static/origin, static/clean, etc.
STATIC.mkdir(parents=True, exist_ok=True)
for d in ("origin", "clean", "thumb", "anim"):
    (STATIC / d).mkdir(exist_ok=True)
src_static = REPO_DIR / "static"
if not (STATIC / "i18n").exists():
    shutil.copytree(src_static / "i18n", STATIC / "i18n")
for pat in ("*.png", "*.ico", "*.svg", "*.html", "*.webmanifest", "*.js"):
    for f in src_static.glob(pat):
        shutil.copy2(f, STATIC / f.name)

import main  # noqa: E402

# Isolate database, secrets, admin hash, and all user media from the real app.
main.DB_PATH = str(TEST_DIR / "api.db")
main.STATIC_DIR = str(STATIC)
main.ORIGIN_DIR = str(STATIC / "origin")
main.CLEAN_DIR = str(STATIC / "clean")
main.THUMB_DIR = str(STATIC / "thumb")
main.ANIM_DIR = str(STATIC / "anim")
main.FIGURE_DIR = str(STATIC / "figure")
main.I18N_DIR = str(STATIC / "i18n")
main.PRIVACY_PAGE_FILE = str(STATIC / "privacy.html")
main.PRIVACY_EN_PAGE_FILE = str(STATIC / "privacy-en.html")
main.SECRET_FILE = str(TEST_DIR / ".session_secret_test")
main.ADMIN_HASH_FILE = str(TEST_DIR / ".admin_pass_test")
main.SEARCH_ENABLED = False
main.MAIL_READY = True

os.makedirs(main.ORIGIN_DIR, exist_ok=True)
os.makedirs(main.CLEAN_DIR, exist_ok=True)
os.makedirs(main.THUMB_DIR, exist_ok=True)
os.makedirs(main.ANIM_DIR, exist_ok=True)
os.makedirs(main.FIGURE_DIR, exist_ok=True)

OUTBOX = os.path.join(TEST_DIR, "outbox.jsonl")


def fake_send_mail(to, subject, body):
    with open(OUTBOX, "a", encoding="utf-8") as f:
        f.write(json.dumps({"to": to, "subject": subject, "body": body},
                           ensure_ascii=False) + "\n")
    return True, "mocked"


main.send_mail = fake_send_mail


def fake_split_page(page, prompt=None):
    n = 2 if page.get("kind") == "text" else 1
    grade = "批改" in (prompt or "")
    return [
        {
            "kind": "classic" if (not grade and i == 2) else "mistake",
            "tag": "数学-测试考点",
            "analysis": "全对。" if grade else f"测试分析 {i}：先看题干，再代入。",
            "clean_text": f"测试题干 {i}：已知 $x+1=2$，求 $x$。",
            "top": 0.0 if n == 1 else (0.0 if i == 1 else 0.5),
            "bottom": 1.0 if n == 1 else (0.5 if i == 1 else 1.0),
        }
        for i in range(1, n + 1)
    ]


def fake_deepseek(image_path, subject, prompt=None, json_hint=None):
    return {"_status": "ok", "kind": "mistake", "tag": "数学-测试考点",
            "analysis": "测试分析", "clean_text": "测试题干"}


def fake_variant(it):
    return {"variant_question": "变式题：已知 $x+2=5$，求 $x$。",
            "variant_analysis": "移项得 $x=3$。"}


def fake_text_reanalyze(clean_text, old_tag="", old_analysis="", kind="mistake",
                        subject="数学", uid=None):
    return {"_status": "ok", "tag": "数学-重分析考点",
            "analysis": "重分析（" + kind + "）：依据校正后的题干重新整理。"}


def fake_tutor(it, history, question, mode="full", profile="chat", material=""):
    return "测试讲解：先读题，再代入计算。"


def fake_tutor_stream(it, history, question, mode="full", profile="chat", material=""):
    yield {"type": "reasoning", "text": "测试思考。"}
    yield {"type": "delta", "text": "测试讲解："}
    yield {"type": "delta", "text": "先读题，再代入计算。"}
    if profile == "anim":
        html = ("<html><body><h1>测试动画</h1>"
                "<p>点击下一步看解法。</p><script>window.x=1;</script></body></html>")
        yield {"type": "anim", "title": "测试动画", "html": html}
    yield {"type": "final", "text": "测试讲解：先读题，再代入计算。"}


def fake_extract_figure(row):
    text = ""
    try:
        text = str(row["clean_text"] or "")
    except Exception:
        pass
    if "如图" in text:
        return {
            "status": "ok", "has_figure": True,
            "figures": [{
                "kind": "spec", "title": "测试插图",
                "spec": {
                    "kind": "geometry", "title": "测试插图",
                    "viewBox": [0, 0, 640, 400],
                    "elements": [
                        {"type": "point", "id": "A", "x": 320, "y": 60, "label": "A"},
                        {"type": "point", "id": "B", "x": 80, "y": 320, "label": "B"},
                        {"type": "point", "id": "C", "x": 560, "y": 320, "label": "C"},
                        {"type": "segment", "id": "AB", "a": "A", "b": "B"},
                        {"type": "segment", "id": "AC", "a": "A", "b": "C"},
                        {"type": "segment", "id": "BC", "a": "B", "b": "C"},
                    ],
                    "constraints": [],
                },
                "box": [0.1, 0.1, 0.9, 0.9],
            }],
        }
    return {"status": "none", "has_figure": False, "figures": []}


main.call_extract_figure = fake_extract_figure
main.call_split_page = fake_split_page
main.call_deepseek = fake_deepseek
main.call_text_reanalyze = fake_text_reanalyze
main.call_variant = fake_variant
main.call_tutor = fake_tutor
main.call_tutor_stream = fake_tutor_stream

# 本地假 Store 收据验证服务：只接受 verified: 前缀的 token。
# 集成测试用它验证“有效凭证入账 / 伪造凭证拒绝 / 未配置验证 fail closed”。
import threading as _threading  # noqa: E402
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer  # noqa: E402

TEST_VERIFY_PORT = int(os.environ.get("GCL_TEST_VERIFY_PORT", "8012"))
TEST_VERIFY_URL = f"http://127.0.0.1:{TEST_VERIFY_PORT}/verify"


class _StoreVerifyHandler(BaseHTTPRequestHandler):
    def do_POST(self):
        try:
            n = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(n).decode("utf-8") or "{}")
            tok = str(body.get("purchase_token") or "")
            ok = tok.startswith("verified:")
            out = json.dumps({"valid": ok}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(out)))
            self.end_headers()
            self.wfile.write(out)
        except Exception:
            self.send_response(400)
            self.end_headers()

    def log_message(self, *args):
        pass


_verify_srv = ThreadingHTTPServer(("127.0.0.1", TEST_VERIFY_PORT), _StoreVerifyHandler)
_threading.Thread(target=_verify_srv.serve_forever, daemon=True, name="test-store-verify").start()
main.STORE_VERIFY_URL = TEST_VERIFY_URL


@main.app.post("/api/_test/store_verify_url")
def _test_store_verify_url(url: str = ""):
    main.STORE_VERIFY_URL = url
    return {"ok": True}


# 测试专用：切换到 Collections 验证模式并注入固定商品集合（不访问微软网络）
_TEST_COLLECTIONS_ITEMS = []
_TEST_COLLECTIONS_CONSUME_OK = [True]
_orig_collections_creds = main._store_collections_creds
_orig_entra_token = main._store_entra_token
_orig_collections_query = main._store_collections_query
_orig_collections_consume = main._store_collections_consume


def _test_collections_consume(collection_key, item, grant_token):
    return bool(_TEST_COLLECTIONS_CONSUME_OK[0])


def _new_test_collections_item(product_id="9P8RSXV8TR0V", offer="gcl_boost", ptype="UnmanagedConsumable"):
    import uuid as _uuid
    from datetime import datetime as _dt, timedelta as _td, timezone as _tz
    dtnow = _dt.now(_tz.utc)
    now = dtnow.isoformat()
    it = {"productId": product_id, "inAppOfferToken": offer, "productType": ptype,
          "status": "Active", "transactionId": "test-" + _uuid.uuid4().hex,
          "itemId": "item-" + _uuid.uuid4().hex, "acquiredDate": now,
          "modifiedDate": now, "startDate": now,
          "endDate": (dtnow + _td(days=20)).isoformat() if offer != "gcl_boost"
          else "9999-12-31T23:59:59.9999999+00:00"}
    if offer == "gcl_boost":
        it["fulfillmentData"] = []
    return it


@main.app.post("/api/_test/store_collections_add_boost")
def _test_store_collections_add_boost():
    it = _new_test_collections_item()
    _TEST_COLLECTIONS_ITEMS.append(it)
    return {"ok": True, "itemId": it["itemId"], "transactionId": it["transactionId"]}


@main.app.post("/api/_test/store_collections_add_sub")
def _test_store_collections_add_sub():
    it = _new_test_collections_item(
        product_id="9PK4GLJ88T9Q", offer="gcl_pro_monthly", ptype="Durable")
    _TEST_COLLECTIONS_ITEMS.append(it)
    return {"ok": True, "itemId": it["itemId"], "transactionId": it["transactionId"]}


@main.app.post("/api/_test/store_collections")
def _test_store_collections(on: bool = True, consume: int = 1):
    global _TEST_COLLECTIONS_ITEMS
    if not on:
        main.STORE_VERIFY_URL = TEST_VERIFY_URL
        main._store_collections_creds = _orig_collections_creds
        main._store_entra_token = _orig_entra_token
        main._store_collections_query = _orig_collections_query
        main._store_collections_consume = _orig_collections_consume
        return {"ok": True, "mode": main._store_verify_mode()}
    _TEST_COLLECTIONS_ITEMS = []
    _TEST_COLLECTIONS_CONSUME_OK[0] = bool(consume)
    main.STORE_VERIFY_URL = ""
    main._store_collections_creds = lambda: ("test-tenant", "test-client", "test-secret")
    main._store_entra_token = lambda scope: ("fake-collections-ticket", 3600)
    main._store_collections_query = lambda key: list(_TEST_COLLECTIONS_ITEMS)
    main._store_collections_consume = _test_collections_consume
    return {"ok": True, "mode": main._store_verify_mode(), "consume": bool(consume)}


import uvicorn  # noqa: E402

uvicorn.run(main.app, host="127.0.0.1", port=int(os.environ.get("GCL_TEST_PORT", "8011")), log_level="warning")
