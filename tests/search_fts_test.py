#!/usr/bin/env python3
"""Tests for FTS5 search, LIKE fallback, multidimensional filters, and 1000+ item performance."""
import json
import os
import shutil
import sqlite3
import statistics
import sys
import time
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ART = Path(__file__).resolve().parent / ".artifacts" / "search_fts_test"
shutil.rmtree(ART, ignore_errors=True)
ART.mkdir(parents=True, exist_ok=True)
os.environ["DEEPSEEK_API_KEY"] = "sk-local-unit-test"
sys.path.insert(0, str(ROOT))
import main  # noqa: E402
from fastapi import HTTPException  # noqa: E402

main.DB_PATH = str(ART / "search.db")
main.init_db()
now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
checks = 0


def check(name, cond, detail=None):
    global checks
    if not cond:
        raise AssertionError(f"{name}: {detail}")
    checks += 1
    print("ok", name)


def mk_user(name):
    with closing(main.get_conn()) as conn, conn:
        return int(conn.execute(
            "INSERT INTO users(username,pw_hash,created_at) VALUES (?,?,?)",
            (name, "x", now)).lastrowid)


def mk_mistake(uid, title, tag="数学-测试", clean_text="", subject="数学", kind="mistake",
               graded=0, error_tags=None, solution_json="", source="照片",
               created="2026-12-05 10:00:00", deleted_at="",
               variant_result="", review_reps=0, review_stability=0.0, review_stage=0,
               review_due_at="", mid=None):
    cols = ("user_id,subject,tag,title,clean_text,analysis,kind,graded,source,created_at,"
            "deleted_at,error_tags,solution_json,variant_result,review_reps,"
            "review_stability,review_stage,review_due_at,ai_status")
    vals = (uid, subject, tag, title, clean_text or title, "分析", kind, graded, source,
            created, deleted_at, json.dumps(error_tags or [], ensure_ascii=False),
            solution_json, variant_result, review_reps, review_stability, review_stage,
            review_due_at, "ok")
    with closing(main.get_conn()) as conn, conn:
        if mid is not None:
            cur = conn.execute(f"INSERT INTO mistakes(id,{cols}) VALUES (?,{','.join('?'*19)})",
                               (mid, *vals))
        else:
            cur = conn.execute(f"INSERT INTO mistakes({cols}) VALUES ({','.join('?'*19)})", vals)
        return int(cur.lastrowid)


def ids(res):
    return [int(x["id"]) for x in res["items"]]


uid = mk_user("fts_u1")
other_uid = mk_user("fts_u2")
m1 = mk_mistake(
    uid, "二次函数动点综合题", "数学-二次函数",
    "已知抛物线 $y=x^2-2x-3$，求顶点坐标与对称轴。",
    subject="数学", kind="mistake", error_tags=["concept", "method"],
    solution_json='{"answer":"x=1"}', source="照片", created="2026-12-01 10:00:00",
    variant_result="right", review_reps=2, review_stability=8.0, review_stage=2,
    review_due_at="2020-01-01")
m2 = mk_mistake(
    uid, "几何证明等腰三角形", "数学-几何证明",
    "如图，在三角形 $ABC$ 中，$AB=AC$，求证 $AD\\perp BC$。",
    subject="数学", kind="classic", error_tags=["reading"], solution_json="",
    source="《期中卷》第 2 页", created="2026-12-05 09:00:00",
    review_due_at="2099-01-01")
m3 = mk_mistake(
    uid, "电路欧姆定律计算", "物理-电路分析",
    "两个电阻串联接在 6V 电源上，R1=2Ω，R2=4Ω，求电流。",
    subject="物理", kind="mistake", error_tags=["calculation"],
    solution_json='{"answer":"1A"}', source="照片", created="2026-12-10 12:00:00",
    variant_result="wrong", review_reps=1, review_stability=2.0, review_stage=0,
    review_due_at="2099-01-01")
