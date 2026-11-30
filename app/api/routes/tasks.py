"""Task catalog endpoints."""

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import select

from app.api.deps import CurrentUser, DbSession
from app.db.base import Difficulty, TaskKind, TaskStatus
from app.db.models import Task
from app.schemas.api import SolutionUpdate, TaskOut

router = APIRouter(tags=["tasks"])


@router.get("/positions/{position_id}/tasks", response_model=list[TaskOut])
def list_tasks(
    position_id: int,
    session: DbSession,
    kind: TaskKind | None = None,
    difficulty: Difficulty | None = None,
    limit: int = Query(50, le=200),
    offset: int = 0,
) -> list[Task]:
    """List published tasks of a position with optional filters."""
    query = select(Task).where(
        Task.position_id == position_id,
        Task.status == TaskStatus.PUBLISHED,
    )
    if kind:
        query = query.where(Task.kind == kind)
    if difficulty:
        query = query.where(Task.difficulty == difficulty)
    query = query.order_by(Task.id).limit(limit).offset(offset)
    return list(session.scalars(query))


@router.get("/tasks/{task_id}", response_model=TaskOut)
def get_task(task_id: int, session: DbSession) -> Task:
    """Return one published task."""
    task = session.get(Task, task_id)
    if task is None or task.status != TaskStatus.PUBLISHED:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Task not found")
    return task


@router.put("/tasks/{task_id}/solution", response_model=TaskOut)
def add_solution(
    task_id: int,
    payload: SolutionUpdate,
    session: DbSession,
    _user: CurrentUser,
) -> Task:
    """Add a solution to a practice task that has none.

    The updated task goes back to moderation.
    """
    task = session.get(Task, task_id)
    if task is None or task.kind != TaskKind.PRACTICE:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Task not found")
    if task.solution:
        raise HTTPException(status.HTTP_409_CONFLICT, "Already has one")
    task.solution = payload.solution
    task.code_language = payload.code_language or task.code_language
    task.status = TaskStatus.NEEDS_REVIEW
    session.commit()
    return task
