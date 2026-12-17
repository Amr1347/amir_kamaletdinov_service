"""Планы запросов сводки: python -m scripts.explain_summary"""
from datetime import datetime

import psycopg

from app.config import DATABASE_URL, DB_SCHEMA
from app.summary import SQL_ONE, SQL_PER_CATEGORY

with psycopg.connect(DATABASE_URL, options=f"-c search_path={DB_SCHEMA}") as conn:
    print("=== Исходный запрос (категория 1) ===")
    for (line,) in conn.execute("EXPLAIN (ANALYZE, BUFFERS) " + SQL_PER_CATEGORY, (1,)):
        print(line)
    print()
    print("=== Один запрос после изменения ===")
    for (line,) in conn.execute("EXPLAIN (ANALYZE, BUFFERS) " + SQL_ONE, (datetime.now(),)):
        print(line)
