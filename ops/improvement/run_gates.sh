#!/usr/bin/env bash
# Quality gate runner for the 24x7 improvement loop.
# Usage:
#   ops/improvement/run_gates.sh quick   # static + security + isolated quick UI (default)
#   ops/improvement/run_gates.sh full    # + integration + sprint1 + globalization
#   ops/improvement/run_gates.sh static  # syntax / JSON / i18n / ai_eval dry-run only
#
# Uses a dedicated isolated server port (8031) and test dir (tests/.artifacts/gate)
# so it never touches the production DB or the local gcl-dev service on :8000.
set -euo pipefail

MODE="${1:-quick}"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"

TEST_DIR="$ROOT/tests/.artifacts/gate"
STATE_DIR="$ROOT/ops/improvement/state/gates"
mkdir -p "$STATE_DIR"
STAMP="$(date +%Y%m%d_%H%M%S)"
LOG="$STATE_DIR/${STAMP}_${MODE}.log"
: > "$LOG"
exec > >(tee -a "$LOG") 2>&1

say() { echo "[$(date +%H:%M:%S)] $*"; }

if [ -z "${CHROME_PATH:-}" ] || [ ! -x "${CHROME_PATH:-}" ]; then
  for c in "$HOME/.cache/puppeteer/chrome"/linux-*/chrome-linux64/chrome /usr/bin/chromium /usr/bin/google-chrome; do
    if [ -x "$c" ]; then export CHROME_PATH="$c"; break; fi
  done
fi
say "mode=$MODE chrome=${CHROME_PATH:-missing}"

say "== static checks =="
python3 -m py_compile main.py
python3 -m py_compile tests/api_test_server.py tests/ai_eval.py tests/integration_test.py tests/security_review_test.py ops/improvement/health_check.py
for f in tests/*.js; do node --check "$f" >/dev/null; done
python3 - <<'PY'
import json, glob, sys
for p in ["tests/ai_eval_cases.json"] + sorted(glob.glob("static/i18n/locales/*.json")):
    json.load(open(p, encoding="utf-8"))
en = json.load(open("static/i18n/locales/en-US.json", encoding="utf-8"))
en_msgs = set(en.get("messages", {})); en_pats = [p.get("re") for p in en.get("patterns", [])]
en_export = set(en.get("export", {}))
missing = []
for p in sorted(glob.glob("static/i18n/locales/*.json")):
    if p.endswith("en-US.json") or p.endswith("zh-CN.json"):
        continue
    d = json.load(open(p, encoding="utf-8"))
    m = d.get("messages", {}); pats = {x.get("re") for x in d.get("patterns", [])}
    ex = d.get("export", {}) or {}
    mm = [k for k in en_msgs if not str(m.get(k) or "").strip()]
    mp = [r for r in en_pats if r not in pats]
    me = [k for k in en_export if not str(ex.get(k) or "").strip()]
    if mm or mp or me:
        missing.append((p, len(mm), len(mp), len(me)))
if missing:
    print("locale gaps:", missing)
    sys.exit(1)
print("json + locale coverage ok")
PY
python3 tests/ai_eval.py --dry-run >/dev/null
python3 tests/ai_eval_normalize_test.py
python3 tests/ai_eval_dataset_test.py
python3 tests/deterministic_checks_test.py
python3 tests/ai_observability_test.py | tail -3
python3 tests/ai_feedback_triage_test.py | tail -2
python3 tests/request_logging_test.py | tail -2
python3 tests/admin_metrics_test.py | tail -2
python3 tests/activation_funnel_test.py | tail -2
python3 tests/ocr_text_test.py | tail -2
python3 tests/search_fts_test.py | tail -3
python3 tests/restore_rollback_test.py | tail -2
python3 tests/offsite_backup_test.py | tail -2
python3 tests/i18n_glossary_test.py | tail -2
python3 tests/store_plan_test.py | tail -2
python3 tests/today_review_test.py | tail -2
python3 tests/guide_escalation_test.py | tail -2
python3 tests/ai_quality_test.py | tail -3
say "static ok"

if [ "$MODE" = "static" ]; then
  say "GATES OK ($MODE)"
  exit 0
fi

say "== security_review_test.py =="
python3 tests/security_review_test.py | tail -5

say "== isolated server =="
rm -rf "$TEST_DIR"
mkdir -p "$TEST_DIR"
PORT="${GCL_TEST_PORT:-8031}"
BASE="http://127.0.0.1:$PORT"
VERIFY_PORT="${GCL_TEST_VERIFY_PORT:-8032}"
export GCL_TEST_DIR="$TEST_DIR" GCL_TEST_PORT="$PORT" GCL_TEST_BASE="$BASE" GCL_TEST_OUT="$TEST_DIR" GCL_TEST_VERIFY_PORT="$VERIFY_PORT"
python3 tests/api_test_server.py > "$TEST_DIR/server.log" 2>&1 &
SERVER_PID=$!
cleanup() {
  kill "$SERVER_PID" 2>/dev/null || true
  wait "$SERVER_PID" 2>/dev/null || true
}
trap cleanup EXIT
for i in $(seq 1 60); do
  if curl -sS -o /dev/null --max-time 2 "$BASE/login" 2>/dev/null; then break; fi
  sleep 0.5
done
if ! curl -sS -o /dev/null --max-time 2 "$BASE/login"; then
  say "isolated server failed to start"; tail -30 "$TEST_DIR/server.log"; exit 1
fi
say "server up on $BASE pid=$SERVER_PID"

if [ "$MODE" = "full" ]; then
  say "== integration_test.py =="
  python3 tests/integration_test.py | tail -8
fi

say "== seed_ui_user.py =="
python3 tests/seed_ui_user.py >/dev/null

say "== quick_ui.js =="
(cd tests && node quick_ui.js | tail -12)

if [ "$MODE" = "full" ]; then
  say "== sprint1_ui_test.js =="
  (cd tests && node sprint1_ui_test.js | tail -12)
  say "== globalization_ui_test.js =="
  (cd tests && node globalization_ui_test.js | tail -12)
fi
say "== review_status_ui_test.js =="
(cd tests && node review_status_ui_test.js | tail -5)
say "== today_review_ui_test.js =="
(cd tests && node today_review_ui_test.js | tail -5)
say "== guide_escalation_ui_test.js =="
(cd tests && node guide_escalation_ui_test.js | tail -5)
say "== ocr_upload_recovery_ui_test.js =="
(cd tests && node ocr_upload_recovery_ui_test.js | tail -5)
say "== search_filter_ui_test.js =="
(cd tests && node search_filter_ui_test.js | tail -5)
say "== a11y_axe_test.js =="
(cd tests && node a11y_axe_test.js | tail -8)
say "== rtl_ui_test.js =="
(cd tests && node rtl_ui_test.js | tail -5)

say "GATES OK ($MODE) log=$LOG"
