"""Ступенчатое испытание, ряд ресурсов, профиль.
  python -m scripts.load_steps mixed --label mixed
  python -m scripts.load_steps heavy --op summary --label heavy [--start 1]
  python -m scripts.load_steps profile --op summary --rate 8
Сервис должен быть запущен: uvicorn app.main:app --port 8080"""
import argparse
import csv
import json
import os
import re
import subprocess
import sys
import threading
import time
from collections import Counter
from pathlib import Path

import psutil
import psycopg

from app.config import DATABASE_URL, DB_SCHEMA

ROOT = Path(__file__).resolve().parent.parent
RES = ROOT / "results"
DB_CONTAINER = "amir_kamaletdinov_db"
PORT = 8080
P95_LIMIT, FAIL_LIMIT = 500.0, 0.01


def app_pids():
    for c in psutil.net_connections(kind="tcp"):
        if c.status == psutil.CONN_LISTEN and c.laddr.port == PORT and c.pid:
            return c.pid
    raise SystemExit(f"Сервис на порту {PORT} не найден: запустите uvicorn")


class Sampler(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True)
        self.stop_ev = threading.Event()
        self.rows = []
        self.step = ""
        self.db_cpu, self.db_mem = 0.0, 0.0
        self.procs = {}
        self.t0 = time.time()
        self.conn = psycopg.connect(DATABASE_URL, autocommit=True)
        threading.Thread(target=self._docker, daemon=True).start()

    def _docker(self):
        while not self.stop_ev.is_set():
            try:
                out = subprocess.run(["docker", "stats", DB_CONTAINER, "--no-stream", "--format", "{{.CPUPerc}};{{.MemUsage}}"],
                                     capture_output=True, text=True, timeout=15).stdout.strip()
                cpu, mem = out.split(";")
                self.db_cpu = float(cpu.strip("%"))
                num, unit = re.match(r"([\d.]+)(\w+)", mem.split("/")[0].strip()).groups()
                self.db_mem = float(num) * {"KiB": 1 / 1024, "MiB": 1, "GiB": 1024, "B": 1 / 1048576}.get(unit, 1)
            except Exception:
                pass

    def app_stats(self):
        root = psutil.Process(app_pids())
        cpu = rss = 0.0
        for p in [root] + root.children(recursive=True):
            if p.pid not in self.procs:
                self.procs[p.pid] = p
                p.cpu_percent(None)
            try:
                cpu += self.procs[p.pid].cpu_percent(None)
                rss += p.memory_info().rss / 1048576
            except psutil.Error:
                pass
        return cpu, rss

    def conns(self):
        r = self.conn.execute("select count(*), count(*) filter (where state='active') from pg_stat_activity "
                              "where datname=current_database() and pid<>pg_backend_pid()").fetchone()
        return r

    def run(self):
        while not self.stop_ev.is_set():
            try:
                cpu, rss = self.app_stats()
                tot, act = self.conns()
                self.rows.append({"t": round(time.time() - self.t0, 1), "step": self.step, "app_cpu": round(cpu, 1),
                                  "app_mem_mb": round(rss, 1), "db_cpu": self.db_cpu, "db_mem_mb": round(self.db_mem, 1),
                                  "conn_total": tot, "conn_active": act})
            except Exception as e:
                print("sampler:", e)
            self.stop_ev.wait(1.0)


def wait_idle(s, limit=90):
    ok = 0
    t = time.time()
    while time.time() - t < limit:
        time.sleep(1)
        if s.rows and s.rows[-1]["app_cpu"] < 5 and s.db_cpu < 5:
            ok += 1
            if ok >= 3:
                return True
        else:
            ok = 0
    return False


def k6_cmd(scenario, rate, duration, op, out):
    env = ["-e", f"SCENARIO={scenario}", "-e", f"RATE={rate}", "-e", f"DURATION={duration}s", "-e", f"OP={op}", "-e", f"SUMMARY_OUT={out}"]
    return ["k6", "run", "--quiet"] + env + ["load/test.js"]


def reseed():
    print("Наполнение базы заново (work)...")
    subprocess.run([sys.executable, "-m", "scripts.seed", "work"], cwd=ROOT, check=True)


