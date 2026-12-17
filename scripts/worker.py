"""Фоновый обработчик очереди: python -m scripts.worker"""
import json

import pika

from app.config import QUEUE_NAME, RABBIT_URL
from app.notify import deliver


def on_message(ch, method, properties, body):
    event = json.loads(body)
    deliver(event["ticket_id"])  # повтор события запись не дублирует (UNIQUE ticket_id, kind)
    ch.basic_ack(delivery_tag=method.delivery_tag)
    print("обработано:", event, flush=True)


def main():
    params = pika.URLParameters(RABBIT_URL)
    conn = pika.BlockingConnection(params)
    ch = conn.channel()
    ch.queue_declare(queue=QUEUE_NAME, durable=True)
    ch.basic_qos(prefetch_count=10)
    ch.basic_consume(queue=QUEUE_NAME, on_message_callback=on_message)
    print("обработчик запущен, очередь:", QUEUE_NAME, flush=True)
    ch.start_consuming()


if __name__ == "__main__":
    main()
