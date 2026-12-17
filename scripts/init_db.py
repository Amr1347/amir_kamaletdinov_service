"""Создаёт схему и таблицы (пересоздаёт при повторном запуске)."""
from pathlib import Path

import psycopg

from app.config import DATABASE_URL, DB_SCHEMA

ddl = (Path(__file__).parent.parent / "app" / "schema.sql").read_text(encoding="utf-8")
with psycopg.connect(DATABASE_URL, autocommit=True) as conn:
    conn.execute(f"DROP SCHEMA IF EXISTS {DB_SCHEMA} CASCADE")
    conn.execute(f"CREATE SCHEMA {DB_SCHEMA}")
    conn.execute(f"SET search_path TO {DB_SCHEMA}")
    conn.execute(ddl)
print(f"schema {DB_SCHEMA} created")
