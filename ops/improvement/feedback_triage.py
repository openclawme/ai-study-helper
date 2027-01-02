#!/usr/bin/env python3
"""AI feedback attribution & reproduction queue builder.

Inputs (choose one):
  --db PATH     Read an isolated/local SQLite database (read-only URI), e.g. tests/.artifacts/.../api.db
  --csv PATH    Read an admin CSV exported via /api/admin/ai-feedback/export
  --json PATH   Read an admin JSON response exported via /api/admin/ai-feedback

Outputs (default dir ops/improvement/state/feedback/, gitignored runtime state):
  triage_<timestamp>.json + latest.json
  triage_<timestamp>.md   + latest.md

The queue contains feedback rows (default status=new) with target/reason/model/prompt versions,
so each loop can turn confirmed errors into eval cases. It never connects to production directly
and never includes user media or question text from the database.
"""
import argparse
import csv
import json
import sqlite3
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUT = ROOT / "ops" / "improvement" / "state" / "feedback"
FIELDS = ("id", "created_at", "mistake_id", "target", "reason", "detail",
          "status", "model_version", "prompt_version")


def _clean_detail(v, limit=200):
    s = " ".join(str(v or "").split())
    return s[:limit]


def _norm_row(r):
    out = {}
    for k in FIELDS:
        v = r.get(k, "") if isinstance(r, dict) else ""
        if k in ("id", "mistake_id"):
            try:
                v = int(v or 0)
            except Exception:
                v = 0
        else:
            v = str(v or "").strip()
        out[k] = v
    out["model_version"] = out["model_version"] or "unknown"
    out["prompt_version"] = out["prompt_version"] or "unknown"
    out["status"] = out["status"] or "new"
    out["detail"] = _clean_detail(out["detail"])
    return out


def load_rows(args, since: str):
    if args.db:
        uri = "file:" + str(Path(args.db).resolve()) + "?mode=ro"
        conn = sqlite3.connect(uri, uri=True)
        conn.row_factory = sqlite3.Row
        try:
            cols = {r[1] for r in conn.execute("PRAGMA table_info(ai_feedback)")}
            mv = "COALESCE(NULLIF(model_version,''),'unknown')" if "model_version" in cols else "'unknown'"
            pv = "COALESCE(NULLIF(prompt_version,''),'unknown')" if "prompt_version" in cols else "'unknown'"
            rows = conn.execute(
                f"SELECT id, created_at, mistake_id, target, reason, detail, status,"
                f" {mv} AS model_version, {pv} AS prompt_version"
                " FROM ai_feedback WHERE created_at>=? ORDER BY id", (since,)).fetchall()
            return [_norm_row(dict(r)) for r in rows]
        finally:
            conn.close()
    if args.csv:
        rows = []
        with open(args.csv, "r", encoding="utf-8-sig", newline="") as f:
            for d in csv.DictReader(f):
                rows.append(_norm_row(d))
        return rows
    if args.json:
        data = json.loads(Path(args.json).read_text(encoding="utf-8"))
        raw = []
        for key in ("repro_queue", "recent"):
            for x in (data.get(key) or []):
                if isinstance(x, dict):
                    raw.append(x)
        seen, rows = set(), []
        for x in raw:
            rid = str(x.get("id") or "")
            if rid and rid in seen:
                continue
            seen.add(rid)
            rows.append(_norm_row(x))
        return rows
    raise SystemExit("需要 --db / --csv / --json 之一")


def summarize(rows, days: int, status_filter: str = "new"):
    counts = lambda key: [
        {key: k, "n": v}
        for k, v in sorted(Counter(r[key] for r in rows).items(), key=lambda kv: (-kv[1], kv[0]))
    ]
    pair = Counter((r["target"], r["reason"]) for r in rows)
    by_target_reason = [
        {"target": t, "reason": rr, "n": n}
        for (t, rr), n in sorted(pair.items(), key=lambda kv: (-kv[1], kv[0]))
    ]
    status = status_filter or "new"
    queue = [r for r in rows if r["status"] == status]
    queue_sorted = sorted(queue, key=lambda r: (r["target"], r["reason"], -int(r["id"] or 0)))
    return {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "days": days,
        "total": len(rows),
        "queue_status": status,
        "queue_count": len(queue_sorted),
        "by_target": counts("target"),
        "by_reason": counts("reason"),
        "by_model": counts("model_version"),
        "by_prompt": counts("prompt_version"),
        "by_status": counts("status"),
        "by_target_reason": by_target_reason,
        "repro_queue": queue_sorted,
    }


