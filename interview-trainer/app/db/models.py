"""ORM models."""

from datetime import UTC, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import expression

from app.db.base import (
    Base,
    Difficulty,
    SubmissionStatus,
    TaskKind,
    TaskStatus,
    UserRole,
)


def _now() -> datetime:
    """Return the current UTC time."""
    return datetime.now(UTC)


class User(Base):
    """Registered service user."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[UserRole] = mapped_column(
        Enum(UserRole), default=UserRole.USER
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now
    )


class Position(Base):
    """Job position, e.g. "Python Backend Developer"."""

    __tablename__ = "positions"

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    title: Mapped[str] = mapped_column(String(255))
    description: Mapped[str] = mapped_column(Text, default="")
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=expression.true()
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now
    )

    tasks: Mapped[list["Task"]] = relationship(back_populates="position")


class Submission(Base):
    """A batch of files uploaded by a user for one position."""

    __tablename__ = "submissions"

    id: Mapped[int] = mapped_column(primary_key=True)
    position_id: Mapped[int] = mapped_column(ForeignKey("positions.id"))
    author_id: Mapped[int] = mapped_column(
        ForeignKey("users.id"), index=True
    )
    status: Mapped[SubmissionStatus] = mapped_column(
        Enum(SubmissionStatus), default=SubmissionStatus.UPLOADED
    )
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, onupdate=_now
    )

    files: Mapped[list["SourceFile"]] = relationship(
        back_populates="submission", cascade="all, delete-orphan"
    )


class SourceFile(Base):
    """A single uploaded file stored in object storage."""

    __tablename__ = "source_files"

    id: Mapped[int] = mapped_column(primary_key=True)
    submission_id: Mapped[int] = mapped_column(ForeignKey("submissions.id"))
    filename: Mapped[str] = mapped_column(String(255))
    content_type: Mapped[str] = mapped_column(String(120))
    storage_key: Mapped[str] = mapped_column(String(512))

    submission: Mapped[Submission] = relationship(back_populates="files")


class Task(Base):
    """A normalized theory question or practical assignment."""

    __tablename__ = "tasks"
    __table_args__ = (
        UniqueConstraint("position_id", "fingerprint", name="uq_task_fp"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    position_id: Mapped[int] = mapped_column(
        ForeignKey("positions.id"), index=True
    )
    submission_id: Mapped[int | None] = mapped_column(
        ForeignKey("submissions.id")
    )
    author_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id"), index=True
    )
    kind: Mapped[TaskKind] = mapped_column(Enum(TaskKind), index=True)
    title: Mapped[str] = mapped_column(String(255))
    question: Mapped[str] = mapped_column(Text)
    answer: Mapped[str | None] = mapped_column(Text)
    solution: Mapped[str | None] = mapped_column(Text)
    code_language: Mapped[str | None] = mapped_column(String(40))
    difficulty: Mapped[Difficulty] = mapped_column(
        Enum(Difficulty), default=Difficulty.MIDDLE
    )
    topics: Mapped[list[str]] = mapped_column(JSON, default=list)
    status: Mapped[TaskStatus] = mapped_column(
        Enum(TaskStatus), default=TaskStatus.NEEDS_REVIEW, index=True
    )
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    review_note: Mapped[str | None] = mapped_column(Text)
    fingerprint: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, index=True
    )

    position: Mapped[Position] = relationship(back_populates="tasks")
