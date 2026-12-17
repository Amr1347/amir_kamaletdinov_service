"""Разложение времени. Сервис запущен через app.main_timed.
Запуск: python -m scripts.decompose work  -> results/decompose_<метка>.csv"""
import csv
import statistics
import sys
import time
from pathlib import Path

import httpx

BASE = "http://127.0.0.1:8080"
REPEATS, WARMUP = 30, 5


def main(label):
    c = httpx.Client(base_url=BASE, timeout=300)
    tok = c.post("/api/login", json={"username": "demo", "password": "demo"}).json()["token"]
    c.headers["Authorization"] = "Bearer " + tok
    total = c.get("/api/tickets?size=1").json()["total"]
    mid = max(1, total // 20 // 2)
    last = max(1, total // 20)
    ops = {
        "login": lambda: c.post("/api/login", json={"username": "demo", "password": "demo"}),
        "categories": lambda: c.get("/api/categories"),
        "list_first_page": lambda: c.get("/api/tickets?page=1&size=20"),
        "list_middle_page": lambda: c.get(f"/api/tickets?page={mid}&size=20"),
        "list_last_page": lambda: c.get(f"/api/tickets?page={last}&size=20"),
        "list_filter_status": lambda: c.get("/api/tickets?status=closed&page=1&size=20"),
        "ticket_card": lambda: c.get("/api/tickets/100"),
        "create_ticket": lambda: c.post("/api/tickets", json={"title": "b", "body": "b", "category_id": 1}),
        "add_comment": lambda: c.post("/api/tickets/100/comments", json={"body": "b"}),
        "summary": lambda: c.get("/api/summary"),
    }
    rows = []
    for name, fn in ops.items():
        cl, sv, db, q = [], [], [], []
        for i in range(WARMUP + REPEATS):
            t = time.perf_counter()
            r = fn()
            ms = (time.perf_counter() - t) * 1000
            if r.status_code >= 400:
                raise SystemExit(f"{name}: {r.status_code} {r.text[:200]}")
            if i >= WARMUP:
                cl.append(ms)
                sv.append(float(r.headers["x-server-ms"]))
                db.append(float(r.headers["x-db-ms"]))
                q.append(int(r.headers["x-queries"]))
        row = {"operation": name, "client_p50": round(statistics.median(cl), 1),
               "server_p50": round(statistics.median(sv), 1), "db_p50": round(statistics.median(db), 1),
               "code_p50": round(statistics.median(sv) - statistics.median(db), 1), "queries": q[0]}
        rows.append(row)
        print(row)
    Path("results").mkdir(exist_ok=True)
    with open(f"results/decompose_{label}.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=rows[0].keys())
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    main(sys.argv[1])
