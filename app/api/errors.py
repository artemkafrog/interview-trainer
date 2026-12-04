"""Helpers that keep HTTP error responses consistent.

Policy:
    * 401 - missing or invalid credentials.
    * 403 - authenticated, but the role is insufficient (admin routes).
    * 404 - the object does not exist *or* the caller must not know that
      it exists (other users' submissions, unpublished tasks).
    * 409 - the request conflicts with the current state.
"""

from fastapi import HTTPException, status


def not_found(entity: str) -> HTTPException:
    """Return a 404 error for the given kind of object."""
    return HTTPException(status.HTTP_404_NOT_FOUND, f"{entity} not found")


def conflict(message: str) -> HTTPException:
    """Return a 409 error with the given explanation."""
    return HTTPException(status.HTTP_409_CONFLICT, message)


def bad_request(message: str) -> HTTPException:
    """Return a 400 error with the given explanation."""
    return HTTPException(status.HTTP_400_BAD_REQUEST, message)
