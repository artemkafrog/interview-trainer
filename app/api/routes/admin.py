"""Moderation endpoints for administrators."""

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select

from app.api.deps import AdminUser, DbSession
from app.db.base import TaskStatus
from app.db.models import Task
from app.schemas.api import ReviewDecision, TaskEdit, TaskOut

router = APIRouter(prefix="/admin", tags=["admin"])


def _get_task(session: DbSession, task_id: int) -> Task:
    """Load a task or raise 404."""
    task = session.get(Task, task_id)
    if task is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Task not found")
    return task


@router.get("/review-queue", response_model=list[TaskOut])
def review_queue(session: DbSession, _admin: AdminUser) -> list[Task]:
    """List tasks waiting for moderation, least confident first."""
    query = (
        select(Task)
        .where(Task.status == TaskStatus.NEEDS_REVIEW)
        .order_by(Task.confidence)
    )
    return list(session.scalars(query))


@router.patch("/tasks/{task_id}", response_model=TaskOut)
def edit_task(
    task_id: int, payload: TaskEdit, session: DbSession, _admin: AdminUser
) -> Task:
    """Edit fields of a task during review."""
    task = _get_task(session, task_id)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(task, field, value)
    session.commit()
    return task


@router.post("/tasks/{task_id}/approve", response_model=TaskOut)
def approve(
    task_id: int,
    payload: ReviewDecision,
    session: DbSession,
    _admin: AdminUser,
) -> Task:
    """Publish a task."""
    task = _get_task(session, task_id)
    task.status = TaskStatus.PUBLISHED
    task.review_note = payload.note
    session.commit()
    return task


@router.post("/tasks/{task_id}/reject", response_model=TaskOut)
def reject(
    task_id: int,
    payload: ReviewDecision,
    session: DbSession,
    _admin: AdminUser,
) -> Task:
    """Reject a task."""
    task = _get_task(session, task_id)
    task.status = TaskStatus.REJECTED
    task.review_note = payload.note
    session.commit()
    return task
