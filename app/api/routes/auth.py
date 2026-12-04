"""Registration and login endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select

from app.api.deps import CurrentUser, DbSession
from app.api.errors import conflict
from app.core.ratelimit import login_limiter
from app.core.security import (
    create_access_token,
    hash_password,
    verify_password,
)
from app.db.models import User
from app.schemas.api import TokenOut, UserCreate, UserOut

router = APIRouter(prefix="/auth", tags=["auth"])


def _client_ip(request: Request) -> str:
    """Return the caller's IP (proxy headers are handled by uvicorn)."""
    return request.client.host if request.client else "unknown"


@router.post("/register", response_model=UserOut, status_code=201)
def register(payload: UserCreate, session: DbSession) -> User:
    """Create a regular user account."""
    email = payload.email.lower()
    if session.scalar(select(User).where(User.email == email)):
        raise conflict("Email already used")
    user = User(email=email, password_hash=hash_password(payload.password))
    session.add(user)
    session.commit()
    return user


@router.post("/login", response_model=TokenOut)
def login(
    request: Request,
    form: Annotated[OAuth2PasswordRequestForm, Depends()],
    session: DbSession,
) -> TokenOut:
    """Exchange email and password for an access token.

    After 5 failed attempts within a minute the client IP receives 429.
    Successful logins do not reset the counter, otherwise an attacker
    with an own account could interleave valid logins between guesses.
    """
    ip = _client_ip(request)
    wait = login_limiter.retry_after(ip)
    if wait:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Too many failed login attempts, try again later",
            headers={"Retry-After": str(wait)},
        )
    user = session.scalar(
        select(User).where(User.email == form.username.strip().lower())
    )
    if user is None or not verify_password(
        form.password, user.password_hash
    ):
        login_limiter.register_failure(ip)
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED, "Wrong email or password"
        )
    return TokenOut(access_token=create_access_token(user.id))


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser) -> User:
    """Return the current user."""
    return user
