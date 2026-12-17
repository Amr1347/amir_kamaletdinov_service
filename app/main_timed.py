"""Запуск с измерением: uvicorn app.main_timed:app --port 8080"""
import app.db as db
from app.timing import TimingMiddleware, timed_get_conn

db.get_conn = timed_get_conn  # до импорта app.main

from app.main import app as _app  # noqa: E402

app = TimingMiddleware(_app)
