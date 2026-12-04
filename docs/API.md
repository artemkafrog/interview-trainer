# API reference

Interactive docs: `/docs`. Auth: `Authorization: Bearer <token>` from
`POST /auth/login`. Lists return `{"items": [...], "total": N}` and accept
`limit` (1-200, default 50) and `offset`.

Errors are `{"detail": "message"}`: 401 no/invalid token, 403 not an
admin, 404 missing **or hidden** object, 409 conflict, 413/415 bad
upload, 422 validation, 429 rate limited (see `Retry-After`).

## Auth
| Method | Path | Notes |
|---|---|---|
| POST | `/auth/register` | `{email, password>=8}`; email is lower-cased |
| POST | `/auth/login` | form fields `username`, `password`; 429 after 5 failures/min per IP |
| GET | `/auth/me` | current user |

## Positions
| Method | Path | Notes |
|---|---|---|
| GET | `/positions` | active only; includes `tasks_count` (published) |
| GET | `/positions/{id}` | 404 if archived |
| POST | `/positions` | admin; `{slug, title, description}` |
| PATCH | `/positions/{id}` | admin; `title`, `description`, `is_active` (restores) |
| DELETE | `/positions/{id}` | admin; archives (204) |

## Tasks
| Method | Path | Notes |
|---|---|---|
| GET | `/positions/{id}/tasks` | published; filters `kind`, `difficulty`, `topic`, `q` |
| GET | `/tasks/{id}` | published only |
| PUT | `/tasks/{id}/solution` | published practice task without solution; goes back to moderation |
| GET | `/me/tasks` | own tasks, any status; filter `status` |

## Submissions
| Method | Path | Notes |
|---|---|---|
| POST | `/positions/{id}/submissions` | multipart `files` (max 10 x 20 MB); type checked by content; 202; 429 if 5 are still processing |
| GET | `/submissions/{id}` | author or admin; poll `status`: uploaded, processing, done, failed |
| GET | `/me/submissions` | newest first |

## Admin
| Method | Path | Notes |
|---|---|---|
| GET | `/admin/review-queue` | least confident first, paginated |
| PATCH | `/admin/tasks/{id}` | edit title, question, answer, solution, difficulty |
| POST | `/admin/tasks/{id}/approve` / `reject` | `{note}` |
| GET | `/admin/stats` | counts by status/kind, users total |
| POST | `/admin/users/{id}/role` | `{role}`; cannot change own role |

## System
`GET /health` returns 200 `{"status":"ok","checks":{...}}` or 503 when the
database or Redis is down. Every response has an `X-Request-ID` header
(send your own to correlate logs).
