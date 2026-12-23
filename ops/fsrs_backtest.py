#!/usr/bin/env python3
"""复习调度回测与参数建议（只读数据库）。

用法：
  python3 ops/fsrs_backtest.py --db /opt/cuoti/mistakes.db
  python3 ops/fsrs_backtest.py --self-test

原理：
  按用户+题目回放 learning_events 的 review_right / review_wrong 序列：
  · 用事件发生前的稳定性 S 和间隔 t 计算预测可提取性 R = 1/(1+t/(9S))；
  · 与真实结果（right=1 / wrong=0）比较，计算 log-loss、Brier 和校准分桶；
  · 在网格上搜索 first_success / growth_base / growth_retrievability /
    difficulty_penalty / lapse_factor，给出比默认参数更优的组合和环境变量建议。
不会修改数据库；样本很少时会明确提示“仅供参考”。
"""
from __future__ import annotations

import argparse
import itertools
import json
import math
import os
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

DEFAULT_PARAMS = {
    "first_success": 3.0,
    "growth_base": 1.8,
    "growth_retrievability": 0.8,
    "difficulty_penalty": 0.05,
    "lapse_factor": 0.35,
}
GRID = {
    "first_success": [2.5, 3.0, 3.5],
    "growth_base": [1.5, 1.8, 2.1],
    "growth_retrievability": [0.4, 0.8, 1.2],
    "difficulty_penalty": [0.03, 0.05, 0.08],
    "lapse_factor": [0.25, 0.35, 0.45],
}


def parse_dt(s: str):
    s = str(s or "").strip()
    for fmt, n in (("%Y-%m-%d %H:%M:%S", 19), ("%Y-%m-%d", 10)):
        try:
            return datetime.strptime(s[:n], fmt)
        except Exception:
            pass
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).replace(tzinfo=None)
    except Exception:
        return None


def load_events(db_path: str):
    uri = "file:" + os.path.abspath(db_path) + "?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    conn.row_factory = sqlite3.Row
    try:
        cols = {r[1] for r in conn.execute("PRAGMA table_info(learning_events)")}
        if "learning_events" not in {
            r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }:
            return []
        conf_col = "confidence" if "confidence" in cols else "'' AS confidence"
        rows = conn.execute(
            "SELECT user_id, mistake_id, event_type, result, confidence, created_at"
            f" FROM learning_events WHERE event_type IN ('review_right','review_wrong')"
            f" ORDER BY user_id, mistake_id, created_at, id"
        ).fetchall()
    finally:
        conn.close()
    events = []
    for r in rows:
        dt = parse_dt(r["created_at"])
        if not dt:
            continue
        events.append({
            "user_id": int(r["user_id"]), "mistake_id": int(r["mistake_id"]),
            "result": str(r["result"] or ""),
            "confidence": str(r["confidence"] or "high"),
            "dt": dt,
        })
    return events


def simulate(events, params, target_retention=0.9):
    """回放事件，返回 (log_loss, brier, n_scored, buckets, avg_accuracy, avg_pred)."""
    state = {}
    loss = 0.0
    brier = 0.0
    scored = 0
    buckets = {i: {"pred_sum": 0.0, "actual": 0, "n": 0} for i in range(5)}
    actual_sum = 0.0
    pred_sum = 0.0
    for e in events:
        key = (e["user_id"], e["mistake_id"])
        st = state.get(key) or {
            "S": 0.0, "D": 5.0, "reps": 0, "lapses": 0, "last": None,
        }
        S, D, reps, lapses = st["S"], st["D"], st["reps"], st["lapses"]
        elapsed = 0.0
        if st["last"] is not None:
            elapsed = max(0.0, (e["dt"] - st["last"]).total_seconds() / 86400.0)
        R = 1.0 / (1.0 + elapsed / (9.0 * S)) if S > 0 else 0.0
        if S > 0 and reps > 0:
            y = 1.0 if e["result"] == "right" else 0.0
            p = min(0.99, max(0.01, R))
            loss += -(y * math.log(p) + (1.0 - y) * math.log(1.0 - p))
            brier += (p - y) ** 2
            scored += 1
            actual_sum += y
            pred_sum += p
            b = min(4, int(p * 5))
            buckets[b]["pred_sum"] += p
            buckets[b]["actual"] += int(y)
            buckets[b]["n"] += 1
        conf = e.get("confidence") or "high"
        if e["result"] == "right":
            if reps == 0 or S <= 0:
                S_new = max(1.0, params["first_success"] * (1.05 - 0.05 * (D - 5.0)))
                D_new = max(1.0, D - 0.05)
            else:
                growth = (params["growth_base"] + params["growth_retrievability"] * (1.0 - R)
                          - params["difficulty_penalty"] * (D - 5.0))
                growth = max(1.2, min(3.0, growth))
                S_new = min(365.0, max(S + 1.0, S * growth))
                D_new = max(1.0, D - 0.15)
            if conf == "low":
                S_new = max(1.0, S_new * 0.70)
                D_new = min(10.0, D_new + 0.25)
            elif conf == "medium":
                S_new = max(1.0, S_new * 0.90)
            state[key] = {"S": S_new, "D": D_new, "reps": reps + 1,
                          "lapses": lapses, "last": e["dt"]}
        else:
            S_new = 1.0 if (S <= 0 or reps == 0) else max(0.5, S * params["lapse_factor"])
            D_new = min(10.0, max(1.0, D + (0.8 if reps > 0 else 0.5)))
            state[key] = {"S": S_new, "D": D_new, "reps": reps,
                          "lapses": lapses + 1, "last": e["dt"]}
    cal = []
    for k in sorted(buckets):
        b = buckets[k]
        if b["n"]:
            cal.append({
                "bucket": f"{k * 20}-{(k + 1) * 20}%",
                "n": b["n"],
                "predicted": round(b["pred_sum"] / b["n"], 3),
                "actual": round(b["actual"] / b["n"], 3),
            })
    return {
        "log_loss": round(loss / scored, 4) if scored else None,
        "brier": round(brier / scored, 4) if scored else None,
        "n_scored": scored,
        "calibration": cal,
        "avg_accuracy": round(actual_sum / scored, 3) if scored else None,
        "avg_predicted": round(pred_sum / scored, 3) if scored else None,
    }


