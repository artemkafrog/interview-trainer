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


class ORMModel(BaseModel):
    """Base for models built from ORM objects."""

    model_config = ConfigDict(from_attributes=True)


class UserCreate(BaseModel):
    """Registration payload."""

    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class UserOut(ORMModel):
    """Public user representation."""

    id: int
    email: EmailStr
    role: UserRole


class TokenOut(BaseModel):
    """Access token response."""

    access_token: str
    token_type: str = "bearer"


class PositionCreate(BaseModel):
    """Payload for creating a position (admin only)."""

    slug: str = Field(pattern=r"^[a-z0-9-]+$", max_length=120)
    title: str = Field(max_length=255)
    description: str = ""


class PositionOut(ORMModel):
    """Position representation."""

    id: int
    slug: str
    title: str
    description: str


class SubmissionOut(ORMModel):
    """Submission status representation."""

    id: int
    position_id: int
    status: SubmissionStatus
    error: str | None
    created_at: datetime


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


class SolutionUpdate(BaseModel):
    """Payload for adding a missing solution to a practice task."""

    solution: str = Field(min_length=1)
    code_language: str | None = None


class TaskEdit(BaseModel):
    """Admin edit of a task before approval."""

    title: str | None = None
    question: str | None = None
    answer: str | None = None
    solution: str | None = None
    difficulty: Difficulty | None = None


class ReviewDecision(BaseModel):
    """Admin decision payload."""

    note: str | None = None
