"""Position catalog endpoints."""

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select

from app.api.deps import AdminUser, DbSession
from app.db.models import Position
from app.schemas.api import PositionCreate, PositionOut

router = APIRouter(prefix="/positions", tags=["positions"])


@router.get("", response_model=list[PositionOut])
def list_positions(session: DbSession) -> list[Position]:
    """List all positions."""
    return list(session.scalars(select(Position).order_by(Position.title)))


@router.post("", response_model=PositionOut, status_code=201)
def create_position(
    payload: PositionCreate, session: DbSession, _admin: AdminUser
) -> Position:
    """Create a position (admin only)."""
    if session.scalar(
        select(Position).where(Position.slug == payload.slug)
    ):
        raise HTTPException(status.HTTP_409_CONFLICT, "Slug already used")
    position = Position(**payload.model_dump())
    session.add(position)
    session.commit()
    return position


@router.get("/{position_id}", response_model=PositionOut)
def get_position(position_id: int, session: DbSession) -> Position:
    """Return one position."""
    position = session.get(Position, position_id)
    if position is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Position not found")
    return position
