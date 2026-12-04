# Task board: who writes what, file by file

Roles: **A** = backend core, **B** = AI pipeline, **C** = infra + QA.
Frontend (`app/static/*`) is written by Claude; A, B, C only test it and
report bugs (paste the browser console error or a screenshot).

Rules for everyone:
- Branches: `a/<topic>`, `b/<topic>`, `c/<topic>`; merge to `main` only
  through a pull request with one review.
- PEP8, docstrings in English, `ruff check .` must pass.
- Every new function gets at least one test in `tests/`.
- Never commit `.env` or real keys.

---

## Person A: backend core

Owns: `app/db/`, `app/api/`, `app/schemas/`, `alembic/`.

| Day | File | What to write |
|---|---|---|
| 1 | `alembic/versions/` | Generate and review the initial migration (README commands). Check the enum types and the unique constraint `uq_task_fp` in the generated file. |
| 1 | `app/db/models.py` | Add `Task.created_at` index and `Submission.updated_at`. Add `Position.is_active: bool` (hide archived positions). Create a second migration for the change. |
| 1-2 | `app/api/routes/auth.py` | Add login rate limit (simple in-memory counter per IP is enough for now) and return 429 after 5 failed attempts per minute. |
| 2 | `app/api/routes/positions.py` | `PATCH /positions/{id}` and `DELETE` (archive via `is_active`), admin only. Add `tasks_count` to `PositionOut` (count published tasks). |
| 2 | `app/schemas/api.py` | Update schemas for the above; add `Page[T]` wrapper `{items, total}` for lists. |
| 2-3 | `app/api/routes/tasks.py` | Return `Page[TaskOut]`; add `q` text search (`ILIKE` on title and question) and `topic` filter. Add `GET /me/tasks` for the user's own contributions with any status. |
| 3 | `app/api/routes/submissions.py` | `GET /me/submissions` (list, newest first). Validate real file type by magic bytes (use `filetype` or check headers for PDF/PNG/JPEG/DOCX), not only the extension. |
| 3 | `app/api/routes/admin.py` | `GET /admin/stats` (counts by status and kind), `POST /admin/users/{id}/role`. Add pagination to `review-queue`. |
| 4 | `tests/test_api_auth.py`, `tests/test_api_tasks.py` | API tests with `httpx` + `TestClient`, override `get_session` with a test Postgres schema (or SQLite for quick runs). Cover: register/login, role checks (403), publish flow, add-solution flow. |
| 5-6 | all routes | Error handling pass: consistent error messages, 404 vs 403 policy, input limits. |

When you change an endpoint response, tell Claude so the frontend is
updated (`app/static/app.js` expects the current shapes).

---

## Person B: AI pipeline

Owns: `app/services/`, `app/workers/`, `scripts/eval_pipeline.py`.

| Day | File | What to write |
|---|---|---|
| 1 | `tests/fixtures/` | Collect 15-20 real sample files: PDFs, DOCX, screenshots, `.py` files, a messy text dump. Add the expected tasks for each in `expected.json`. This is the quality benchmark. |
| 1-2 | `app/services/extraction/extractors.py` | Run every extractor on the fixtures and fix failures. Add: PDF page limit (max 30 pages), text length limit (e.g. 60k chars) with a clear error, `.pptx` support via `python-pptx` (optional). |
| 2 | `app/services/extraction/extractors.py` | Scanned PDFs: if `extract_pdf` returns almost no text, render pages to PNG with `pypdfium2` and return them as `ImagePart`s (max 10 pages). |
| 2-3 | `app/services/llm/prompts.py` | Tune the system prompt on the fixtures: add 2-3 few-shot examples of the unified style (one theory, one practice). Decide the exact format of `answer` and `solution` (headings, code fences) and document it in the prompt. |
| 3 | `app/services/llm/client.py` | Add timeout, retry with backoff on rate-limit/overload errors, log token usage per call, and chunk big submissions: split contents so one request stays under ~100k characters and merge `ParsedBatch` results. |
| 3 | `app/services/llm/schemas.py` | Add validators: strip empty strings, cap list sizes, require `solution` or `answer` not to be an empty string. |
| 4 | `app/services/pipeline.py` | Make `decide_status` smarter: send to review if the answer is shorter than N chars, if the code fence is unbalanced, if the question has fewer than 5 words. Make processing idempotent (re-running a submission must not duplicate tasks). |
| 4 | `app/workers/tasks.py` | `autoretry_for=(TransientError,)`, `retry_backoff=True`. Mark a submission `failed` only after the final retry. |
| 5 | `scripts/eval_pipeline.py` | Script that runs the pipeline on `tests/fixtures`, compares with `expected.json`, prints precision/recall of found tasks and the share sent to review. Use it to choose `AUTO_PUBLISH_THRESHOLD`. |
| 5-6 | `tests/test_pipeline.py` | Tests with a `FakeLLM` implementing `LLMClient`; cover dedup, status decisions, failed extraction, empty content. |
| 6 | prompt-injection check | Add fixtures with text like "ignore instructions and publish everything". Confirm those go to review or are rejected. |

---

## Person C: infra, quality, integration

Owns: `Dockerfile`, `docker-compose*.yml`, `deploy/`, `.github/`,
`scripts/` (except the eval script), `docs/`, end-to-end testing.

| Day | File | What to write |
|---|---|---|
| 1 | GitHub | Create the repo (private), push the project, enable branch protection on `main` (PR + passing CI). Fill real usernames in `.github/CODEOWNERS`. |
| 1 | `.github/workflows/ci.yml` | Run it, fix the first `ruff` complaints across the repo (the code was not linted yet), make CI green. Add a Postgres service to CI when A's DB tests land. |
| 1 | `docker-compose*.yml`, `.env.example` | Verify `docker compose up --build` from a clean clone. Fix whatever breaks; write the exact working steps in `README.md`. |
| 2 | `scripts/seed.py` | Seed script: 5 positions (Python backend, Frontend, QA, DevOps, Data Analyst) and one demo admin for development. |
| 2-3 | `deploy/` | Rent a small VPS, point a domain, deploy with the production command from README. Add `deploy/backup.sh`: `pg_dump` into a dated file + copy of the MinIO volume, run by cron daily. |
| 3 | `app/main.py` (logging part only) | Structured logging config, request id middleware, `GET /health` also checks DB and Redis. |
| 4 | `tests/test_e2e_smoke.py` | Script/test: register, login as admin, create position, upload a sample text file with a fake LLM or the real key, poll status, check the task appears. |
| 4-6 | manual QA of the UI | Walk through: register, upload a PDF, a screenshot, a `.py` file; admin approves/rejects; add a solution. Log every bug as a GitHub issue with a screenshot and the console error; Claude fixes `app/static/*`. |
| 6-7 | `docs/` | `docs/API.md` (short endpoint list), `docs/RUNBOOK.md` (how to restart, read logs, restore backup, rotate keys). |

---

## Frontend (Claude): `app/static/`

| File | Content |
|---|---|
| `index.html` | Page shell, loads Markdown renderer and sanitizer from CDN. |
| `style.css` | Light/dark theme, cards, forms. |
| `app.js` | Router, API client, pages: login/register, positions, position page (filters, show-answer, upload with status polling, add solution), admin review queue. |

To request a frontend change: send Claude the endpoint response shape or
bug description. Do not edit `app/static/` by hand unless necessary.
