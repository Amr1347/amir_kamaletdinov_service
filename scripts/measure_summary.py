"""Один вызов сводки: число запросов к базе, ответ, время.
Запуск при работающем сервисе: python -m scripts.measure_summary loop|sql
(режим должен совпадать с SUMMARY_MODE, с которым запущен сервис)"""
import json
import statistics
import sys
import time
from pathlib import Path

import httpx
import psycopg

from app.config import DATABASE_URL

mode = sys.argv[1] if len(sys.argv) > 1 else "sql"
BASE = "http://127.0.0.1:8080"
with psycopg.connect(DATABASE_URL, autocommit=True) as db:
    db.execute("CREATE EXTENSION IF NOT EXISTS pg_stat_statements")
    with httpx.Client(base_url=BASE, timeout=60) as c:
        r = c.post("/api/login", json={"username": "demo", "password": "demo"})
        r.raise_for_status()
        c.headers["Authorization"] = "Bearer " + r.json()["token"]
        c.get("/api/summary")  # прогрев
        db.execute("SELECT pg_stat_statements_reset()")
        one = c.get("/api/summary").json()
        rows = db.execute(
            "SELECT query, calls FROM pg_stat_statements "
            "WHERE (query ILIKE '%tickets%' OR query ILIKE '%categories%') AND query NOT ILIKE '%pg_stat%' "
            "ORDER BY calls DESC, query").fetchall()
        times = []
        for _ in range(30):
            t0 = time.perf_counter()
            c.get("/api/summary").raise_for_status()
            times.append((time.perf_counter() - t0) * 1000)
total = sum(n for _, n in rows)
print("режим:", mode)
print("запросов к базе за один вызов:", total)
for q, n in rows:
    print(f"  x{n}: {q[:110]}")
print("строк по категориям:", len(one["by_category"]))
print("контроль: open_total=%s violated_total=%s violated_share=%s" % (one["open_total"], one["violated_total"], one["violated_share"]))
print("время, мс: p50=%.1f max=%.1f (30 вызовов)" % (statistics.median(times), max(times)))
Path("results").mkdir(exist_ok=True)
Path(f"results/summary_{mode}.json").write_text(json.dumps(
    {"mode": mode, "queries": total, "rows": len(one["by_category"]), "open_total": one["open_total"],
     "violated_total": one["violated_total"], "violated_share": one["violated_share"],
     "p50_ms": round(statistics.median(times), 1)}, ensure_ascii=False, indent=2), encoding="utf-8")
