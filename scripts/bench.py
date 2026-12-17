"""Р—Р°РјРµСЂС‹ РІСЂРµРјРµРЅРё РѕС‚РІРµС‚Р°. РЎРµСЂРІРёСЃ РґРѕР»Р¶РµРЅ Р±С‹С‚СЊ Р·Р°РїСѓС‰РµРЅ: uvicorn app.main:app --port 8080
Р—Р°РїСѓСЃРє: python -m scripts.bench small   (РёР»Рё work)
Р РµР·СѓР»СЊС‚Р°С‚: results/<РјРµС‚РєР°>.csv"""
import csv
import statistics
import sys
import time
from pathlib import Path

import httpx

BASE = "http://127.0.0.1:8080"
REPEATS = 30
WARMUP = 5


def pct(vals, q):
    s = sorted(vals)
    k = (len(s) - 1) * q
    lo, hi = int(k), min(int(k) + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (k - lo)


def timed(fn):
    t = time.perf_counter()
    r = fn()
    return (time.perf_counter() - t) * 1000, r


def main(label):
    c = httpx.Client(base_url=BASE, timeout=120)
    r = c.post("/api/login", json={"username": "demo", "password": "demo"})
    c.headers["Authorization"] = "Bearer " + r.json()["token"]
    total_before = c.get("/api/tickets?size=1").json()["total"]
    mid_page = max(1, total_before // 20 // 2)

    def create():
        return c.post("/api/tickets", json={"title": "bench", "body": "bench", "category_id": 1})

    def status_prepared():
        tid = create().json()["id"]
        return lambda: c.patch(f"/api/tickets/{tid}/status", json={"status": "in_progress"})

    ops = {
        "login": (None, lambda: c.post("/api/login", json={"username": "demo", "password": "demo"})),
        "categories": (None, lambda: c.get("/api/categories")),
        "list_first_page": (None, lambda: c.get("/api/tickets?page=1&size=20")),
        "list_middle_page": (None, lambda: c.get(f"/api/tickets?page={mid_page}&size=20")),
        "list_filter_status": (None, lambda: c.get("/api/tickets?status=closed&page=1&size=20")),
        "ticket_card": (None, lambda: c.get("/api/tickets/100")),
        "create_ticket": (None, create),
        "add_comment": (None, lambda: c.post("/api/tickets/100/comments", json={"body": "bench"})),
        "change_status": (status_prepared, None),
        "summary": (None, lambda: c.get("/api/summary")),
    }
    rows = []
    for name, (prep, fn) in ops.items():
        times = []
        for i in range(WARMUP + REPEATS):
            if prep:
                call = prep()
                ms, resp = timed(call)
            else:
                ms, resp = timed(fn)
            if resp.status_code >= 400:
                raise SystemExit(f"{name}: HTTP {resp.status_code} {resp.text[:200]}")
            if i >= WARMUP:
                times.append(ms)
        rows.append({"operation": name, "n": len(times), "p50": round(statistics.median(times), 1),
                     "p95": round(pct(times, 0.95), 1), "max": round(max(times), 1)})
        print(rows[-1])
    total_after = c.get("/api/tickets?size=1").json()["total"]
    print(f"tickets before={total_before} after={total_after} added={total_after - total_before}")
    Path("results").mkdir(exist_ok=True)
    with open(f"results/{label}.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=rows[0].keys())
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    main(sys.argv[1])