def steps(args):
    RES.mkdir(exist_ok=True)
    if not args.no_reseed:
        reseed()
    s = Sampler()
    s.start()
    time.sleep(3)
    rows, errs = [], Counter()
    rate = args.start
    print(f"Ядер (логических): {os.cpu_count()}")
    while rate <= args.max_rate:
        s.step = str(rate)
        if not wait_idle(s):
            print("предупреждение: процессор не вернулся к простою за 90 с")
        out = f"results/k6_{args.label}_{rate}.json"
        print(f"--- ступень {rate} запросов/с, {args.duration} с")
        p = subprocess.run(k6_cmd(args.scenario, rate, args.duration, args.op, out), cwd=ROOT, capture_output=True, text=True)
        for m in re.finditer(r"ERR op=(\w+) status=(\d+)", p.stderr):
            errs[(rate, m.group(1), m.group(2))] += 1
        if not (ROOT / out).exists():
            print(p.stdout, p.stderr[-2000:])
            raise SystemExit("k6 не создал результат")
        d = json.loads((ROOT / out).read_text(encoding="utf-8"))
        row = {"rate": rate, "p50": round(d["p50"] or 0, 1), "p95": round(d["p95"] or 0, 1), "max": round(d["max"] or 0, 1),
               "failed_pct": round((d["failed_rate"] or 0) * 100, 2), "dropped": d["dropped"],
               "rate_actual": round(d["rate_actual"] or 0, 1), "errors": json.dumps(d["errors_by_status"])}
        row["pass"] = row["p95"] < P95_LIMIT and (d["failed_rate"] or 0) < FAIL_LIMIT
        rows.append(row)
        print(row)
        if not row["pass"]:
            break
        rate *= 2
    s.step = "idle"
    time.sleep(3)
    s.stop_ev.set()
    with open(RES / f"steps_{args.label}.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=rows[0].keys())
        w.writeheader()
        w.writerows(rows)
    with open(RES / f"resources_{args.label}.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=s.rows[0].keys())
        w.writeheader()
        w.writerows(s.rows)
    with open(RES / f"errors_{args.label}.txt", "w", encoding="utf-8") as f:
        for (r, op, st), n in sorted(errs.items()):
            f.write(f"rate={r} op={op} status={st} count={n}\n")
    plots(args.label, rows, s.rows)
    print(f"Готово: results/steps_{args.label}.csv, resources_{args.label}.csv, errors_{args.label}.txt, *.png")


def plots(label, rows, res):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return
    fig, ax = plt.subplots(figsize=(7, 4))
    ax.plot([r["rate"] for r in rows], [r["p95"] for r in rows], "o-", label="p95")
    ax.axhline(P95_LIMIT, color="r", ls="--", label="порог 500 мс")
    ax.set_xscale("log", base=2)
    ax.set_xlabel("Частота, запросов/с")
    ax.set_ylabel("p95, мс")
    ax.set_yscale("log")
    ax.set_title(f"Время ответа p95 по ступеням ({label})")
    ax.grid(True, alpha=.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(RES / f"p95_{label}.png", dpi=150)
    plt.close(fig)
    fig, axs = plt.subplots(3, 1, figsize=(9, 7), sharex=True)
    t = [r["t"] for r in res]
    axs[0].plot(t, [r["app_cpu"] for r in res], label="приложение, % ядра")
    axs[0].plot(t, [r["db_cpu"] for r in res], label="БД, % ядра")
    axs[0].legend()
    axs[1].plot(t, [r["app_mem_mb"] for r in res], label="приложение, МБ")
    axs[1].plot(t, [r["db_mem_mb"] for r in res], label="БД, МБ")
    axs[1].legend()
    axs[2].plot(t, [r["conn_total"] for r in res], label="соединений всего")
    axs[2].plot(t, [r["conn_active"] for r in res], label="выполняют запрос")
    axs[2].legend()
    axs[2].set_xlabel("Время, с")
    prev, start = None, None
    for r in res:
        if r["step"] != prev:
            if prev not in (None, "", "idle"):
                for a in axs:
                    a.axvline(start, color="gray", ls=":", lw=.8)
                axs[0].text(start, axs[0].get_ylim()[1] * .95, prev, fontsize=7)
            prev, start = r["step"], r["t"]
    fig.suptitle(f"Ресурсы во время ступеней ({label}); цифры — частота ступени")
    fig.tight_layout()
    fig.savefig(RES / f"resources_{label}.png", dpi=150)
    plt.close(fig)


def profile(args):
    RES.mkdir(exist_ok=True)
    if not args.no_reseed:
        reseed()
    pid = app_pids()
    print(f"PID приложения: {pid}")
    k = subprocess.Popen(k6_cmd("heavy", args.rate, 45, args.op, "results/k6_profile.json"), cwd=ROOT,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    time.sleep(12)
    raw = subprocess.Popen(["py-spy", "record", "-p", str(pid), "-d", "20", "-r", "100", "-f", "raw", "-o", str(RES / "profile_raw.txt")])
    svg = subprocess.Popen(["py-spy", "record", "-p", str(pid), "-d", "20", "-r", "100", "-f", "flamegraph", "-o", str(RES / "flamegraph.svg")])
    raw.wait()
    svg.wait()
    k.wait()
    print("Готово: results/profile_raw.txt, results/flamegraph.svg")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["mixed", "heavy", "profile"])
    ap.add_argument("--label")
    ap.add_argument("--op", default="summary")
    ap.add_argument("--start", type=int, default=1)
    ap.add_argument("--rate", type=int, default=4)
    ap.add_argument("--duration", type=int, default=30)
    ap.add_argument("--max-rate", type=int, default=1024)
    ap.add_argument("--no-reseed", action="store_true")
    a = ap.parse_args()
    if a.mode == "profile":
        profile(a)
    else:
        a.scenario = a.mode
        a.label = a.label or a.mode
        steps(a)
