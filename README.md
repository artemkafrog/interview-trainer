# Interview Trainer

Catalog of IT interview questions and tasks with an AI intake pipeline.
Backend: FastAPI + PostgreSQL + Celery. Frontend: static files in
`app/static` (no build step), served by FastAPI.

## Local start (Docker)

```bash
cp .env.example .env              # then set OPENROUTER_API_KEY (see "Language model API")
docker compose up -d --build --wait  # migrations run automatically
```

In a second terminal, once the `api` container is healthy:

```bash
docker compose exec api python -m scripts.seed          # 5 positions + demo admin
# or create your own admin instead of the demo one:
docker compose exec api python -m scripts.create_admin you@mail.com 'pass12345'
```

- App + UI: http://localhost:8000 (demo admin: `admin@example.com` /
  `admin-demo-12345`, development only)
- API docs: http://localhost:8000/docs
- Health: http://localhost:8000/health (checks DB and Redis)

Migrations are committed in `alembic/versions/`. After changing
`app/db/models.py`:

```bash
docker compose exec api alembic revision --autogenerate -m "describe change"
docker compose exec api alembic upgrade head
```

Always read the generated file: new NOT NULL columns need a backfill.

## Language model API

Set `LLM_PROVIDER=openrouter` in `.env` and add a local
`OPENROUTER_API_KEY`. Create the key in [OpenRouter](https://openrouter.ai/settings/keys).
Both defaults were checked with an image and a structured `save_tasks` call.

| Setting | Free model |
| --- | --- |
| `LLM_MODEL` | `nvidia/nemotron-3.5-super-vl:free` |
| `LLM_FALLBACK_MODEL` | `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free` |

The worker tries the fallback on a timeout, unavailable model, HTTP 429 or
server error, or unusable tool output. OpenRouter quotas still apply to the
key. HTTP 401 and 403 are reported directly. An empty `LLM_FALLBACK_MODEL`
disables fallback. For direct Anthropic access, set `LLM_PROVIDER=anthropic`
and `ANTHROPIC_API_KEY`, then remove `LLM_MODEL` or set it to an Anthropic ID.

After changing `.env`, recreate the services to reload their environment.

```bash
docker compose up -d --build --force-recreate --wait api worker
docker compose ps
docker compose exec -T api python -m scripts.seed
```

Sign in at http://localhost:8000 as the development admin, open **Data Analyst**,
and upload `tests/fixtures/sql-window-functions.png`. Wait for **Готово** and
open the generated card. If the upload fails, inspect the worker log.

```bash
docker compose logs worker --tail=60
```

To start with empty volumes, use a disposable Compose project. Stop any stack
using port 8000 first.

```bash
docker compose -p interview-free-model-test down -v
docker compose -p interview-free-model-test up -d --build --wait
docker compose -p interview-free-model-test exec -T api python -m scripts.seed
docker compose -p interview-free-model-test logs worker --tail=60
```

The expected tasks for each test input are in
`tests/fixtures/expected.json`. Local extraction checks:

```bash
python -m pytest -q tests/test_extraction.py
```

Run the live checks with an OpenRouter key. They test each model directly
with the PNG and PDF scan and also check the primary model with the SQL quiz
and a text fixture.

```bash
RUN_OPENROUTER_SMOKE=1 python -m pytest -q tests/test_llm_client.py -k live
```

## Tests and linting (without Docker)

```bash
pip install -e ".[dev]"
export SECRET_KEY=any-long-random-string
ruff check .
pytest -q                          # SQLite, no services needed
TEST_DATABASE_URL=postgresql+psycopg://app:app@localhost:5432/app pytest -q
```

Live end-to-end check against a running stack:

```bash
E2E_BASE_URL=http://localhost:8000 E2E_ADMIN_EMAIL=admin@example.com \
E2E_ADMIN_PASSWORD=admin-demo-12345 pytest tests/test_e2e_smoke.py -q
```

## Production (single VPS)

```bash
# .env: real secrets and DOMAIN=your.domain (DNS A-record -> server IP)
docker compose --profile prod -f docker-compose.yml up -d --build
docker compose -f docker-compose.yml exec api python -m scripts.seed --no-admin
docker compose -f docker-compose.yml exec api \
    python -m scripts.create_admin you@mail.com 'strong-password'
```

Caddy obtains HTTPS certificates automatically. Backups and recovery:
see `docs/RUNBOOK.md`.

## Docs

- `docs/API.md` - endpoint reference
- `docs/RUNBOOK.md` - operations: restart, logs, backups, key rotation
- `docs/TASKS.md` - who owns which file
