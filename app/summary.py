"""Сводка по категориям в двух вариантах: исходном (запрос на категорию) и одним SQL-запросом."""
from datetime import datetime

from app import rules

SQL_ONE = """
SELECT c.id, c.name,
       COUNT(t.id) AS open,
       COUNT(t.id) FILTER (
           WHERE EXTRACT(EPOCH FROM (COALESCE(t.first_response_at, %s) - t.created_at)) / 60 > c.norm_minutes
       ) AS violated
FROM categories c
LEFT JOIN tickets t ON t.category_id = c.id AND t.status <> 'closed'
GROUP BY c.id, c.name
ORDER BY c.id
"""

SQL_PER_CATEGORY = "SELECT created_at, first_response_at FROM tickets WHERE category_id=%s AND status<>'closed'"


def _pack(result, total_open, total_violated):
    return {"by_category": result, "open_total": total_open, "violated_total": total_violated,
            "violated_share": round(total_violated / total_open, 3) if total_open else 0}


def summary_loop(conn, now: datetime):
    """Исходная версия из ДЗ-2: 1 запрос категорий + по запросу на каждую категорию, подсчёт в Python."""
    result, total_open, total_violated = [], 0, 0
    cats = conn.execute("SELECT * FROM categories ORDER BY id").fetchall()
    for cat in cats:
        tickets = conn.execute(SQL_PER_CATEGORY, (cat["id"],)).fetchall()
        violated = sum(1 for t in tickets
                       if rules.is_norm_violated(t["created_at"], t["first_response_at"], cat["norm_minutes"], now))
        result.append({"category": cat["name"], "open": len(tickets), "violated": violated,
                       "violated_share": round(violated / len(tickets), 3) if tickets else 0})
        total_open += len(tickets)
        total_violated += violated
    return _pack(result, total_open, total_violated)


def summary_sql(conn, now: datetime):
    """Итоговая версия: один запрос с группировкой, правило нормы то же, что в rules.is_norm_violated."""
    rows = conn.execute(SQL_ONE, (now,)).fetchall()
    result, total_open, total_violated = [], 0, 0
    for r in rows:
        result.append({"category": r["name"], "open": r["open"], "violated": r["violated"],
                       "violated_share": round(r["violated"] / r["open"], 3) if r["open"] else 0})
        total_open += r["open"]
        total_violated += r["violated"]
    return _pack(result, total_open, total_violated)
