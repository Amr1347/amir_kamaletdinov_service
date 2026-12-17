"""Уведомление о новой заявке: синхронно в запросе или через очередь RabbitMQ."""
import json
import threading
import time

from app.config import NOTIFY_DELAY_MS, NOTIFY_MODE, QUEUE_NAME, RABBIT_URL
from app.db import get_conn


def deliver(ticket_id: int, delay_ms: int | None = None):
    """Имитация отправки уведомления шлюзом и запись о ней. Повторный вызов запись не дублирует."""
    time.sleep((NOTIFY_DELAY_MS if delay_ms is None else delay_ms) / 1000)
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO notifications (ticket_id, kind) VALUES (%s, 'created') ON CONFLICT DO NOTHING",
            (ticket_id,))


_lock = threading.Lock()
_conn = None
_chan = None


def _connect():
    global _conn, _chan
    import pika
    params = pika.URLParameters(RABBIT_URL)
    params.heartbeat = 0
    _conn = pika.BlockingConnection(params)
    _chan = _conn.channel()
    _chan.queue_declare(queue=QUEUE_NAME, durable=True)


def publish(ticket_id: int):
    import pika
    body = json.dumps({"event": "ticket_created", "ticket_id": ticket_id})
    props = pika.BasicProperties(delivery_mode=2, content_type="application/json")
    with _lock:
        for attempt in (1, 2):
            try:
                if _chan is None or _chan.is_closed:
                    _connect()
                _chan.basic_publish(exchange="", routing_key=QUEUE_NAME, body=body, properties=props)
                return
            except Exception:
                globals()["_chan"] = None
                if attempt == 2:
                    raise


def on_ticket_created(ticket_id: int):
    if NOTIFY_MODE == "sync":
        deliver(ticket_id)
    elif NOTIFY_MODE == "queue":
        try:
            publish(ticket_id)
        except Exception:
            deliver(ticket_id)  # брокер недоступен: не теряем уведомление
