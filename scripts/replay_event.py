"""Повторно отправить событие по заявке: python -m scripts.replay_event ID"""
import sys
import time

import psycopg

from app.config import DATABASE_URL, DB_SCHEMA
from app.notify import publish

tid = int(sys.argv[1])
publish(tid)
print("событие отправлено, заявка", tid)
time.sleep(2)
with psycopg.connect(DATABASE_URL, options=f"-c search_path={DB_SCHEMA}") as conn:
    n = conn.execute("SELECT COUNT(*) FROM notifications WHERE ticket_id=%s", (tid,)).fetchone()[0]
print("уведомлений по заявке", tid, ":", n)
