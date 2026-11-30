# Interview Trainer

Catalog of IT interview questions and tasks with an AI intake pipeline.
Backend: FastAPI + PostgreSQL + Celery. Frontend: static files in
`app/static` (no build step), served by FastAPI.

## Local start

```bash
cp .env.example .env            # fill ANTHROPIC_API_KEY and secrets
docker compose up --build       # dev: auto-reload, ports 8000 and 9001
# first time only: create the initial migration
docker compose exec api alembic revision --autogenerate -m "init"
docker compose exec api alembic upgrade head
docker compose exec api python -m scripts.create_admin you@mail.com 'pass12345'
```

- App + UI: http://localhost:8000
- API docs: http://localhost:8000/docs

## Production (single VPS)

```bash
# .env: real secrets and DOMAIN=your.domain (DNS A-record -> server IP)
docker compose --profile prod -f docker-compose.yml up -d --build
```

Caddy obtains HTTPS certificates automatically.

## Team workflow

See `docs/TASKS.md` for who owns which file and what to write.
