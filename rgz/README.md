# РГЗ, вариант 24 — Управление отпусками

Учебное REST API для процесса согласования заявлений на отпуск.

## Стек

- Python 3.12, FastAPI, Pydantic 2
- SQLAlchemy 2.x, PostgreSQL 16
- Docker, Docker Compose
- pytest, Ruff, GitHub Actions

## Роли

- `employee` — сотрудник: создаёт, повторно подаёт и отменяет заявление.
- `manager` — руководитель: начинает рассмотрение, согласовывает, возвращает на доработку или отклоняет.
- `hr` — кадровая служба: проверяет остаток дней отпуска.
- `accounting` — бухгалтерия: проверяет расчёт отпускных.
- `system` — системные действия, в том числе закрытие по сроку.

Аутентификация намеренно не реализуется: роль и имя передаются заголовками `X-Role` и `X-Actor`, как требует методичка.

## Запуск через Docker Compose

1. Скопируйте `.env.example` в `.env` и задайте собственный `POSTGRES_PASSWORD`.
2. Запустите:

```bash
docker compose up --build -d
```

3. Проверьте состояние:

```bash
docker compose ps
curl http://localhost:8000/health
```

Ожидаемый ответ: `{"status":"ok","db":"ok"}`.

Остановка:

```bash
docker compose down
```

Для полного удаления данных локальной БД:

```bash
docker compose down -v
```

## Пример работы API

Создать заявление:

```bash
curl -X POST http://localhost:8000/api/v1/vacation-requests \
  -H "Content-Type: application/json" \
  -H "X-Role: employee" -H "X-Actor: Anna Ivanova" \
  -d '{"employee_name":"Анна Иванова","employee_number":"EMP-024","department":"Отдел продаж","position":"Менеджер","vacation_type":"annual","start_date":"2027-07-01","end_date":"2027-07-10","days_count":10,"remaining_days":28,"substitute_employee":"Пётр Сидоров","average_daily_earnings":"2500.00"}'
```

Скопируйте `id` из ответа. Далее используйте его вместо `<ID>`:

```bash
# Руководитель начинает рассмотрение
curl -X POST http://localhost:8000/api/v1/vacation-requests/<ID>/actions/start_review \
  -H "Content-Type: application/json" -H "X-Role: manager" -H "X-Actor: Petr Petrov" -d '{"comment":"Принято к рассмотрению"}'

# Руководитель согласовывает и запускает параллельные проверки
curl -X POST http://localhost:8000/api/v1/vacation-requests/<ID>/actions/approve_by_manager \
  -H "Content-Type: application/json" -H "X-Role: manager" -H "X-Actor: Petr Petrov" -d '{}'

# Кадровая служба проверяет остаток дней
curl -X POST http://localhost:8000/api/v1/vacation-requests/<ID>/actions/hr_check \
  -H "Content-Type: application/json" -H "X-Role: hr" -H "X-Actor: Olga Smirnova" -d '{"approved":true,"comment":"Остатка дней достаточно"}'

# Бухгалтерия проверяет отпускные; после обеих успешных проверок статус станет approved
curl -X POST http://localhost:8000/api/v1/vacation-requests/<ID>/actions/accounting_check \
  -H "Content-Type: application/json" -H "X-Role: accounting" -H "X-Actor: Irina Kuznetsova" -d '{"approved":true,"comment":"Расчёт проверен"}'
```

Дополнительно доступны:

- `GET /api/v1/vacation-requests/{id}` — карточка заявления;
- `GET /api/v1/vacation-requests` — список с фильтрами, `limit` и `offset`;
- `GET /api/v1/vacation-requests/{id}/actions` — действия для роли из `X-Role`;
- `GET /api/v1/vacation-requests/{id}/history` — история действий.

Swagger UI: `http://localhost:8000/docs`.

## Локальные тесты

При наличии установленного Python и зависимостей:

```bash
python -m pip install -r requirements.txt
DATABASE_URL=sqlite+pysqlite:///:memory: python -m pytest -q
ruff check app scripts tests
```

В GitHub Actions тесты выполняются с PostgreSQL 16 service container. Перед pytest запускается `python -m scripts.create_schema`.

## Структура

```text
app/                       FastAPI, модели, состояния и бизнес-логика
scripts/create_schema.py   Создание схемы PostgreSQL
tests/                     Автоматические тесты
docs/                      BPMN, UML, таблица переходов, CI-замеры
Dockerfile                  Многоэтапная сборка
compose.yaml                db, migrate, app
.github/workflows/          CI/CD pipeline
report/                     Отчёт РГЗ
```

## Важные ограничения учебной модели

- Реальная аутентификация и интеграции с кадровыми/зарплатными системами не реализуются.
- Системное действие `expire` вызывается явно с ролью `system`; планировщик и фактическая проверка времени не нужны по методичке.
- Сумма отпускных в учебной модели рассчитывается упрощённо: средний дневной заработок умножается на количество дней отпуска.
- Для публикации репозитория, добавления collaborator, секрета и защиты `main` выполните шаги из `docs/github_setup.md`.
