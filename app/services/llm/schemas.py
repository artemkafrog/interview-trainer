"""Structured output schema returned by the language model."""

from pydantic import BaseModel, Field

from app.db.base import Difficulty, TaskKind


class ParsedTask(BaseModel):
    """One interview item rewritten in the unified style."""

    kind: TaskKind
    title: str = Field(max_length=200)
    question: str = Field(description="Task statement in Markdown.")
    answer: str | None = Field(
        default=None, description="Short reference answer in Markdown."
    )
    solution: str | None = Field(
        default=None,
        description="Practice only: code or step-by-step solution.",
    )
    code_language: str | None = None
    difficulty: Difficulty = Difficulty.MIDDLE
    topics: list[str] = Field(default_factory=list, max_length=8)
    confidence: float = Field(
        ge=0.0, le=1.0, description="Self-assessed quality, 0..1."
    )
    issues: list[str] = Field(
        default_factory=list,
        description="Doubts: wrong answer, off-topic, unreadable, etc.",
    )


class ParsedBatch(BaseModel):
    """All items found in one submission."""

    tasks: list[ParsedTask] = Field(default_factory=list)
    rejected_reason: str | None = Field(
        default=None,
        description="Set when the content is unrelated to interviews.",
    )
