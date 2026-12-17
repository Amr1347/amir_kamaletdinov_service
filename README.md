# Сервис учёта заявок в службу поддержки

Принимает заявки от пользователей, ведёт их по статусам (новая, в работе, закрыта) и считает срок реакции по категориям. Учебный сервис курсовой работы по дисциплине «Оптимизация клиент-серверных приложений», вариант 2, префикс `amir_kamaletdinov`.

## Требования
- Python 3.12
- PostgreSQL 16 (в Docker)
- Docker Desktop (WSL2)

## Установка и запуск (PowerShell)
```
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
docker compose up -d
python -m scripts.init_db
python -m scripts.seed small
uvicorn app.main:app --port 8080
```
Рабочее наполнение: `python -m scripts.seed work` (пересоздаёт данные; `python -m scripts.init_db` перед этим не обязателен).

## Переменные окружения
| Переменная | Назначение | Пример |
|---|---|---|
| DATABASE_URL | подключение к БД | postgresql://app:changeme@localhost:5433/amir_kamaletdinov |
| DB_SCHEMA | схема БД | amir_kamaletdinov |
| APP_PORT | порт сервиса | 8080 |

## Проверка работоспособности
Интерфейс: http://localhost:8080, учётная запись `demo` / `demo` (сотрудник).
Тесты (нужна БД с малым наполнением): `python -m pytest -q`

## Программный интерфейс
| Метод и путь | Параметры | Ответ | Ошибки |
|---|---|---|---|
| POST /api/login | username, password | {token, username, is_staff} + cookie | 401 |
| GET /api/categories | - | список категорий | 401 |
| GET /api/tickets | page, size, status, category_id | {items, total, page, size} | 401, 422 |
| GET /api/tickets/{id} | - | заявка, комментарии, reaction_minutes, norm_violated | 401, 404 |
| POST /api/tickets | title, body, category_id | 201 и созданная заявка | 401, 404, 422 |
| POST /api/tickets/{id}/comments | body | 201 и комментарий (ответ сотрудника фиксирует first_response_at) | 401, 404, 422 |
| PATCH /api/tickets/{id}/status | status | обновлённая заявка | 401, 404, 422 |
| GET /api/summary | - | открытые по категориям, доля нарушений норматива | 401 |
