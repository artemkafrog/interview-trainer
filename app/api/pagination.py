"""Shared pagination helpers for list endpoints."""

from typing import Annotated

from fastapi import Query
from pydantic import BaseModel
from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.schemas.api import Page

Limit = Annotated[int, Query(ge=1, le=200, description="Page size")]
Offset = Annotated[int, Query(ge=0, description="Items to skip")]


def paginate[T: BaseModel](
    session: Session,
    query: Select,
    schema: type[T],
    limit: int,
    offset: int,
) -> Page[T]:
    """Run ``query`` and wrap one page of rows into ``Page[schema]``.

    ``query`` must select one ORM entity and carry its own ordering; the
    total is counted over the same filters without the ordering.
    """
    total = session.scalar(
        select(func.count()).select_from(query.order_by(None).subquery())
    )
    rows = session.scalars(query.limit(limit).offset(offset))
    return Page[schema](
        items=[schema.model_validate(row) for row in rows],
        total=total or 0,
    )
