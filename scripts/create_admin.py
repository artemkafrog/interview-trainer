"""Create an administrator or promote an existing user.

Usage:
    python -m scripts.create_admin EMAIL PASSWORD
"""

import argparse

from sqlalchemy import select

from app.core.security import hash_password
from app.db.base import UserRole
from app.db.models import User
from app.db.session import SessionLocal


def main() -> None:
    """Create the admin user or reset the password of an existing one."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("email")
    parser.add_argument("password")
    args = parser.parse_args()

    with SessionLocal() as session:
        user = session.scalar(select(User).where(User.email == args.email))
        if user is None:
            user = User(
                email=args.email,
                password_hash=hash_password(args.password),
            )
            session.add(user)
        else:
            user.password_hash = hash_password(args.password)
        user.role = UserRole.ADMIN
        session.commit()
    print(f"Admin ready: {args.email}")


if __name__ == "__main__":
    main()
