# Interview Trainer

[![CI](https://github.com/artemkafrog/interview-trainer/actions/workflows/ci.yml/badge.svg)](https://github.com/artemkafrog/interview-trainer/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.12-blue)
![FastAPI](https://img.shields.io/badge/FastAPI-009688)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-336791)

[English](README.md) | Русский

Каталог и тренажёр вопросов и заданий для подготовки к IT-собеседованиям.
Пользователь загружает любые материалы (PDF, DOCX, скриншоты, файлы с кодом,
текстовые заметки), языковая модель читает содержимое, отбрасывает лишнее и
переписывает его в едином формате: **теоретические вопросы с ответами** и
**практические задания с решениями**. Уверенные результаты публикуются сами,
сомнительные попадают в очередь модерации администраторов.

<p>
  <img src="docs/img/home-light.png" width="49%" alt="Позиции, светлая тема">
  <img src="docs/img/home-dark.png" width="49%" alt="Позиции, тёмная тема">
</p>

## Демо

Посмотрите, как Interview Trainer превращает загруженный SQL-вопрос в карточку задания.

https://github.com/user-attachments/assets/a202e97f-87b7-4aab-abca-ff2d11fb8546

## Возможности

**Пользователям**
- Позиции (Python Backend, Frontend, QA, DevOps, Data Analyst и другие) и их
  задания; в интерфейсе фильтры по типу и уровню.
- Добавление материалов: загрузка файлов в позицию и отслеживание статуса.
- Добавление недостающего решения к практическому заданию (оно уходит на
  модерацию).
- Минималистичный адаптивный интерфейс со светлой и тёмной темами (выбор
  запоминается).
- Через API доступны также фильтр по теме, текстовый поиск и личные списки
  загрузок и заданий (`/me/submissions`, `/me/tasks`).

**Администраторам**
- Создание позиций в интерфейсе; редактирование, архивация и восстановление
  через API.
- Очередь модерации, отсортированная по уверенности модели, с **редактором
  Markdown и живым превью** для условия, ответа и решения.
- Публикация, отклонение (с комментарием) или правка перед публикацией.
- API для статистики (`/admin/stats`) и управления ролями.

**AI-конвейер**
- Извлечение текста из PDF, DOCX, текстовых файлов и исходного кода;
  изображения и страницы сканов отправляются сразу в vision-модель (без
  отдельного OCR).
- Структурированный вывод через принудительный вызов инструмента с
  валидацией схемой Pydantic; один повтор при неверном формате; запасная
  модель; разбор JSON из текста для бесплатных моделей, которые не вызывают
  инструмент.
- Каждый пункт получает `confidence` и список `issues`; выше порога
  публикуется, остальное ждёт проверки.
- Защита от дублей (хэш нормализованного вопроса).
- Модель не выдумывает решения: если в источнике решения нет, оно
  остаётся пустым, пока его не добавит пользователь.

<p>
  <img src="docs/img/moderation-light.png" width="49%" alt="Модерация с превью Markdown, светлая тема">
  <img src="docs/img/moderation-dark.png" width="49%" alt="Модерация с превью Markdown, тёмная тема">
</p>

## Как это работает

1. `POST /positions/{id}/submissions` проверяет файлы **по содержимому**
   (магические байты), сохраняет их и отвечает `202`; интерфейс опрашивает
   статус.
2. Задача Celery извлекает текст и изображения, обращается к модели и
   проверяет структурированный ответ.
3. `decide_status` публикует пункты с уверенностью не ниже
   `AUTO_PUBLISH_THRESHOLD` (по умолчанию 0,85) и без замечаний, остальное
   получает статус `needs_review`.
4. Администраторы разбирают очередь, опубликованное появляется в каталоге.

Схема потока данных есть в [английской версии](README.md#how-it-works).

## Стек

| Область | Технологии |
|---|---|
| API | Python 3.12, FastAPI, Pydantic v2 |
| База данных | PostgreSQL 16, SQLAlchemy 2.0, миграции Alembic |
| Фоновые задачи | Celery + Redis |
| Файлы | Локальный том (по умолчанию) или S3-совместимое хранилище |
| AI | Anthropic SDK поверх OpenRouter (бесплатные модели) или Anthropic; tool calling |
| Извлечение | pypdf, pypdfium2 (сканы), python-docx, Pillow |
| Авторизация | JWT (PyJWT), bcrypt, роли `user` / `admin` |
| Фронтенд | Vanilla JS без сборки; marked + DOMPurify для безопасного Markdown |
| Качество | ruff (PEP 8, докстринги), pytest, GitHub Actions на PostgreSQL |
| Эксплуатация | Docker Compose, Caddy (HTTPS), JSON-логи, request id, health-check |

## Быстрый старт (Docker)

```bash
git clone https://github.com/artemkafrog/interview-trainer.git
cd interview-trainer
cp .env.example .env
```

Отредактируйте `.env`: задайте `SECRET_KEY` и `OPENROUTER_API_KEY` (достаточно
бесплатного ключа с <https://openrouter.ai/settings/keys>). Затем:

```bash
docker compose up --build
```

Во втором терминале, когда `api` станет `healthy` (`docker compose ps`):

```bash
docker compose exec api python -m scripts.seed                # 5 позиций + демо-админ
docker compose exec api python -m scripts.seed_demo_tasks     # демо-задания (по желанию)
```

- Приложение: <http://localhost:8000> (демо-админ `admin@example.com` /
  `admin-demo-12345`, **только для разработки**)
- Swagger: <http://localhost:8000/docs>
- Проверка здоровья: <http://localhost:8000/health>

Свой администратор вместо демо:

```bash
docker compose exec api python -m scripts.create_admin you@mail.com 'надёжный-пароль'
```

После правки `.env` пересоздайте контейнеры (обычный `restart` его не
перечитывает): `docker compose up -d --force-recreate api worker`.

## Языковая модель

По умолчанию используются бесплатные модели OpenRouter:
`nvidia/nemotron-3.5-super-vl:free` (основная) и
`nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free` (запасная), обе умеют
принимать изображения и вызывать инструменты. Для прямого доступа к
Anthropic задайте `LLM_PROVIDER=anthropic` и `ANTHROPIC_API_KEY`.

Бесплатные модели «рассуждающие»: им нужен большой запас токенов и
щедрый таймаут, иначе они не доходят до вызова инструмента. В
`.env.example` стоят `LLM_MAX_TOKENS=32000` и `LLM_TIMEOUT=300`; обработка
файла занимает 1–5 минут. Подобрать значения для другой модели поможет
скрипт (тратит несколько запросов из бесплатной квоты):

```bash
python -m scripts.probe_llm --variants baseline,tokens16k,tokens32k --file путь/к/файлу.pdf
```

> OpenRouter и Anthropic могут блокировать часть регионов. Если воркер пишет
> `403 Forbidden`, запустите стек на машине или сервере, откуда API доступен,
> либо направьте воркер через прокси.

## Настройка

Все параметры задаются переменными окружения (см. `.env.example`). Основные:
`SECRET_KEY`, `LLM_PROVIDER`, `OPENROUTER_API_KEY`, `LLM_MODEL`,
`LLM_FALLBACK_MODEL`, `LLM_MAX_TOKENS`, `LLM_TIMEOUT`, `AUTO_PUBLISH_THRESHOLD`,
`MAX_UPLOAD_MB`, `MAX_FILES_PER_SUBMISSION`, `MAX_ACTIVE_SUBMISSIONS_PER_USER`,
`STORAGE_BACKEND` (`local` или `s3`), `DOMAIN`. Полная таблица с
описаниями есть в [английском README](README.md#configuration).

## Разработка

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
export SECRET_KEY=любая-длинная-строка-не-короче-32-символов
ruff check .
pytest -q                                  # SQLite, сервисы не нужны
TEST_DATABASE_URL=postgresql+psycopg://app:app@localhost:5432/app pytest -q
```

CI (GitHub Actions) запускает ruff, применяет миграции Alembic, проверяет
совпадение моделей и миграций (`alembic check`) и гоняет весь набор тестов на
PostgreSQL. Сквозная проверка на запущенном стеке:

```bash
E2E_BASE_URL=http://localhost:8000 E2E_ADMIN_EMAIL=admin@example.com \
E2E_ADMIN_PASSWORD=admin-demo-12345 pytest tests/test_e2e_smoke.py -q
```

## Развёртывание

- VPS с HTTPS: задайте `DOMAIN` и настоящие секреты в `.env`, затем
  `docker compose --profile prod -f docker-compose.yml up -d --build`
  (Caddy выпускает сертификаты сам). Используйте `scripts.seed --no-admin` и
  создайте своего администратора.
- Резервные копии, восстановление, логи, смена ключей:
  [docs/RUNBOOK.md](docs/RUNBOOK.md).
- Бесплатные варианты для демонстрации и то, что не подходит:
  [docs/DEPLOY_FREE.md](docs/DEPLOY_FREE.md).
- Справочник по эндпоинтам: [docs/API.md](docs/API.md).

## Безопасность

Загрузки проверяются по содержимому, а не только по расширению; вход ограничен
по частоте (5 неудачных попыток в минуту с одного IP); число необработанных
загрузок на пользователя ограничено; содержимое файлов считается
недоверенным (возможна prompt injection), поэтому сомнительное идёт на
модерацию, а у модели нет инструментов кроме `save_tasks`; Markdown
очищается DOMPurify перед отображением.

## Планы развития

- Песочница для запуска решений практических заданий (изолированный
  контейнер без сети, лимиты CPU и памяти) и интерпретатор в интерфейсе.
- Разбиение больших загрузок на части с объединением результатов.
- Поиск смысловых дублей на эмбеддингах (pgvector).
- Распределённые лимиты в Redis, подтверждение e-mail.

## Команда

Проект сделан командой из трёх человек за неделю: backend-ядро и
инфраструктура, AI-конвейер и оценка качества, QA и интеграция.
Распределение ответственности: [docs/TASKS.md](docs/TASKS.md).
