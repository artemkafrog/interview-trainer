import json
import logging

from sqlalchemy import create_engine

from app.core import health
from app.core.logging import (
    JsonFormatter,
    RequestIdFilter,
    configure_logging,
    new_request_id,
    request_id_ctx,
)


class FakeRedis:
    """Stand-in for ``redis.Redis``."""

    def __init__(self, fail: bool = False) -> None:
        self.fail = fail

    def ping(self) -> bool:
        if self.fail:
            raise ConnectionError("down")
        return True

    def close(self) -> None:
        """Nothing to close."""


def patch_redis(monkeypatch, fail: bool = False) -> None:
    monkeypatch.setattr(
        health.redis.Redis,
        "from_url",
        lambda *args, **kwargs: FakeRedis(fail),
    )


def test_new_request_id_accepts_valid_and_replaces_garbage():
    assert new_request_id("abc-12345678") == "abc-12345678"
    assert new_request_id("bad id with spaces") != "bad id with spaces"
    assert len(new_request_id(None)) == 32
    assert new_request_id("x" * 200) != "x" * 200


def test_json_formatter_includes_request_id_and_extras():
    token = request_id_ctx.set("req-12345678")
    try:
        record = logging.LogRecord(
            "app.test", logging.INFO, __file__, 1, "hello %s", ("w",), None
        )
        record.user_id = 7
        RequestIdFilter().filter(record)
        data = json.loads(JsonFormatter().format(record))
    finally:
        request_id_ctx.reset(token)

    assert data["msg"] == "hello w"
    assert data["level"] == "INFO"
    assert data["request_id"] == "req-12345678"
    assert data["user_id"] == 7


def test_json_formatter_serializes_exceptions():
    try:
        raise ValueError("boom")
    except ValueError:
        import sys

        record = logging.LogRecord(
            "x", logging.ERROR, __file__, 1, "failed", (), sys.exc_info()
        )
    assert "ValueError: boom" in json.loads(JsonFormatter().format(record))[
        "exc"
    ]


def test_configure_logging_is_idempotent():
    configure_logging("DEBUG", json_logs=False)
    configure_logging("INFO", json_logs=True)
    root = logging.getLogger()
    assert len(root.handlers) == 1
    assert isinstance(root.handlers[0].formatter, JsonFormatter)


def test_response_carries_request_id(client):
    generated = client.get("/positions")
    echoed = client.get(
        "/positions", headers={"X-Request-ID": "trace-12345678"}
    )

    assert len(generated.headers["X-Request-ID"]) == 32
    assert echoed.headers["X-Request-ID"] == "trace-12345678"


def test_access_log_line_is_written(client, caplog):
    with caplog.at_level(logging.INFO, logger="app.access"):
        client.get("/positions")

    record = next(r for r in caplog.records if r.name == "app.access")
    assert record.path == "/positions"
    assert record.status == 200
    assert record.duration_ms >= 0


def test_check_database_ok_and_failing(monkeypatch):
    monkeypatch.setattr(health, "engine", create_engine("sqlite://"))
    assert health.check_database() == "ok"

    monkeypatch.setattr(
        health, "engine", create_engine("sqlite:////nonexistent/dir/x.db")
    )
    assert health.check_database().startswith("error")


def test_check_redis_ok_and_failing(monkeypatch):
    patch_redis(monkeypatch)
    assert health.check_redis() == "ok"
    patch_redis(monkeypatch, fail=True)
    assert health.check_redis() == "error: ConnectionError"


def test_health_endpoint_ok(client, monkeypatch):
    monkeypatch.setattr(health, "engine", create_engine("sqlite://"))
    patch_redis(monkeypatch)

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "checks": {"database": "ok", "redis": "ok"},
    }


def test_health_endpoint_returns_503_when_redis_is_down(client, monkeypatch):
    monkeypatch.setattr(health, "engine", create_engine("sqlite://"))
    patch_redis(monkeypatch, fail=True)

    response = client.get("/health")

    assert response.status_code == 503
    assert response.json()["status"] == "degraded"
    assert response.json()["checks"]["database"] == "ok"