m_deleted = mk_mistake(uid, "已删二次函数题", "数学-二次函数", "抛物线已删除", deleted_at=now)
m_other = mk_mistake(other_uid, "别人的二次函数", "数学-二次函数", "别人的抛物线")

tok = main._uid.set(uid)
try:
    # ── FTS5 search correctness + register ──────────────────────────────
    r = main.list_mistakes(q="二次函数")
    check("fts5 title search", r["search_mode"] == "fts5" and ids(r) == [m1]
          and r["total"] == 1, r)
    check("fts5 excludes deleted and other users",
          m_deleted not in ids(r) and m_other not in ids(r), ids(r))
    r = main.list_mistakes(q="等腰三角形")
    check("fts5 title substring search", r["search_mode"] == "fts5" and ids(r) == [m2], r)
    r = main.list_mistakes(q="抛物线")
    check("fts5 clean_text Chinese search", r["search_mode"] == "fts5" and ids(r) == [m1], r)
    r = main.list_mistakes(q="电路分析")
    check("fts5 tag search", r["search_mode"] == "fts5" and ids(r) == [m3], r)
    r = main.list_mistakes(q="x^2")
    check("fts5 punctuation/formula query safe",
          r["search_mode"] == "fts5" and ids(r) == [m1], r)
    r = main.list_mistakes(q="AB=AC")
    check("fts5 ascii/punctuation query", r["search_mode"] == "fts5" and ids(r) == [m2], r)
    r = main.list_mistakes(q="函数")
    check("short query falls back to LIKE",
          r["search_mode"] == "like" and ids(r) == [m1], r)
    r = main.list_mistakes(q='二次 " OR 1=1 --')
    check("fts query injection is treated as literal phrase",
          r["search_mode"] == "fts5" and r["total"] == 0, r)
    r = main.list_mistakes(q="   ")
    check("blank query uses no search mode", r["search_mode"] == "none"
          and set(ids(r)) == {m1, m2, m3}, r)

    # ── multidimensional filters ────────────────────────────────────────
    check("filter subject", set(ids(main.list_mistakes(subject="数学"))) == {m1, m2})
    check("filter kind", ids(main.list_mistakes(kind="classic")) == [m2])
    check("filter tag exact", ids(main.list_mistakes(tag="数学-二次函数")) == [m1])
    check("filter error_tag concept", ids(main.list_mistakes(error_tag="concept")) == [m1])
    check("filter error_tag calculation", ids(main.list_mistakes(error_tag="calculation")) == [m3])
    try:
        main.list_mistakes(error_tag="not_a_real_tag")
        check("invalid error_tag rejected", False)
    except HTTPException as ex:
        check("invalid error_tag 400", ex.status_code == 400, ex.detail)
    check("filter has_solution true",
          set(ids(main.list_mistakes(has_solution=True))) == {m1, m3})
    check("filter has_solution false", ids(main.list_mistakes(has_solution=False)) == [m2])
    check("filter mastered true", ids(main.list_mistakes(mastered=True)) == [m1])
    check("filter mastered false", set(ids(main.list_mistakes(mastered=False))) == {m2, m3})
    check("filter source exact", set(ids(main.list_mistakes(source="照片"))) == {m1, m3})
    check("filter date range",
          set(ids(main.list_mistakes(date_from="2026-12-05", date_to="2026-12-10"))) == {m2, m3})
    check("filter date_from only", set(ids(main.list_mistakes(date_from="2026-12-06"))) == {m3})
    try:
        main.list_mistakes(date_from="2026/12/01")
        check("invalid date rejected", False)
    except HTTPException as ex:
        check("invalid date_from 400", ex.status_code == 400, ex.detail)
    try:
        main.list_mistakes(date_to="bad")
        check("invalid date_to rejected", False)
    except HTTPException as ex:
        check("invalid date_to 400", ex.status_code == 400, ex.detail)
    check("filter due", ids(main.list_mistakes(due=True)) == [m1])
    r = main.list_mistakes(subject="数学", error_tag="reading", has_solution=False,
                           mastered=False, kind="classic", q="等腰三角形")
    check("combined filters + search",
          r["search_mode"] == "fts5" and ids(r) == [m2], r)
    r = main.list_mistakes(subject="数学", q="抛物线")
    check("combined filter narrows search", ids(r) == [m1], r)
    r = main.list_mistakes(subject="物理", q="抛物线")
    check("combined filter excludes non-match", r["total"] == 0, r)
    r = main.list_mistakes(limit=1, offset=1, order="time_asc")
    check("filtered list pagination",
          r["total"] == 3 and len(r["items"]) == 1 and r["limit"] == 1 and r["offset"] == 1, r)

    # ── triggers keep index in sync on update/delete ────────────────────
    m_upd = mk_mistake(uid, "旧标题电磁感应", "物理-电磁感应", "旧题干内容甲乙丙")
    r = main.list_mistakes(q="电磁感应")
    check("trigger indexed new insert", ids(r) == [m_upd], r)
    with closing(main.get_conn()) as conn, conn:
        conn.execute("UPDATE mistakes SET title=?, tag=?, clean_text=? WHERE id=?",
                     ("新标题浮力计算", "物理-浮力", "新题干内容丁戊己", m_upd))
    r_old = main.list_mistakes(q="电磁感应")
    r_new = main.list_mistakes(q="浮力计算")
    r_text = main.list_mistakes(q="丁戊己")
    check("update trigger removes old terms and indexes new",
          r_old["total"] == 0 and ids(r_new) == [m_upd] and ids(r_text) == [m_upd],
          (r_old, r_new, r_text))
    with closing(main.get_conn()) as conn, conn:
        conn.execute("DELETE FROM mistakes WHERE id=?", (m_upd,))
    check("delete trigger removes row", main.list_mistakes(q="浮力计算")["total"] == 0)
    with closing(main.get_conn()) as conn, conn:
        conn.execute("UPDATE mistakes SET deleted_at=? WHERE id=?", (now, m2))
    check("soft delete hidden from FTS", main.list_mistakes(q="等腰三角形")["total"] == 0)
    with closing(main.get_conn()) as conn, conn:
        conn.execute("UPDATE mistakes SET deleted_at='' WHERE id=?", (m2,))

    # ── simulated old DB / broken FTS fallback ──────────────────────────
    with closing(main.get_conn()) as conn, conn:
        for t in main.MISTAKES_FTS_TRIGGERS:
            conn.execute(f"DROP TRIGGER IF EXISTS {t}")
        conn.execute("DROP TABLE IF EXISTS mistakes_fts")
    m_legacy = mk_mistake(uid, "旧库历史材料题", "历史-近代史", "旧库里的材料分析甲乙")
    r = main.list_mistakes(q="历史材料")
    check("missing FTS table falls back to LIKE",
          r["search_mode"] == "like" and ids(r) == [m_legacy], r)
    with closing(main.get_conn()) as conn, conn:
        ok = main._setup_mistakes_fts(conn)
        names = {x[0] for x in conn.execute(
            "SELECT name FROM sqlite_master WHERE type IN ('table','trigger')").fetchall()}
    check("re-setup creates FTS, triggers and rebuilds existing rows",
          ok and "mistakes_fts" in names
          and all(t in names for t in main.MISTAKES_FTS_TRIGGERS), names)
    r = main.list_mistakes(q="历史材料")
    check("rebuilt index serves legacy rows via fts5",
          r["search_mode"] == "fts5" and ids(r) == [m_legacy], r)
    # Corrupt/incompatible FTS table: query raises -> falls back to LIKE
    with closing(main.get_conn()) as conn, conn:
        conn.execute("DROP TABLE mistakes_fts")
        conn.execute("CREATE TABLE mistakes_fts (x TEXT)")
    r = main.list_mistakes(q="历史材料")
    check("broken FTS query falls back to LIKE",
          r["search_mode"] == "like" and ids(r) == [m_legacy], r)
    with closing(main.get_conn()) as conn, conn:
        conn.execute("DROP TABLE mistakes_fts")
    r = main.list_mistakes(q="历史材料")
    check("still safe after dropping broken table",
          r["search_mode"] == "like" and ids(r) == [m_legacy], r)
