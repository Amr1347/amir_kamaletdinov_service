"""Таблица 5 отчёта: python -m scripts.compare  (нужны results/small.csv и results/work.csv)"""
import csv

def load(name):
    with open(f"results/{name}.csv", encoding="utf-8") as f:
        return {r["operation"]: r for r in csv.DictReader(f)}

small, work = load("small"), load("work")
out = ["| Операция | p50 малое | p95 малое | p50 рабочее | p95 рабочее | Рост p50 |", "|---|---|---|---|---|---|"]
for op, s in small.items():
    w = work[op]
    growth = float(w["p50"]) / float(s["p50"]) if float(s["p50"]) else float("nan")
    out.append(f"| {op} | {s['p50']} | {s['p95']} | {w['p50']} | {w['p95']} | x{growth:.1f} |")
print("\n".join(out))
open("results/table5.md", "w", encoding="utf-8").write("\n".join(out))