def fit(events, baseline=None):
    baseline = baseline or DEFAULT_PARAMS
    base_metrics = simulate(events, baseline)
    if not base_metrics["n_scored"]:
        return {"baseline": base_metrics, "best_params": dict(baseline),
                "best_metrics": base_metrics, "improvement": 0.0, "searched": 0,
                "note": "可评分事件不足（需要至少两次复习且前一次状态已知），暂无法拟合。"}
    keys = list(GRID)
    best_p, best_m = dict(baseline), base_metrics
    searched = 0
    for vals in itertools.product(*(GRID[k] for k in keys)):
        p = dict(zip(keys, vals))
        m = simulate(events, p)
        searched += 1
        if m["log_loss"] is not None and (best_m["log_loss"] is None or m["log_loss"] < best_m["log_loss"]):
            best_p, best_m = p, m
    improvement = 0.0
    if base_metrics["log_loss"] and best_m["log_loss"] is not None:
        improvement = round((base_metrics["log_loss"] - best_m["log_loss"]) / base_metrics["log_loss"] * 100, 1)
    return {
        "baseline": base_metrics,
        "best_params": best_p,
        "best_metrics": best_m,
        "improvement_pct": improvement,
        "searched": searched,
    }


def synthetic_events(n=160):
    """生成带稳定真实规律的合成事件，供 --self-test 验证拟合器可运行。"""
    events = []
    base = datetime(2026, 1, 1, 9, 0, 0)
    for i in range(n):
        from datetime import timedelta
        days = 0
        for j in range(3):
            days += (1, 4, 9)[j]
            events.append({
                "user_id": 1, "mistake_id": i + 1,
                "result": "right" if (i + j) % 5 != 0 else "wrong",
                "confidence": "high" if j else "low",
                "dt": base + timedelta(days=days, minutes=i % 30),
            })
    return events


def main_cli() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default="", help="mistakes.db 路径（只读打开）")
    ap.add_argument("--self-test", action="store_true")
    ap.add_argument("--out", default="", help="可选：报告 JSON 输出路径")
    args = ap.parse_args()
    if args.self_test:
        ev = synthetic_events()
        r = fit(ev)
        assert r["searched"] > 0 and r["best_metrics"]["log_loss"] is not None, r
        assert 0 <= r["best_metrics"]["brier"] <= 1, r
        print("SELF-TEST PASS", json.dumps({
            "events": len(ev), "scored": r["best_metrics"]["n_scored"],
            "baseline_logloss": r["baseline"]["log_loss"],
            "best_logloss": r["best_metrics"]["log_loss"],
            "best_params": r["best_params"],
        }, ensure_ascii=False))
        return 0
    if not args.db:
        ap.error("请提供 --db，或使用 --self-test")
    events = load_events(args.db)
    report = {
        "db": os.path.abspath(args.db),
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "events": len(events),
        "items": len({(e["user_id"], e["mistake_id"]) for e in events}),
        "fit": fit(events) if events else {"note": "learning_events 中没有复习事件"},
    }
    if args.out:
        Path(args.out).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    best = (report["fit"] or {}).get("best_params") or {}
    if best:
        print("\n建议环境变量（写入 /opt/cuoti/.cuoti.env 并重启生效）：")
        mapping = {
            "first_success": "FSRS_FIRST_SUCCESS",
            "growth_base": "FSRS_GROWTH_BASE",
            "growth_retrievability": "FSRS_GROWTH_RETRIEVABILITY",
            "difficulty_penalty": "FSRS_DIFFICULTY_PENALTY",
            "lapse_factor": "FSRS_LAPSE_FACTOR",
        }
        for k, env in mapping.items():
            print(f"{env}={best.get(k, DEFAULT_PARAMS[k])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main_cli())