finally:
    main._uid.reset(tok)

# ── 1000+ items performance test ────────────────────────────────────────
main.DB_PATH = str(ART / "perf.db")
main.init_db()
puid = mk_user("perf_user")
N = 1100
rows = []
for i in range(1, N + 1):
    unique = "唯一考点甲乙丙" if i == 777 else ""
    title = f"数学题干第{i}题 二次函数综合"
    clean = ("已知函数与几何图形综合问题，" + ("基础条件与推导步骤。" * 18)
             + f"编号{i}。" + unique)
    rows.append((puid, "数学", "数学-二次函数", title, clean, "分析", "mistake", 0,
                 "照片", f"2026-11-{(i % 28) + 1:02d} 10:00:00", "", "[]", "", "", 0, 0.0,
                 0, "", "ok"))
with closing(main.get_conn()) as conn, conn:
    conn.executemany(
        "INSERT INTO mistakes(user_id,subject,tag,title,clean_text,analysis,kind,graded,"
        "source,created_at,deleted_at,error_tags,solution_json,variant_result,review_reps,"
        "review_stability,review_stage,review_due_at,ai_status)"
        " VALUES (" + ",".join("?" * 19) + ")", rows)
    conn.execute("INSERT INTO mistakes(user_id,subject,tag,title,clean_text,analysis,kind,"
                 "graded,source,created_at,deleted_at,error_tags,solution_json,variant_result,"
                 "review_reps,review_stability,review_stage,review_due_at,ai_status)"
                 " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                 (puid, "物理", "物理-浮力", "物理浮力专项题", "物体浸没在水中受到的浮力是多少",
                  "分析", "mistake", 0, "照片", "2026-12-20 10:00:00", "", "[]", "", "", 0,
                  0.0, 0, "", "ok"))
