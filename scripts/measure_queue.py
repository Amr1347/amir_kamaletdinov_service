"""Время создания заявки и появления уведомления: python -m scripts.measure_queue sync|queue [N]
Режим должен совпадать с NOTIFY_MODE сервиса; для queue должен работать обработчик."""
import json
import statistics
import sys
import time
from pathlib import Path

import httpx
import psycopg

from app.config import DATABASE_URL, DB_SCHEMA

mode = sys.argv[1]
n = int(sys.argv[2]) if len(sys.argv) > 2 else 10
BASE = "http://127.0.0.1:8080"
t_resp, t_notif = [], []
with psycopg.connect(DATABASE_URL, autocommit=True, options=f"-c search_path={DB_SCHEMA}") as db:
    with httpx.Client(base_url=BASE, timeout=60) as c:
        r = c.post("/api/login", json={"username": "demo", "password": "demo"})
        r.raise_for_status()
        c.headers["Authorization"] = "Bearer " + r.json()["token"]
        for i in range(n):
            t0 = time.perf_counter()
            resp = c.post("/api/tickets", json={"title": f"measure {mode} {i}", "body": "x", "category_id": 1})
            t1 = time.perf_counter()
            resp.raise_for_status()
            tid = resp.json()["id"]
            while True:
                if db.execute("SELECT 1 FROM notifications WHERE ticket_id=%s", (tid,)).fetchone():
                    t2 = time.perf_counter()
                    break
                if time.perf_counter() - t0 > 30:
                    raise SystemExit(f"уведомление по заявке {tid} не появилось за 30 с (запущен ли обработчик?)")
                time.sleep(0.005)
            t_resp.append((t1 - t0) * 1000)
            t_notif.append((t2 - t0) * 1000)
            time.sleep(0.5)
print(f"режим {mode}, {n} действий")
print("до ответа пользователю, мс: p50=%.1f max=%.1f" % (statistics.median(t_resp), max(t_resp)))
print("до появления уведомления, мс: p50=%.1f max=%.1f" % (statistics.median(t_notif), max(t_notif)))
Path("results").mkdir(exist_ok=True)
Path(f"results/queue_{mode}.json").write_text(json.dumps(
    {"mode": mode, "n": n, "response_p50_ms": round(statistics.median(t_resp), 1),
     "notification_p50_ms": round(statistics.median(t_notif), 1)}, indent=2), encoding="utf-8")
