"""Pydantic request and response models."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.db.base import (
    Difficulty,
    SubmissionStatus,
    TaskKind,
    TaskStatus,
    UserRole,
)

MAX_TEXT_LEN = 20_000
MAX_TITLE_LEN = 255
MAX_NOTE_LEN = 2_000


class ORMModel(BaseModel):
    """Base for models built from ORM objects."""

    model_config = ConfigDict(from_attributes=True)


class Payload(BaseModel):
    """Base for request bodies: surrounding whitespace is stripped."""

    model_config = ConfigDict(str_strip_whitespace=True)


class Page[T](BaseModel):
    """Generic paginated list: one page of items and the overall total."""

    items: list[T]
    total: int


class UserCreate(BaseModel):
    """Registration payload."""

    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class UserOut(ORMModel):
    """Public user representation."""

    id: int
    email: EmailStr
    role: UserRole


class RoleUpdate(BaseModel):
    """Payload for changing a user's role (admin only)."""

    role: UserRole


class TokenOut(BaseModel):
    """Access token response."""

    access_token: str
    token_type: str = "bearer"


class PositionCreate(Payload):
    """Payload for creating a position (admin only)."""

    slug: str = Field(pattern=r"^[a-z0-9-]+$", min_length=1, max_length=120)
    title: str = Field(min_length=1, max_length=MAX_TITLE_LEN)
    description: str = Field(default="", max_length=MAX_TEXT_LEN)


class PositionUpdate(Payload):
    """Partial update of a position; the slug is immutable."""

    title: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=MAX_TEXT_LEN)
    is_active: bool | None = None


class PositionOut(ORMModel):
    """Position representation."""

    id: int
    slug: str
    title: str
    description: str
    is_active: bool = True
    tasks_count: int = 0


class SubmissionOut(ORMModel):
    """Submission status representation."""

    id: int
    position_id: int
    status: SubmissionStatus
    error: str | None
    created_at: datetime
    updated_at: datetime


class TaskOut(ORMModel):
    """Task representation."""

    id: int
    position_id: int
    kind: TaskKind
    title: str
    question: str
    answer: str | None
    solution: str | None
    code_language: str | None
    difficulty: Difficulty
    topics: list[str]
    status: TaskStatus
    confidence: float
    review_note: str | None
    created_at: datetime


class SolutionUpdate(Payload):
    """Payload for adding a missing solution to a practice task."""

    solution: str = Field(min_length=1, max_length=MAX_TEXT_LEN)
    code_language: str | None = Field(default=None, max_length=40)


class TaskEdit(Payload):
    """Admin edit of a task before approval."""

    title: str | None = Field(default=None, min_length=1, max_length=255)
    question: str | None = Field(default=None, min_length=1, max_length=20_000)
    answer: str | None = Field(default=None, max_length=MAX_TEXT_LEN)
    solution: str | None = Field(default=None, max_length=MAX_TEXT_LEN)
    difficulty: Difficulty | None = None


class ReviewDecision(Payload):
    """Admin decision payload."""

    note: str | None = Field(default=None, max_length=MAX_NOTE_LEN)


class AdminStats(BaseModel):
    """Aggregated counters for the admin dashboard."""

    tasks_by_status: dict[str, int]
    tasks_by_kind: dict[str, int]
    submissions_by_status: dict[str, int]
    users_total: int
