from sqlalchemy import select

from app.db.base import UserRole
from app.db.models import Position, User
from scripts.seed import POSITIONS, seed_admin, seed_positions


def test_seed_positions_is_idempotent(db):
    assert seed_positions(db) == len(POSITIONS) == 5
    assert seed_positions(db) == 0
    assert db.scalar(select(Position).where(Position.slug == "devops"))


def test_seed_admin_creates_once_and_lowercases(db):
    assert seed_admin(db, "Admin@Example.com", "password123") is True
    assert seed_admin(db, "admin@example.com", "other-password") is False
    user = db.scalar(select(User))
    assert user.email == "admin@example.com"
    assert user.role == UserRole.ADMIN
