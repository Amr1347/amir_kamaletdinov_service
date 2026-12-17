"""Измерение времени на стороне сервера: полное время, время в БД, число запросов."""
import time
from contextvars import ContextVar
from contextlib import contextmanager

import psycopg
from psycopg.rows import dict_row

from app.config import DATABASE_URL, DB_SCHEMA

STATS: ContextVar[dict | None] = ContextVar("stats", default=None)


class TimedConnection(psycopg.Connection):
    def execute(self, *args, **kwargs):
        st = STATS.get()
        t = time.perf_counter()
        try:
            return super().execute(*args, **kwargs)
        finally:
            if st is not None:
                st["db"] += (time.perf_counter() - t) * 1000
                st["q"] += 1


@contextmanager
def timed_get_conn():
    st = STATS.get()
    t = time.perf_counter()
    conn = TimedConnection.connect(DATABASE_URL, row_factory=dict_row, options=f"-c search_path={DB_SCHEMA}")
    if st is not None:
        st["db"] += (time.perf_counter() - t) * 1000
    try:
        yield conn
        t = time.perf_counter()
        conn.commit()
        if st is not None:
            st["db"] += (time.perf_counter() - t) * 1000
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


class TimingMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        stats = {"db": 0.0, "q": 0}
        STATS.set(stats)
        t0 = time.perf_counter()

        async def send2(msg):
            if msg["type"] == "http.response.start":
                total = (time.perf_counter() - t0) * 1000
                msg["headers"] = list(msg.get("headers", [])) + [
                    (b"x-server-ms", f"{total:.2f}".encode()),
                    (b"x-db-ms", f"{stats['db']:.2f}".encode()),
                    (b"x-queries", str(stats["q"]).encode()),
                ]
            await send(msg)

        await self.app(scope, receive, send2)