tok = main._uid.set(puid)
try:
    t0 = time.perf_counter()
    r = main.list_mistakes(q="唯一考点甲乙丙")
    setup_ms = (time.perf_counter() - t0) * 1000
    check("1000+ corpus unique FTS hit",
          r["search_mode"] == "fts5" and r["total"] == 1
          and r["items"][0]["title"].startswith("数学题干第777题"), r["total"])
    r = main.list_mistakes(q="浮力专项")
    check("1000+ corpus finds physical item", r["total"] == 1, r["total"])
    r = main.list_mistakes(q="二次函数", limit=100, offset=0)
    check("1000+ corpus common term pagination",
          r["search_mode"] == "fts5" and r["total"] == N and len(r["items"]) == 100, r["total"])
    # Warm up, then measure 25 FTS queries.
    for _ in range(3):
        main.list_mistakes(q="唯一考点甲乙丙")
        main.list_mistakes(q="二次函数", limit=100)
    lat = []
    for i in range(25):
        q = "唯一考点甲乙丙" if i % 2 == 0 else "二次函数"
        t0 = time.perf_counter()
        res = main.list_mistakes(q=q, limit=100)
        lat.append((time.perf_counter() - t0) * 1000)
        check_once = res["search_mode"] == "fts5"
    med = statistics.median(lat)
    p95 = sorted(lat)[int(len(lat) * 0.95) - 1]
    check("1000+ FTS search latency budget",
          all(l >= 0 for l in lat) and med < 150 and p95 < 300
          and check_once, {"median_ms": round(med, 2), "p95_ms": round(p95, 2),
                           "setup_ms": round(setup_ms, 2), "n": N})
    print(f"perf: n={N} fts_median_ms={med:.2f} fts_p95_ms={p95:.2f} setup_ms={setup_ms:.2f}")
finally:
    main._uid.reset(tok)

print(f"PASS search FTS test ({checks} checks)")
