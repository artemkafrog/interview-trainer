"""FastAPI application entry point."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Response, status
from fastapi.staticfiles import StaticFiles

from app.api.routes import admin, auth, positions, submissions, tasks
from app.core.config import get_settings
from app.core.health import check_health
from app.core.logging import RequestContextMiddleware, configure_logging
from app.services.storage import Storage

configure_logging(get_settings().log_level, get_settings().log_json)
logger = logging.getLogger(__name__)
STATIC_DIR = Path(__file__).parent / "static"


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Make sure the storage bucket exists on startup."""
    try:
        Storage().ensure_bucket()
    except Exception:
        logger.exception("Could not verify the storage bucket")
    yield


app = FastAPI(title="Interview Trainer", version="0.1.0", lifespan=lifespan)
app.add_middleware(RequestContextMiddleware)

for module in (auth, positions, submissions, tasks, admin):
    app.include_router(module.router)


@app.get("/health", tags=["system"])
def health(response: Response) -> dict[str, object]:
    """Report API health; 503 if the database or Redis is unreachable."""
    healthy, checks = check_health()
    if not healthy:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return {"status": "ok" if healthy else "degraded", "checks": checks}


# Must be mounted last so that API routes take priority.
app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")
