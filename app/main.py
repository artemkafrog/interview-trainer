"""FastAPI application entry point."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.api.routes import admin, auth, positions, submissions, tasks
from app.services.storage import Storage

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

for module in (auth, positions, submissions, tasks, admin):
    app.include_router(module.router)


@app.get("/health", tags=["system"])
def health() -> dict[str, str]:
    """Return a liveness status."""
    return {"status": "ok"}


# Must be mounted last so that API routes take priority.
app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")
