# Interview Trainer

Catalog of IT interview questions and tasks with an AI intake pipeline.
Backend: FastAPI + PostgreSQL + Celery. Frontend: static files in
`app/static` (no build step), served by FastAPI.

## Local start (Docker)

```bash
cp .env.example .env              # then set OPENROUTER_API_KEY (see "Language model API")
docker compose up --build         # migrations run automatically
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

The example `.env` uses the OpenRouter free model
`nvidia/nemotron-3.5-super-vl:free`. Create a key in
[OpenRouter](https://openrouter.ai/settings/keys) and set
`OPENROUTER_API_KEY` in `.env`. For direct Anthropic access, set
`LLM_PROVIDER=anthropic` and `ANTHROPIC_API_KEY`, then remove `LLM_MODEL`
to use the Anthropic default or set it to an Anthropic model ID.

The expected tasks for each test input are in
`tests/fixtures/expected.json`. Local extraction checks:

```bash
python -m pytest -q tests/test_extraction.py
```

Live check of the OpenRouter integration (needs a key, does not need
PostgreSQL or Redis); it sends four fixtures to the free model, including
the SQL quiz and an image-only PDF:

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
