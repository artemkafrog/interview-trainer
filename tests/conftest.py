"""Shared fixtures: in-memory (or PostgreSQL) DB, API client, fakes.

By default tests run on SQLite for speed. Set ``TEST_DATABASE_URL`` to a
PostgreSQL URL (CI does this) to run the same tests on the real engine.
"""

import os
from collections.abc import Callable, Iterator
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

os.environ.setdefault("SECRET_KEY", "test-secret-key-0123456789-0123456789")

from app.api.routes import submissions as submissions_routes  # noqa: E402
from app.core.ratelimit import login_limiter  # noqa: E402
from app.core.security import create_access_token, hash_password  # noqa: E402
from app.db.base import (  # noqa: E402
    Base,
    Difficulty,
    TaskKind,
    TaskStatus,
    UserRole,
)
from app.db.models import Position, Task, User  # noqa: E402
from app.db.session import get_session  # noqa: E402
from app.main import app  # noqa: E402
from app.services.pipeline import make_fingerprint  # noqa: E402


class FakeStorage:
    """In-memory replacement for the S3 wrapper."""

    objects: dict[str, bytes] = {}

    def put(self, filename: str, data: bytes, content_type: str) -> str:
        """Store bytes under a predictable key."""
        key = f"{len(self.objects)}/{filename}"
        self.objects[key] = data
        return key

    def get(self, key: str) -> bytes:
        """Return stored bytes."""
        return self.objects[key]

    def ensure_bucket(self) -> None:
        """Do nothing: there is no bucket."""


@pytest.fixture
def engine():
    """Create a clean schema for each test and drop it afterwards."""
    url = os.environ.get("TEST_DATABASE_URL")
    if url:
        eng = create_engine(url)
    else:
        eng = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
    Base.metadata.drop_all(eng)
    Base.metadata.create_all(eng)
    yield eng
    Base.metadata.drop_all(eng)
    eng.dispose()


@pytest.fixture
def session_factory(engine) -> sessionmaker[Session]:
    """Return a session factory bound to the test engine."""
    return sessionmaker(bind=engine, expire_on_commit=False)


@pytest.fixture
def db(session_factory) -> Iterator[Session]:
    """Provide a session for arranging test data."""
    with session_factory() as session:
        yield session


@pytest.fixture
def pipeline_calls(monkeypatch) -> list[int]:
    """Replace storage and Celery in the upload route with fakes.

    Returns the list of submission ids "sent to the queue".
    """
    FakeStorage.objects = {}
    calls: list[int] = []
    monkeypatch.setattr(submissions_routes, "Storage", FakeStorage)
    monkeypatch.setattr(
        submissions_routes,
        "process_submission_task",
        SimpleNamespace(delay=calls.append),
    )
    return calls


@pytest.fixture
def client(session_factory, pipeline_calls) -> Iterator[TestClient]:
    """API client wired to the test database (lifespan is not run)."""

    def override() -> Iterator[Session]:
        with session_factory() as session:
            yield session

    app.dependency_overrides[get_session] = override
    login_limiter.clear()
    yield TestClient(app)
    app.dependency_overrides.clear()
    login_limiter.clear()


@pytest.fixture
def make_user(db) -> Callable[..., User]:
    """Factory creating users directly in the database."""

    def factory(
        email: str = "user@example.com",
        role: UserRole = UserRole.USER,
        password: str = "password123",
    ) -> User:
        user = User(
            email=email, password_hash=hash_password(password), role=role
        )
        db.add(user)
        db.commit()
        return user

    return factory


def auth(user: User) -> dict[str, str]:
    """Return an Authorization header for ``user``."""
    return {"Authorization": f"Bearer {create_access_token(user.id)}"}


@pytest.fixture
def user(make_user) -> User:
    """A regular user."""
    return make_user("user@example.com")


@pytest.fixture
def admin(make_user) -> User:
    """An administrator."""
    return make_user("admin@example.com", UserRole.ADMIN)


@pytest.fixture
def position(db) -> Position:
    """An active position."""
    item = Position(slug="python", title="Python", description="Backend")
    db.add(item)
    db.commit()
    return item


@pytest.fixture
def make_task(db, position) -> Callable[..., Task]:
    """Factory creating tasks; published theory tasks by default."""
    counter = {"n": 0}

    def factory(**overrides) -> Task:
        counter["n"] += 1
        question = overrides.pop("question", f"Question number {counter['n']}")
        fields = {
            "position_id": position.id,
            "kind": TaskKind.THEORY,
            "title": f"Task {counter['n']}",
            "question": question,
            "answer": "An answer",
            "difficulty": Difficulty.MIDDLE,
            "topics": [],
            "status": TaskStatus.PUBLISHED,
            "confidence": 0.9,
            "fingerprint": make_fingerprint(question),
        }
        fields.update(overrides)
        task = Task(**fields)
        db.add(task)
        db.commit()
        return task

    return factory
