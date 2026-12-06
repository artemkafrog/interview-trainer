# Interview Trainer

[![CI](https://github.com/artemkafrog/interview-trainer/actions/workflows/ci.yml/badge.svg)](https://github.com/artemkafrog/interview-trainer/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.12-blue)
![FastAPI](https://img.shields.io/badge/FastAPI-009688)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-336791)

English | [Русский](README.ru.md)

A catalog and trainer of interview questions and tasks for IT positions.
Users upload anything they have (PDF, DOCX, screenshots, code files, text
dumps); a language model reads the content, filters out the noise and
rewrites it into a unified format: **theory questions with answers** and
**practice tasks with solutions**. Confident results are published
automatically, doubtful ones go to an admin moderation queue.

<p>
  <img src="docs/img/home-light.png" width="49%" alt="Positions, light theme">
  <img src="docs/img/home-dark.png" width="49%" alt="Positions, dark theme">
</p>

## Demo

See how Interview Trainer turns an uploaded SQL question into a practice card.

https://github.com/user-attachments/assets/a202e97f-87b7-4aab-abca-ff2d11fb8546

## Features

**For users**
- Browse positions (Python Backend, Frontend, QA, DevOps, Data Analyst, ...)
  and their tasks; filter by type and level in the UI.
- Contribute: upload files to a position and watch the processing status.
- Add a missing solution to a practice task (it goes back to moderation).
- Minimal responsive UI with a light and a dark theme (the choice is saved).
- The API additionally supports topic filters, text search and personal
  lists of own uploads and contributions (`/me/submissions`, `/me/tasks`).

**For admins**
- Create positions in the UI; edit, archive and restore them through the API.
- Moderation queue sorted by model confidence, with a **side-by-side
  Markdown editor and live preview** for the question, answer and solution.
- Approve, reject (with a note) or edit before publishing.
- API endpoints for dashboard counters (`/admin/stats`) and role management.

**AI pipeline**
- Text extraction from PDF, DOCX, plain text and source code; images and
  scanned PDF pages go straight to a vision model (no separate OCR).
- Structured output through forced tool calling validated by a Pydantic
  schema; one retry on invalid output; fallback model; JSON-in-text
  recovery for free models that skip the tool call.
- Each item gets a `confidence` and a list of `issues`; items above the
  threshold are published, the rest wait for review.
- Duplicate protection (hash of the normalized question).
- The model never invents solutions: a practice task without a solution in
  the source stays without one until a user adds it.

<p>
  <img src="docs/img/moderation-light.png" width="49%" alt="Moderation with Markdown preview, light">
  <img src="docs/img/moderation-dark.png" width="49%" alt="Moderation with Markdown preview, dark">
</p>

## How it works

```mermaid
flowchart LR
    U[User] -->|upload files| API[FastAPI]
    API -->|save| FS[(Storage)]
    API -->|202 + submission id| U
    API -->|enqueue| R[(Redis)]
    R --> W[Celery worker]
    W -->|extract text / images| X[Extractors]
    X --> L[LLM via OpenRouter / Anthropic]
    L -->|ParsedBatch| W
    W -->|confident| P[(PostgreSQL: published)]
    W -->|doubtful| M[(PostgreSQL: needs_review)]
    A[Admin] -->|review queue| M
    A -->|approve / edit| P
```

1. `POST /positions/{id}/submissions` validates files **by content (magic
   bytes)**, stores them and answers `202`; the UI polls the status.
2. A Celery task extracts text and images, calls the model and validates
   the structured answer.
3. `decide_status` publishes items with confidence at or above
   `AUTO_PUBLISH_THRESHOLD` (default 0.85) and no issues; everything else
   becomes `needs_review`.
4. Admins moderate the queue; published tasks appear in the catalog.

## Tech stack

| Area | Technology |
|---|---|
| API | Python 3.12, FastAPI, Pydantic v2 (sync endpoints) |
| Database | PostgreSQL 16, SQLAlchemy 2.0, Alembic migrations |
| Background jobs | Celery + Redis |
| File storage | Local volume (default) or any S3-compatible store |
| AI | Anthropic SDK against OpenRouter (free models) or Anthropic; tool calling |
| Extraction | pypdf, pypdfium2 (scanned pages), python-docx, Pillow |
| Auth | JWT (PyJWT), bcrypt, roles `user` / `admin` |
| Frontend | Vanilla JS, no build step; marked + DOMPurify for safe Markdown |
| Quality | ruff (PEP 8, docstrings), pytest, GitHub Actions on PostgreSQL |
| Ops | Docker Compose, Caddy (HTTPS), JSON logs, request ids, health checks |

## Quick start (Docker)

```bash
git clone https://github.com/artemkafrog/interview-trainer.git
cd interview-trainer
cp .env.example .env
```

Edit `.env`: set `SECRET_KEY` and `OPENROUTER_API_KEY` (a free key from
<https://openrouter.ai/settings/keys> is enough, see
[Language model](#language-model)). Then:

```bash
docker compose up --build
```

In a second terminal, once `api` is healthy (`docker compose ps`):

```bash
docker compose exec api python -m scripts.seed                  # 5 positions + demo admin
docker compose exec api python -m scripts.seed_demo_tasks       # optional demo content
```

- App and UI: <http://localhost:8000> (demo admin `admin@example.com` /
  `admin-demo-12345`, **development only**)
- API docs (Swagger): <http://localhost:8000/docs>
- Health: <http://localhost:8000/health> (checks PostgreSQL and Redis)

Your own admin instead of the demo one:

```bash
docker compose exec api python -m scripts.create_admin you@mail.com 'strong-password'
```

After changing `.env` recreate the containers (a plain restart does not
re-read it): `docker compose up -d --force-recreate api worker`.

## Language model

The default setup uses free OpenRouter models: `nvidia/nemotron-3.5-super-vl:free`
as the primary and `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free` as
the fallback; both accept images and tool calls. To use Anthropic directly
set `LLM_PROVIDER=anthropic` and `ANTHROPIC_API_KEY`.

Free models are *reasoning* models: they think before answering and need a
large token budget and a generous timeout, otherwise they never reach the
tool call. The defaults in `.env.example` are `LLM_MAX_TOKENS=32000` and
`LLM_TIMEOUT=300`; a request takes about 1-5 minutes. To tune this for other
models run the probe (spends a few requests of the free quota):

```bash
python -m scripts.probe_llm --variants baseline,tokens16k,tokens32k --file path/to/file.pdf
```

Live checks of the OpenRouter integration:
`RUN_OPENROUTER_SMOKE=1 python -m pytest -q tests/test_llm_client.py -k live`.

> OpenRouter and Anthropic may block some regions. If the worker logs
> `403 Forbidden`, run the stack from a machine or server where the API is
> reachable, or route the worker through a proxy.

## Configuration

All settings come from environment variables (see `.env.example`):

| Variable | Default | Purpose |
|---|---|---|
| `SECRET_KEY` | - | JWT signing key (use a long random string) |
| `DATABASE_URL`, `REDIS_URL` | compose hosts | PostgreSQL and Redis connections |
| `STORAGE_BACKEND` | `local` | `local` (shared volume) or `s3` |
| `LOCAL_STORAGE_DIR` | `/data/uploads` | Where uploads are stored |
| `LLM_PROVIDER` | `openrouter` | `openrouter` or `anthropic` |
| `OPENROUTER_API_KEY` / `ANTHROPIC_API_KEY` | - | Provider key |
| `LLM_MODEL`, `LLM_FALLBACK_MODEL` | see above | Primary and fallback models |
| `LLM_MAX_TOKENS`, `LLM_TIMEOUT` | 8000 / 60 (32000 / 300 in the example) | Budget and timeout per request |
| `LLM_REASONING` | empty | `off`, `low`, `medium`, `high` (model dependent) |
| `AUTO_PUBLISH_THRESHOLD` | `0.85` | Minimum confidence for auto-publish |
| `MAX_UPLOAD_MB`, `MAX_FILES_PER_SUBMISSION` | 20 / 10 | Upload limits |
| `MAX_ACTIVE_SUBMISSIONS_PER_USER` | 5 | Flood protection |
| `LOG_LEVEL`, `LOG_JSON` | `INFO`, `true` | Logging |
| `DOMAIN` | `localhost` | Domain for Caddy in production |

## Project layout

```
app/
  api/            routes (auth, positions, tasks, submissions, admin), deps, pagination
  core/           settings, security, rate limiter, file-type validation, logging, health
  db/             SQLAlchemy models and session
  schemas/        Pydantic request/response models
  services/       extraction/, llm/ (client, prompts, schemas), pipeline, storage
  workers/        Celery app and tasks
  static/         frontend (index.html, style.css, app.js)
alembic/          migrations
scripts/          seed, seed_demo_tasks, create_admin, probe_llm
tests/            API, pipeline, extraction, LLM client, e2e smoke (+ fixtures)
deploy/           Caddyfile, backup.sh
docs/             API.md, RUNBOOK.md, DEPLOY_FREE.md, TASKS.md
```

## Development

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
export SECRET_KEY=any-long-random-string-at-least-32-chars
ruff check .
pytest -q                                   # SQLite, no services required
TEST_DATABASE_URL=postgresql+psycopg://app:app@localhost:5432/app pytest -q
```

CI (GitHub Actions) runs ruff, applies the Alembic migrations, checks that
models and migrations are in sync (`alembic check`) and runs the whole suite
on PostgreSQL. A live end-to-end check against a running stack:

```bash
E2E_BASE_URL=http://localhost:8000 E2E_ADMIN_EMAIL=admin@example.com \
E2E_ADMIN_PASSWORD=admin-demo-12345 pytest tests/test_e2e_smoke.py -q
```

Migrations: after changing `app/db/models.py` run
`docker compose exec api alembic revision --autogenerate -m "describe change"`
and read the generated file (new NOT NULL columns need a backfill).

## Deployment

- Single VPS with HTTPS: set `DOMAIN` and real secrets in `.env`, then
  `docker compose --profile prod -f docker-compose.yml up -d --build`
  (Caddy obtains certificates automatically). Use `scripts.seed --no-admin`
  and create your own admin.
- Backups, restore, log reading and key rotation: [docs/RUNBOOK.md](docs/RUNBOOK.md).
- Free options for demos (a tunnel to a laptop, Oracle Always Free VM) and
  what does not fit: [docs/DEPLOY_FREE.md](docs/DEPLOY_FREE.md).
- Endpoint reference: [docs/API.md](docs/API.md).

## Security notes

Uploads are validated by content, not only by extension; the login endpoint
is rate limited (5 failures per minute per IP); each user may have a limited
number of unfinished submissions; file contents are treated as untrusted
(possible prompt injection), so doubtful results go to moderation and the
model has no tools other than `save_tasks`; Markdown is sanitized with
DOMPurify before rendering.

## Roadmap

- Sandbox for running practice solutions (isolated container, no network,
  CPU/memory limits) with an interpreter in the UI.
- Splitting large uploads into chunks and merging results.
- Semantic duplicate detection with embeddings (pgvector).
- Distributed rate limits in Redis; e-mail verification.

## Team

Built by a team of three in one week: backend core and infrastructure,
AI pipeline and quality evaluation, QA and integration. See
[docs/TASKS.md](docs/TASKS.md) for the split of responsibilities.
