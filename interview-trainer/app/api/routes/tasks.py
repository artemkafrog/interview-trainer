"""Task catalog endpoints."""

import json
from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import String, cast, or_, select

from app.api.deps import CurrentUser, DbSession
from app.api.errors import conflict, not_found
from app.api.pagination import Limit, Offset, paginate
from app.db.base import Difficulty, TaskKind, TaskStatus
from app.db.models import Position, Task
from app.schemas.api import Page, SolutionUpdate, TaskOut

router = APIRouter(tags=["tasks"])

_ESCAPE = "\\"


def _like(text: str) -> str:
    """Build a ``%text%`` pattern with LIKE wildcards escaped."""
    escaped = (
        text.replace(_ESCAPE, _ESCAPE * 2)
        .replace("%", _ESCAPE + "%")
        .replace("_", _ESCAPE + "_")
    )
    return f"%{escaped}%"


@router.get("/positions/{position_id}/tasks", response_model=Page[TaskOut])
def list_tasks(
    position_id: int,
    session: DbSession,
    kind: TaskKind | None = None,
    difficulty: Difficulty | None = None,
    topic: Annotated[str | None, Query(max_length=60)] = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
    limit: Limit = 50,
    offset: Offset = 0,
) -> Page[TaskOut]:
    """List published tasks of a position with optional filters.

    ``q`` searches the title and the question text (case-insensitive),
    ``topic`` matches one element of the task's topic list.
    """
    position = session.get(Position, position_id)
    if position is None or not position.is_active:
        raise not_found("Position")
    query = select(Task).where(
        Task.position_id == position_id,
        Task.status == TaskStatus.PUBLISHED,
    )
    if kind:
        query = query.where(Task.kind == kind)
    if difficulty:
        query = query.where(Task.difficulty == difficulty)
    if topic and topic.strip():
        # Topics are stored as a JSON array of strings; match one element.
        element = _like(json.dumps(topic.strip()))
        query = query.where(
            cast(Task.topics, String).ilike(element, escape=_ESCAPE)
        )
    if q and q.strip():
        pattern = _like(q.strip())
        query = query.where(
            or_(
                Task.title.ilike(pattern, escape=_ESCAPE),
                Task.question.ilike(pattern, escape=_ESCAPE),
            )
        )
    return paginate(session, query.order_by(Task.id), TaskOut, limit, offset)


@router.get("/me/tasks", response_model=Page[TaskOut])
def my_tasks(
    session: DbSession,
    user: CurrentUser,
    task_status: Annotated[TaskStatus | None, Query(alias="status")] = None,
    limit: Limit = 50,
    offset: Offset = 0,
) -> Page[TaskOut]:
    """List the caller's own contributions in any moderation status."""
    query = select(Task).where(Task.author_id == user.id)
    if task_status:
        query = query.where(Task.status == task_status)
    query = query.order_by(Task.created_at.desc(), Task.id.desc())
    return paginate(session, query, TaskOut, limit, offset)


@router.get("/tasks/{task_id}", response_model=TaskOut)
def get_task(task_id: int, session: DbSession) -> Task:
    """Return one published task."""
    task = session.get(Task, task_id)
    if task is None or task.status != TaskStatus.PUBLISHED:
        raise not_found("Task")
    return task


@router.put("/tasks/{task_id}/solution", response_model=TaskOut)
def add_solution(
    task_id: int,
    payload: SolutionUpdate,
    session: DbSession,
    _user: CurrentUser,
) -> Task:
    """Add a solution to a published practice task that has none.

    The updated task goes back to moderation.
    """
    task = session.get(Task, task_id)
    if (
        task is None
        or task.kind != TaskKind.PRACTICE
        or task.status != TaskStatus.PUBLISHED
    ):
        raise not_found("Task")
    if task.solution:
        raise conflict("Task already has a solution")
    task.solution = payload.solution
    task.code_language = payload.code_language or task.code_language
    task.status = TaskStatus.NEEDS_REVIEW
    session.commit()
    return task