def render_markdown(data):
    def table(title, key, rows):
        lines = [f"### {title}", ""]
        if not rows:
            lines += ["（无）", ""]
            return lines
        lines += [f"| {key} | 数量 |", "|---|---:|"]
        for r in rows:
            lines.append(f"| {r[key]} | {r['n']} |")
        lines.append("")
        return lines
    lines = [
        "# AI 纠错反馈待复现清单",
        "",
        f"- 生成时间：{data['generated_at']}",
        f"- 统计窗口：近 {data['days']} 天",
        f"- 反馈总数：{data['total']}；待复现（status={data['queue_status']}）：{data['queue_count']}",
        "",
        "## 归因聚合",
        "",
    ]
    lines += table("按对象（target）", "target", data["by_target"])
    lines += table("按原因（reason）", "reason", data["by_reason"])
    lines += table("按模型版本", "model_version", data["by_model"])
    lines += table("按提示词版本", "prompt_version", data["by_prompt"])
    lines += table("按状态", "status", data["by_status"])
    lines += ["### 按对象 × 原因", ""]
    if data["by_target_reason"]:
        lines += ["| 对象 | 原因 | 数量 |", "|---|---|---:|"]
        for r in data["by_target_reason"]:
            lines.append(f"| {r['target']} | {r['reason']} | {r['n']} |")
    else:
        lines.append("（无）")
    lines += ["", f"## 待复现清单（status={data['queue_status']}）", ""]
    q = data["repro_queue"]
    if not q:
        lines.append("（没有待复现反馈）")
    else:
        lines += [
            "| id | 时间 | 题目ID | 对象 | 原因 | 模型版本 | 提示词版本 | 用户补充（截断） |",
            "|---:|---|---:|---|---|---|---|---|",
        ]
        for r in q:
            detail = str(r.get("detail") or "").replace("|", "\\|")
            lines.append(
                f"| {r['id']} | {r['created_at']} | {r['mistake_id']} | {r['target']} | "
                f"{r['reason']} | {r['model_version']} | {r['prompt_version']} | {detail} |")
    lines += [
        "",
        "## 建议复现流程",
        "",
        "1. 在隔离环境按 mistake_id / target / reason 复现对应 AI 输出（勿在报告里粘贴用户原图/题干全文）。",
        "2. 确认是模型错误、复核未拦截还是 UI/文案问题；归类到目标模型版本与提示词版本。",
        "3. 修复后补入 `tests/ai_eval_cases.json` 回归用例与对应确定性/复核测试。",
        "4. 处理完的用户反馈在后台/数据库中按流程标记状态，避免重复复现。",
        "",
    ]
    return "\n".join(lines)


def run(args):
    since = (datetime.now() - timedelta(days=max(1, int(args.days or 30)))).strftime("%Y-%m-%d %H:%M:%S")
    rows = load_rows(args, since)
    rows = [r for r in rows if r["created_at"] >= since]
    data = summarize(rows, max(1, int(args.days or 30)), args.status)
    outdir = Path(args.out_dir).resolve() if args.out_dir else DEFAULT_OUT
    outdir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    json_text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    md_text = render_markdown(data)
    (outdir / f"triage_{ts}.json").write_text(json_text, encoding="utf-8")
    (outdir / f"triage_{ts}.md").write_text(md_text, encoding="utf-8")
    (outdir / "latest.json").write_text(json_text, encoding="utf-8")
    (outdir / "latest.md").write_text(md_text, encoding="utf-8")
    print(f"feedback triage: total={data['total']} queue={data['queue_count']} "
          f"-> {outdir / 'latest.md'}")
    return data


def main():
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--db", help="SQLite DB path (isolated/local only; read-only)")
    g.add_argument("--csv", help="Admin feedback CSV export path")
    g.add_argument("--json", help="Admin ai-feedback JSON response path")
    ap.add_argument("--days", type=int, default=30)
    ap.add_argument("--status", default="new", help="Status used for repro queue (default new)")
    ap.add_argument("--out-dir", default="")
    args = ap.parse_args()
    run(args)


if __name__ == "__main__":
    main()
