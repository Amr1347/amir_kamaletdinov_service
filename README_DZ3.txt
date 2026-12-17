ДЗ-3, вариант 2. Что делать с этим архивом

1) НОВАЯ ПАПКА
   Скопируйте папку проекта ДЗ-2 целиком в новую (например ...\Курсач\дз3\amir_kamaletdinov_service),
   БЕЗ папок .venv, .git, __pycache__. Папку results ОСТАВЬТЕ: в ней замеры "до".
   Затем распакуйте этот архив в корень новой папки с заменой файлов.

   ЗАМЕНИТЬ (есть в проекте):
     app/config.py
     app/main.py            (если ваш main.py отличался от версии в GitHub, не заменяйте, а примените main.py.patch вручную)
     app/schema.sql
     docker-compose.yml
   ДОБАВИТЬ (новые):
     app/summary.py
     app/notify.py
     scripts/worker.py
     scripts/replay_event.py
     scripts/measure_summary.py
     scripts/explain_summary.py
     scripts/measure_queue.py
     tests/test_dz3.py
   ДОПИСАТЬ в requirements.txt строку: pika   (содержимое requirements_add.txt)

2) ОКРУЖЕНИЕ (в новой папке, PowerShell)
     python -m venv .venv
     .venv\Scripts\Activate.ps1
     pip install -r requirements.txt
     pip install pika
     docker compose up -d
     python -m scripts.init_db
     python -m scripts.seed small
     python -m pytest -q          (ожидается 16 passed: 14 прежних + 2 новых)

   Интерфейс RabbitMQ: http://localhost:15672 (логин guest, пароль guest).

3) РАЗДЕЛ 2 (запросы к базе). Окно 1 - сервис, окно 2 - команды.
   Исходная версия сводки:
     окно 1:  $env:SUMMARY_MODE="loop"; uvicorn app.main:app --port 8080
     окно 2:  python -m scripts.seed work
              python -m scripts.measure_summary loop
              python -m scripts.explain_summary
   Итоговая версия: остановите сервис (Ctrl+C) и
     окно 1:  $env:SUMMARY_MODE="sql"; uvicorn app.main:app --port 8080
     окно 2:  python -m scripts.measure_summary sql
   Журнал SQL для скриншота (по желанию):
     docker exec amir_kamaletdinov_db psql -U app -d amir_kamaletdinov -c "ALTER SYSTEM SET log_statement='all'"
     docker exec amir_kamaletdinov_db psql -U app -d amir_kamaletdinov -c "SELECT pg_reload_conf()"
     docker logs --since 1m amir_kamaletdinov_db
     (после: ALTER SYSTEM RESET log_statement; SELECT pg_reload_conf())

4) РАЗДЕЛ 3.2 (очередь)
   Синхронно (до):
     окно 1:  $env:NOTIFY_MODE="sync"; uvicorn app.main:app --port 8080
     окно 2:  python -m scripts.measure_queue sync 10
   Через очередь (после):
     окно 1:  $env:NOTIFY_MODE="queue"; uvicorn app.main:app --port 8080
     окно 3:  python -m scripts.worker
     окно 2:  python -m scripts.measure_queue queue 10
   Проверка очереди: остановите обработчик (Ctrl+C в окне 3), создайте заявку:
     $r = Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8080/api/login -ContentType 'application/json' -Body '{"username":"demo","password":"demo"}'
     Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8080/api/tickets -Headers @{Authorization="Bearer $($r.token)"} -ContentType 'application/json' -Body '{"title":"t","body":"b","category_id":1}'
   В интерфейсе RabbitMQ (Queues -> ticket_events) виден 1 ожидающий (Ready) - скриншот.
   Запустите обработчик, затем повторите событие и проверьте, что уведомление одно:
     python -m scripts.replay_event ID_ЗАЯВКИ
   Очистить очередь перед нагрузкой:
     docker exec amir_kamaletdinov_mq rabbitmqctl purge_queue ticket_events

5) РАЗДЕЛ 4 (итоговые серии k6)
   Окно 1: сервис БЕЗ --workers, режимы по умолчанию (SUMMARY_MODE=sql, NOTIFY_MODE=queue):
     Remove-Item Env:SUMMARY_MODE,Env:NOTIFY_MODE -ErrorAction SilentlyContinue
     uvicorn app.main:app --port 8080
   Окно 3: python -m scripts.worker  (работает всё время)
   Окно 2:
     python -m scripts.load_steps mixed --label mixed_after
     python -m scripts.load_steps heavy --op summary --label heavy_after
   Профиль и ресурсы - теми же командами, что в ДЗ-2.

Примечание: NOTIFY_DELAY_MS (по умолчанию 300) имитирует время отправки уведомления внешним шлюзом;
укажите это значение и то, что задержка смоделирована, в отчёте.
