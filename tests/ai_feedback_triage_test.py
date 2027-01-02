#!/usr/bin/env python3
"""Tests for AI feedback version capture, admin aggregation/export and triage script."""
import csv
import io
import json
import os
import shutil
import subprocess
import sys
from contextlib import closing
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ART = Path(__file__).resolve().parent / ".artifacts" / "ai_feedback_triage_test"
shutil.rmtree(ART, ignore_errors=True)
ART.mkdir(parents=True, exist_ok=True)
os.environ["DEEPSEEK_API_KEY"] = "sk-local-unit-test"
sys.path.insert(0, str(ROOT))
import main  # noqa: E402

main.DB_PATH = str(ART / "triage.db")
main.init_db()
now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
checks = 0


def check(name, cond, detail=None):
    global checks
    if not cond:
        raise AssertionError(f"{name}: {detail}")
    checks += 1
    print("ok", name)


with closing(main.get_conn()) as conn, conn:
    cols = {r[1] for r in conn.execute("PRAGMA table_info(ai_feedback)")}
    check("ai_feedback has version columns",
          {"model_version", "prompt_version"} <= cols, cols)
    uid = int(conn.execute(
        "INSERT INTO users(username,pw_hash,created_at,plan,quota_period,"
        " free_q_used,free_chat_used,free_anim_used,boost_q,boost_chat,boost_anim)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        ("fbtest", "x", now, "free", main._quota_period(), 0, 0, 0, 0, 0, 0)).lastrowid)
    mids = []
    for i in range(3):
        mids.append(int(conn.execute(
            "INSERT INTO mistakes(subject,tag,title,clean_text,analysis,kind,source,"
            " user_id,ai_status,created_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
            ("数学", "方程", f"题{i}", "解方程 x+1=2", "", "mistake", "照片",
             uid, "ok", now)).lastrowid))

# A solution feedback should capture the version from the latest solution_generate log.
with closing(main.get_conn()) as conn, conn:
    conn.execute(
        "INSERT INTO ai_quality_log (created_at, user_id, mistake_id, stage, ok, model,"
        " prompt_version, latency_ms, detail) VALUES (?,?,?,?,?,?,?,?,?)",
        (now, uid, mids[0], "solution_generate", 1, "model-X", "prompt-Y", 10, "ok"))

tok = main._uid.set(uid)
try:
    r1 = main.submit_ai_feedback(mids[0], main.AIFeedbackReq(
        target="solution", reason="wrong_step", detail="第二步错了"))
    r2 = main.submit_ai_feedback(mids[1], main.AIFeedbackReq(
        target="variant", reason="wrong_answer", detail="变式题答案不对"))
    r3 = main.submit_ai_feedback(mids[2], main.AIFeedbackReq(
        target="figure", reason="wrong_figure", detail="图不对"))
    r4 = main.submit_ai_feedback(mids[2], main.AIFeedbackReq(
        target="chat", reason="other", detail="讲解方式不喜欢"))
finally:
    main._uid.reset(tok)

with closing(main.get_conn()) as conn:
    rows = {r["id"]: dict(r) for r in conn.execute("SELECT * FROM ai_feedback")}
check("feedback ids returned", all(x.get("id") for x in (r1, r2, r3, r4)))
a = rows[r1["id"]]
check("solution feedback captures logged model/prompt",
      a["model_version"] == "model-X" and a["prompt_version"] == "prompt-Y", a)
b = rows[r2["id"]]
check("variant feedback captures variant prompt",
      b["model_version"] == main.MODEL_NAME and b["prompt_version"] == main.VARIANT_PROMPT_VERSION, b)
c = rows[r3["id"]]
check("figure feedback captures figure prompt",
      c["prompt_version"] == main.AI_FEEDBACK_DEFAULT_PROMPTS["figure"], c)

# Legacy row with empty version + spreadsheet formula-like detail for CSV safety.
with closing(main.get_conn()) as conn, conn:
    legacy_id = int(conn.execute(
        "INSERT INTO ai_feedback (user_id, mistake_id, target, reason, detail, status, created_at)"
        " VALUES (?,?,?,?,?,?,?)",
        (uid, mids[0], "ocr", "ocr_error", "=SUM(A1:A2)", "new", now)).lastrowid)

agg = main.admin_ai_feedback(days=30, limit=100)
check("admin aggregates by model",
      any(x["model_version"] == "model-X" and x["n"] >= 1 for x in agg["by_model"])
      and any(x["model_version"] == "unknown" for x in agg["by_model"]), agg["by_model"])
check("admin aggregates by prompt",
      any(x["prompt_version"] == "prompt-Y" for x in agg["by_prompt"]), agg["by_prompt"])
check("admin aggregates target x reason",
      any(x["target"] == "solution" and x["reason"] == "wrong_step"
          for x in agg["by_target_reason"]), agg["by_target_reason"])
check("admin returns repro queue + export url",
      agg["new_count"] >= 5 and len(agg["repro_queue"]) >= 5
      and "export_url" in agg and "ai-feedback/export" in agg["export_url"]
      and all("model_version" in x and "prompt_version" in x for x in agg["repro_queue"]), agg)

# CSV export
resp = main.admin_ai_feedback_export(days=30)
body = resp.body.decode("utf-8-sig")
check("csv export response headers",
      "text/csv" in (resp.media_type or "") and "attachment" in resp.headers.get("content-disposition", ""),
      dict(resp.headers))
reader = list(csv.DictReader(io.StringIO(body)))
check("csv export rows + headers",
      len(reader) == 5 and {"id", "target", "reason", "model_version",
                            "prompt_version", "detail"} <= set(reader[0].keys()), reader[:2])
legacy_row = next((x for x in reader if x["id"] == str(legacy_id)), None)
check("csv export prevents formula injection",
      legacy_row and legacy_row["detail"].startswith("'="), legacy_row)
check("csv export version values present",
      any(x["model_version"] == "model-X" and x["prompt_version"] == "prompt-Y" for x in reader),
      reader[:3])

# Triage script: --db, --csv, --json
script = ROOT / "ops" / "improvement" / "feedback_triage.py"
out_db = ART / "out_db"
p = subprocess.run([sys.executable, str(script), "--db", main.DB_PATH,
                    "--out-dir", str(out_db), "--days", "30"],
                   capture_output=True, text=True)
check("triage --db runs", p.returncode == 0 and (out_db / "latest.md").exists(), p.stderr)
data = json.loads((out_db / "latest.json").read_text(encoding="utf-8"))
md = (out_db / "latest.md").read_text(encoding="utf-8")
check("triage --db aggregates + queue",
      data["total"] == 5 and data["queue_count"] == 5
      and any(x["model_version"] == "model-X" for x in data["by_model"])
      and data["by_prompt"] and "待复现清单" in md
      and "wrong_step" in md and "model-X" in md, data)
check("triage md keeps formula-like details safe",
      "=SUM(A1:A2)" in md or "'=SUM(A1:A2)" in md, md[:300])

csv_path = ART / "export.csv"
csv_path.write_text(body, encoding="utf-8-sig")
out_csv = ART / "out_csv"
p = subprocess.run([sys.executable, str(script), "--csv", str(csv_path),
                    "--out-dir", str(out_csv), "--days", "30"],
                   capture_output=True, text=True)
check("triage --csv runs", p.returncode == 0, p.stderr)
data_csv = json.loads((out_csv / "latest.json").read_text(encoding="utf-8"))
check("triage --csv matches db total/queue",
      data_csv["total"] == 5 and data_csv["queue_count"] == 5, data_csv)

json_path = ART / "admin.json"
json_path.write_text(json.dumps(agg, ensure_ascii=False), encoding="utf-8")
out_json = ART / "out_json"
p = subprocess.run([sys.executable, str(script), "--json", str(json_path),
                    "--out-dir", str(out_json), "--days", "30", "--status", "new"],
                   capture_output=True, text=True)
check("triage --json runs", p.returncode == 0, p.stderr)
data_json = json.loads((out_json / "latest.json").read_text(encoding="utf-8"))
check("triage --json from admin response",
      data_json["queue_count"] >= 5 and data_json["total"] >= 5, data_json["queue_count"])

print(f"PASS ai feedback triage test ({checks} checks)")
