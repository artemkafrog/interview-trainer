"""Moderation and management endpoints for administrators."""

from fastapi import APIRouter
from sqlalchemy import func, select

from app.api.deps import AdminUser, DbSession
from app.api.errors import bad_request, not_found
from app.api.pagination import Limit, Offset, paginate
from app.db.base import TaskStatus
from app.db.models import Submission, Task, User
from app.schemas.api import (
    AdminStats,
    Page,
    ReviewDecision,
    RoleUpdate,
    TaskEdit,
    TaskOut,
    UserOut,
)

router = APIRouter(prefix="/admin", tags=["admin"])

# Columns that must never become NULL when a field is omitted or null.
_REQUIRED_EDIT_FIELDS = {"title", "question", "difficulty"}


def _get_task(session: DbSession, task_id: int) -> Task:
    """Load a task or raise 404."""
    task = session.get(Task, task_id)
    if task is None:
        raise not_found("Task")
    return task


@router.get("/review-queue", response_model=Page[TaskOut])
def review_queue(
    session: DbSession,
    _admin: AdminUser,
    limit: Limit = 50,
    offset: Offset = 0,
) -> Page[TaskOut]:
    """List tasks waiting for moderation, least confident first."""
    query = (
        select(Task)
        .where(Task.status == TaskStatus.NEEDS_REVIEW)
        .order_by(Task.confidence, Task.id)
    )
    return paginate(session, query, TaskOut, limit, offset)


@router.get("/stats", response_model=AdminStats)
def stats(session: DbSession, _admin: AdminUser) -> AdminStats:
    """Return counters of tasks, submissions and users."""

    def grouped(column) -> dict[str, int]:
        """Count rows per distinct value of an enum column."""
        rows = session.execute(select(column, func.count()).group_by(column))
        return {value.value: count for value, count in rows}

    return AdminStats(
        tasks_by_status=grouped(Task.status),
        tasks_by_kind=grouped(Task.kind),
        submissions_by_status=grouped(Submission.status),
        users_total=session.scalar(select(func.count(User.id))) or 0,
    )


@router.post("/users/{user_id}/role", response_model=UserOut)
def set_role(
    user_id: int, payload: RoleUpdate, session: DbSession, admin: AdminUser
) -> User:
    """Change the role of a user (promote or demote)."""
    user = session.get(User, user_id)
    if user is None:
        raise not_found("User")
    if user.id == admin.id and payload.role != admin.role:
        raise bad_request("You cannot change your own role")
    user.role = payload.role
    session.commit()
    return user


@router.patch("/tasks/{task_id}", response_model=TaskOut)
def edit_task(
    task_id: int, payload: TaskEdit, session: DbSession, _admin: AdminUser
) -> Task:
    """Edit fields of a task during review.

    ``answer`` and ``solution`` may be set to ``null`` to clear them;
    required fields that are ``null`` are left unchanged.
    """
    task = _get_task(session, task_id)
    for field, value in payload.model_dump(exclude_unset=True).items():
        if value is None and field in _REQUIRED_EDIT_FIELDS:
            continue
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
