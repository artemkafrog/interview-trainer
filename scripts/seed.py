"""Seed development data: demo positions and a demo administrator.

Usage:
    python -m scripts.seed              # positions + demo admin
    python -m scripts.seed --no-admin   # positions only (safe for prod)

The demo admin is meant for local development only. Its credentials come
from SEED_ADMIN_EMAIL / SEED_ADMIN_PASSWORD (defaults below).
"""

import argparse
import os

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.db.base import UserRole
from app.db.models import Position, User
from app.db.session import SessionLocal

POSITIONS = [
    ("python-backend", "Python Backend Developer",
     "Python, web frameworks, databases, async, testing."),
    ("frontend", "Frontend Developer",
     "JavaScript/TypeScript, browser APIs, frameworks, CSS."),
    ("qa-engineer", "QA Engineer",
     "Test design, automation, API and UI testing, CI."),
    ("devops", "DevOps Engineer",
     "Linux, containers, CI/CD, cloud, monitoring."),
    ("data-analyst", "Data Analyst",
     "SQL, statistics, visualization, product analytics."),
]
DEFAULT_ADMIN_EMAIL = "admin@example.com"
DEFAULT_ADMIN_PASSWORD = "admin-demo-12345"


def seed_positions(session: Session) -> int:
    """Insert missing positions and return how many were created."""
    existing = set(session.scalars(select(Position.slug)))
    created = 0
    for slug, title, description in POSITIONS:
        if slug not in existing:
            session.add(
                Position(slug=slug, title=title, description=description)
            )
            created += 1
    session.commit()
    return created


def seed_admin(session: Session, email: str, password: str) -> bool:
    """Create the demo admin if absent; return True when created."""
    email = email.lower()
    if session.scalar(select(User).where(User.email == email)):
        return False
    session.add(
        User(
            email=email,
            password_hash=hash_password(password),
            role=UserRole.ADMIN,
        )
    )
    session.commit()
    return True


def main() -> None:
    """Parse arguments and seed the database (idempotent)."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--no-admin", action="store_true", help="skip the demo admin"
    )
    args = parser.parse_args()
    with SessionLocal() as session:
        print(f"Positions created: {seed_positions(session)}")
        if not args.no_admin:
            email = os.environ.get("SEED_ADMIN_EMAIL", DEFAULT_ADMIN_EMAIL)
            password = os.environ.get(
                "SEED_ADMIN_PASSWORD", DEFAULT_ADMIN_PASSWORD
            )
            if seed_admin(session, email, password):
                print(f"Demo admin created: {email} (dev only!)")
            else:
                print(f"Admin already exists: {email}")


if __name__ == "__main__":
    main()
