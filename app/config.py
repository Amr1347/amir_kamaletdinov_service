import os
from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://app:changeme@localhost:5433/amir_kamaletdinov")
DB_SCHEMA = os.getenv("DB_SCHEMA", "amir_kamaletdinov")
APP_PORT = int(os.getenv("APP_PORT", "8080"))

# ДЗ-3: способ расчёта сводки: sql (один запрос) или loop (исходная версия, запрос на категорию)
SUMMARY_MODE = os.getenv("SUMMARY_MODE", "sql")
# ДЗ-3: уведомление о новой заявке: none | sync (в самом запросе) | queue (через RabbitMQ)
NOTIFY_MODE = os.getenv("NOTIFY_MODE", "queue")
# имитация времени отправки уведомления внешним шлюзом, мс
NOTIFY_DELAY_MS = int(os.getenv("NOTIFY_DELAY_MS", "300"))
RABBIT_URL = os.getenv("RABBIT_URL", "amqp://guest:guest@localhost:5672/%2F")
QUEUE_NAME = os.getenv("QUEUE_NAME", "ticket_events")
