"""Воспроизводимое наполнение: python -m scripts.seed small|work"""
import random
import sys
from datetime import datetime, timedelta

import psycopg

from app.auth import hash_password
from app.config import DATABASE_URL, DB_SCHEMA

SIZES = {
    "small": dict(users=50, tickets=300, comments_per=3),
    "work": dict(users=3000, tickets=75000, comments_per=3),
}
CATEGORIES = [("Доступ и учётные записи", 60), ("Сеть", 120), ("Принтеры", 240), ("ПО", 180), ("Почта", 90),
              ("Оборудование", 480), ("VPN", 60), ("Бухгалтерия", 300), ("Телефония", 240), ("Прочее", 720)]
BASE = datetime(2026, 1, 1)


def main(mode):
    cfg = SIZES[mode]
    random.seed(42)
    ph = hash_password("demo")
    n_cat = 5 if mode == "small" else 10
    with psycopg.connect(DATABASE_URL, options=f"-c search_path={DB_SCHEMA}") as conn:
        cur = conn.cursor()
        cur.execute("TRUNCATE comments, tickets, categories, users RESTART IDENTITY CASCADE")
        n_users = cfg["users"]
        staff_n = max(5, n_users // 20)
        with cur.copy("COPY users (username, full_name, password_hash, is_staff) FROM STDIN") as cp:
            cp.write_row(("demo", "Demo Staff", ph, True))
            for i in range(2, n_users + 1):
                cp.write_row((f"user{i:05d}", f"Пользователь {i}", ph, i <= staff_n))
        with cur.copy("COPY categories (name, norm_minutes) FROM STDIN") as cp:
            for name, norm in CATEGORIES[:n_cat]:
                cp.write_row((name, norm))
        tickets, comments = [], []
        statuses = ["new", "in_progress", "closed"]
        weights = [0.15, 0.25, 0.6]
        cid = 0
        for tid in range(1, cfg["tickets"] + 1):
            created = BASE + timedelta(minutes=random.randint(0, 60 * 24 * 330))
            status = random.choices(statuses, weights)[0]
            user_id = random.randint(staff_n + 1, n_users)
            first = None
            if status != "new":
                first = created + timedelta(minutes=random.randint(5, 900))
            tickets.append((tid, f"Заявка {tid}", f"Описание проблемы {tid}", status,
                            random.randint(1, n_cat), user_id, created, first))
            n_c = random.randint(0, cfg["comments_per"] * 2)
            if status != "new" and n_c == 0:
                n_c = 1
            t = first or created
            for k in range(n_c):
                if k == 0 and first:
                    author, when = random.randint(1, staff_n), first
                else:
                    author = random.choice([user_id, random.randint(1, staff_n)])
                    when = t + timedelta(minutes=random.randint(1, 3000))
                comments.append((tid, author, f"Комментарий {k + 1} к заявке {tid}", when))
        with cur.copy("COPY tickets (id, title, body, status, category_id, user_id, created_at, first_response_at) FROM STDIN") as cp:
            for row in tickets:
                cp.write_row(row)
        with cur.copy("COPY comments (ticket_id, user_id, body, created_at) FROM STDIN") as cp:
            for row in comments:
                cp.write_row(row)
        cur.execute("SELECT setval('tickets_id_seq', (SELECT MAX(id) FROM tickets))")
        conn.commit()
        for tbl in ("users", "categories", "tickets", "comments"):
            cur.execute(f"SELECT COUNT(*) FROM {tbl}")
            print(tbl, cur.fetchone()[0])


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "small")
