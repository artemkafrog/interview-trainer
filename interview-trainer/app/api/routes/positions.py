"""Position catalog endpoints."""

from fastapi import APIRouter, Response, status
from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from app.api.deps import AdminUser, DbSession
from app.api.errors import conflict, not_found
from app.db.base import TaskStatus
from app.db.models import Position, Task
from app.schemas.api import PositionCreate, PositionOut, PositionUpdate

router = APIRouter(prefix="/positions", tags=["positions"])


def _published_count(session: Session, position_id: int) -> int:
    """Count published tasks of one position."""
    query = select(func.count(Task.id)).where(
        Task.position_id == position_id,
        Task.status == TaskStatus.PUBLISHED,
    )
    return session.scalar(query) or 0


def _to_out(session: Session, position: Position) -> PositionOut:
    """Build the API model of a position including its task counter."""
    out = PositionOut.model_validate(position)
    out.tasks_count = _published_count(session, position.id)
    return out


def _get_active(session: Session, position_id: int) -> Position:
    """Load an active position or raise 404 (archived ones are hidden)."""
    position = session.get(Position, position_id)
    if position is None or not position.is_active:
        raise not_found("Position")
    return position


@router.get("", response_model=list[PositionOut])
def list_positions(session: DbSession) -> list[PositionOut]:
    """List active positions with the number of published tasks."""
    query = (
        select(Position, func.count(Task.id))
        .outerjoin(
            Task,
            and_(
                Task.position_id == Position.id,
                Task.status == TaskStatus.PUBLISHED,
            ),
        )
        .where(Position.is_active.is_(True))
        .group_by(Position.id)
        .order_by(Position.title)
    )
    result = []
    for position, count in session.execute(query):
        out = PositionOut.model_validate(position)
        out.tasks_count = count
        result.append(out)
    return result


@router.post("", response_model=PositionOut, status_code=201)
def create_position(
    payload: PositionCreate, session: DbSession, _admin: AdminUser
) -> PositionOut:
    """Create a position (admin only)."""
    if session.scalar(select(Position).where(Position.slug == payload.slug)):
        raise conflict("Slug already used")
    position = Position(**payload.model_dump())
    session.add(position)
    session.commit()
    return _to_out(session, position)


@router.get("/{position_id}", response_model=PositionOut)
def get_position(position_id: int, session: DbSession) -> PositionOut:
    """Return one active position."""
    return _to_out(session, _get_active(session, position_id))


@router.patch("/{position_id}", response_model=PositionOut)
def update_position(
    position_id: int,
    payload: PositionUpdate,
    session: DbSession,
    _admin: AdminUser,
) -> PositionOut:
    """Edit a position or restore an archived one (admin only)."""
    position = session.get(Position, position_id)
    if position is None:
        raise not_found("Position")
    for field, value in payload.model_dump(exclude_none=True).items():
        setattr(position, field, value)
    session.commit()
    return _to_out(session, position)


@router.delete("/{position_id}", status_code=status.HTTP_204_NO_CONTENT)
def archive_position(
    position_id: int, session: DbSession, _admin: AdminUser
) -> Response:
    """Archive a position: it disappears from lists but nothing is lost."""
    position = session.get(Position, position_id)
    if position is None:
        raise not_found("Position")
    position.is_active = False
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
