from datetime import datetime

import pytest

from app.db import get_conn
from app.notify import deliver
from app.summary import summary_loop, summary_sql


def test_summary_sql_equals_loop():
    now = datetime.now()
    with get_conn() as conn:
        if not conn.execute("SELECT 1 FROM tickets LIMIT 1").fetchone():
            pytest.skip("нет данных, выполните python -m scripts.seed small")
        assert summary_sql(conn, now) == summary_loop(conn, now)


def test_notification_written_once():
    with get_conn() as conn:
        row = conn.execute("SELECT id FROM tickets ORDER BY id LIMIT 1").fetchone()
        if not row:
            pytest.skip("нет данных")
        tid = row["id"]
        conn.execute("DELETE FROM notifications WHERE ticket_id=%s", (tid,))
    deliver(tid, delay_ms=0)
    deliver(tid, delay_ms=0)
    with get_conn() as conn:
        n = conn.execute("SELECT COUNT(*) AS c FROM notifications WHERE ticket_id=%s", (tid,)).fetchone()["c"]
        conn.execute("DELETE FROM notifications WHERE ticket_id=%s", (tid,))
    assert n == 1
