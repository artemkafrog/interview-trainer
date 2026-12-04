# Interview Trainer

Catalog of IT interview questions and tasks with an AI intake pipeline.
Backend: FastAPI + PostgreSQL + Celery. Frontend: static files in
`app/static` (no build step), served by FastAPI.

## Local start

```bash
cp .env.example .env            # fill OPENROUTER_API_KEY and secrets
docker compose up -d --build    # applies the existing migrations on startup
```

Once the API is up, create the first administrator:

```bash
docker compose exec api python -m scripts.create_admin you@mail.com 'pass12345'
```

- App + UI: http://localhost:8000
- API docs: http://localhost:8000/docs

## Language model API

The example `.env` uses the OpenRouter free model
`nvidia/nemotron-3.5-super-vl:free`. Create a key in
[OpenRouter](https://openrouter.ai/settings/keys) and set `OPENROUTER_API_KEY`
in `.env`. For direct Anthropic access, set `LLM_PROVIDER=anthropic` and
`ANTHROPIC_API_KEY`, then remove `LLM_MODEL` to use the Anthropic default or
set it to an Anthropic model ID.

Install the development dependencies with `pip install -e '.[dev]'`.
The expected tasks for each input are in `tests/fixtures/expected.json`.
Run the local extraction checks with
`python -m pytest -q tests/test_extraction.py`.

To check the OpenRouter integration, run:

```bash
RUN_OPENROUTER_SMOKE=1 python -m pytest -q tests/test_llm_client.py -k live
```

This sends four fixtures to the free model and checks the parsed results,
including the SQL quiz options and an image-only PDF. It runs without
PostgreSQL or Redis.

## Production (single VPS)

```bash
# .env: real secrets and DOMAIN=your.domain (DNS A-record -> server IP)
docker compose --profile prod -f docker-compose.yml up -d --build
```

Caddy obtains HTTPS certificates automatically.

## Team workflow

See `docs/TASKS.md` for who owns which file and what to write.
