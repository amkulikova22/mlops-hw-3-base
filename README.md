# NimbusDesk — AI Support Agent

Учебный проект: эксплуатация LLM-агента поддержки с RAG, долговременной памятью, вызовом инструментов и потоковыми ответами.

## 1. Архитектура

- **FastAPI** — HTTP API агента.
- **OpenRouter / DeepSeek** — генерация ответов и выбор инструментов.
- **PostgreSQL** — пользователи, диалоги, сообщения, запросы и память.
- **Qdrant** — векторный поиск по документации и пользовательской памяти.
- **SQLAlchemy + Alembic** — работа с БД и миграции.
- **Domain API** — отдельный HTTP-сервис с состоянием организаций и обращений.
- **SSE** — потоковая передача ответов.

## 2. Требования

- Python 3.11 или новее.
- Docker Desktop и Docker Compose.
- API-ключ OpenRouter.
- macOS, Linux или Windows с подходящей настройкой Docker.

## 3. Установка

Клонировать репозиторий и перейти в его папку.

Создать виртуальное окружение:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

Установить зависимости:

```bash
python -m pip install -r requirements.txt
```

Создать конфигурацию:

```bash
cp .env.example .env
```

Заполнить `.env` собственными значениями:

- PostgreSQL credentials.
- OpenRouter API key.
- OpenRouter model.
- Четыре токена тестовых пользователей.

Файл `.env` не публикуется в Git.

## 4. Запуск инфраструктуры

Проверить исходные данные:

```bash
python tools/validate_data.py
```

Запустить PostgreSQL и Qdrant:

```bash
docker compose up -d postgres qdrant
```

Применить миграции:

```bash
alembic upgrade head
```

Индексировать документацию:

```bash
python -m app.knowledge.indexer
```

## 5. Запуск сервисов

Запустить Domain API в отдельном терминале:

```bash
python -m uvicorn domain_api.main:app --host 127.0.0.1 --port 8001
```

Запустить приложение в другом терминале:

```bash
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Документация API:

- Agent API: http://127.0.0.1:8000/docs
- Domain API: http://127.0.0.1:8001/docs

Проверки:

- http://127.0.0.1:8000/health
- http://127.0.0.1:8000/health/db
- http://127.0.0.1:8001/health

## 6. Примеры запуска

Проверка RAG:

```bash
python -m scripts.check_rag
```

Проверка AI-агента:

```bash
python -m scripts.check_agent
```

Проверка памяти:

```bash
python -m scripts.check_memory
```

Проверка подтверждения обращения:

```bash
python -m scripts.check_ticket_confirmation
```

Получить список обращений текущего пользователя через Domain API:

```bash
ALICE_TOKEN=$(grep '^DOMAIN_TOKEN_ALICE=' .env | cut -d= -f2-)

curl -fsS \
  -H "Authorization: Bearer ${ALICE_TOKEN}" \
  http://127.0.0.1:8001/v1/tickets

Потоковый запрос:

```bash
ALICE_TOKEN=$(grep '^DOMAIN_TOKEN_ALICE=' .env | cut -d= -f2-)

curl -N -X POST http://127.0.0.1:8000/chat/stream \
  -H "Authorization: Bearer ${ALICE_TOKEN}" \
  -H "Content-Type: application/json" \
  -d '{"message":"Проверь тариф организации и лимит загрузки файлов."}'
```

## 7. Make-команды

- `make up` — запустить PostgreSQL и Qdrant
- `make health` — проверить инфраструктуру и HTTP-сервисы
- `make seed` — проверить данные и переиндексировать документы
- `make test` — проверка исходных данных, компиляции Python-модулей и запуск автоматических pytest-тестов
- `make eval CONFIG=baseline` — выполнить один демонстрационный прогон модели
- `make load CONFIG=baseline CONCURRENCY=4` — нагрузочный тест пока не реализован
- `make down` — остановить Docker-сервисы с сохранением данных
- `make clean` — удалить Docker volumes и runtime-состояние проекта после подтверждения

FastAPI и Domain API запускаются отдельно в терминалах

## 8. Результаты проверок

Результаты локальных проверок сохраняются в `reports/results/`.

| Файл | Содержание |
|---|---|
| `rag.txt` | Проверка поиска по базе знаний |
| `agent.txt` | Проверка AI-агента и вызова инструментов |
| `agent_smoke_baseline.txt` | Демонстрационный прогон baseline |
| `memory.txt` | Проверка сохранения, поиска, обновления и удаления памяти |
| `ticket_confirmation.txt` | Проверка подтверждения обращения и идемпотентности |
| `sse_demo.txt` | Демонстрация потоковых ответов |
| `test_suite.txt` | Результат автоматических pytest-тестов |

Последний запуск автоматического тестирования:
`5 passed`.

Дополнительные проверки:

- PostgreSQL — подключение успешно.
- Qdrant — health check успешно.
- FastAPI и Domain API — HTTP 200.
- Индексация базы знаний — 27 документов.

## 9. Известные ограничения

Проект реализует основные сценарии RAG, вызова инструментов, пользовательской памяти, изоляции доступа, идемпотентности и SSE

Полная оценка `cases_eval.jsonl`, сравнение baseline/candidate с повторными прогонами, полный нагрузочный тест, распределённая трассировка OpenTelemetry, а также полноценные механизмы отмены и восстановления незавершённых запросов требуют дальнейшей реализации.
## 10. Безопасность

- Секреты хранятся в `.env`
- `.env` исключён из Git

