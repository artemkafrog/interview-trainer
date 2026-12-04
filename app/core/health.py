"""Dependency checks behind the ``/health`` endpoint."""

import logging

import redis
from sqlalchemy import text

from app.core.config import get_settings
from app.db.session import engine

logger = logging.getLogger(__name__)

OK = "ok"


def check_database() -> str:
    """Run ``SELECT 1`` and return ``"ok"`` or an error label."""
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except Exception as exc:
        logger.exception("Database health check failed")
        return f"error: {type(exc).__name__}"
    return OK


def check_redis() -> str:
    """Ping Redis and return ``"ok"`` or an error label."""
    client = redis.Redis.from_url(
        get_settings().redis_url,
        socket_connect_timeout=2,
        socket_timeout=2,
    )
    try:
        client.ping()
    except Exception as exc:
        logger.exception("Redis health check failed")
        return f"error: {type(exc).__name__}"
    finally:
        client.close()
    return OK


def check_health() -> tuple[bool, dict[str, str]]:
    """Check all dependencies; return overall flag and per-check status."""
    checks = {"database": check_database(), "redis": check_redis()}
    return all(value == OK for value in checks.values()), checks
