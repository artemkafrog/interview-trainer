"""Declarative base and shared enums."""

import enum

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Base class for all ORM models."""


class UserRole(enum.StrEnum):
    """Access level of a user."""

    USER = "user"
    ADMIN = "admin"


class TaskKind(enum.StrEnum):
    """Type of an interview item."""

    THEORY = "theory"
    PRACTICE = "practice"


class TaskStatus(enum.StrEnum):
    """Moderation state of a task."""

    PUBLISHED = "published"
    NEEDS_REVIEW = "needs_review"
    REJECTED = "rejected"


class SubmissionStatus(enum.StrEnum):
    """Processing state of an uploaded batch of files."""

    UPLOADED = "uploaded"
    PROCESSING = "processing"
    DONE = "done"
    FAILED = "failed"


class Difficulty(enum.StrEnum):
    """Expected seniority level for a task."""

    JUNIOR = "junior"
    MIDDLE = "middle"
    SENIOR = "senior"
