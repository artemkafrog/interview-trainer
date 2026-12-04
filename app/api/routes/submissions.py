"""File upload endpoints that start the AI pipeline."""

import re
from datetime import UTC, datetime, timedelta
from pathlib import PurePath

from fastapi import APIRouter, HTTPException, UploadFile, status
from sqlalchemy import func, select

from app.api.deps import CurrentUser, DbSession
from app.api.errors import bad_request, not_found
from app.api.pagination import Limit, Offset, paginate
from app.core.config import get_settings
from app.core.filetypes import FileTypeError, detect_file_type
from app.db.base import SubmissionStatus, UserRole
from app.db.models import Position, SourceFile, Submission
from app.schemas.api import Page, SubmissionOut
from app.services.extraction.extractors import supported_extensions
from app.services.storage import Storage
from app.workers.tasks import process_submission_task

router = APIRouter(tags=["submissions"])

MAX_FILENAME_LEN = 200
# A submission that did not finish within this time no longer counts
# against the per-user limit (the worker has probably died).
ACTIVE_WINDOW = timedelta(minutes=30)


def _safe_filename(raw: str | None) -> str:
    """Strip directories and control characters, keep the name short."""
    name = re.split(r"[\\/]", raw or "")[-1]
    name = re.sub(r"[\x00-\x1f\x7f]", "", name).strip() or "file"
    if len(name) > MAX_FILENAME_LEN:
        suffix = PurePath(name).suffix[:20]
        name = name[: MAX_FILENAME_LEN - len(suffix)] + suffix
    return name


def _check_active_limit(session: DbSession, user_id: int) -> None:
    """Reject the upload if the user has too many unfinished batches."""
    since = datetime.now(UTC) - ACTIVE_WINDOW
    active = session.scalar(
        select(func.count(Submission.id)).where(
            Submission.author_id == user_id,
            Submission.status.in_(
                [SubmissionStatus.UPLOADED, SubmissionStatus.PROCESSING]
            ),
            Submission.updated_at > since,
        )
    )
    if (active or 0) >= get_settings().max_active_submissions_per_user:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Too many submissions are still processing, wait a bit",
        )


@router.post(
    "/positions/{position_id}/submissions",
    response_model=SubmissionOut,
    status_code=status.HTTP_202_ACCEPTED,
)
async def create_submission(
    position_id: int,
    files: list[UploadFile],
    session: DbSession,
    user: CurrentUser,
) -> Submission:
    """Upload files with tasks; processing continues in background."""
    settings = get_settings()
    position = session.get(Position, position_id)
    if position is None or not position.is_active:
        raise not_found("Position")
    if not 0 < len(files) <= settings.max_files_per_submission:
        raise bad_request(
            f"Upload from 1 to {settings.max_files_per_submission} files"
        )
    _check_active_limit(session, user.id)

    # Validate every file first so nothing is stored for a bad batch.
    limit = settings.max_upload_mb * 1024 * 1024
    prepared: list[tuple[str, bytes, str]] = []
    for upload in files:
        name = _safe_filename(upload.filename)
        if PurePath(name).suffix.lower() not in supported_extensions():
            raise HTTPException(
                status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                f"Unsupported file: {name}",
            )
        data = await upload.read(limit + 1)
        if len(data) > limit:
            raise HTTPException(
                413,
                f"File too large: {name}",
            )
        try:
            content_type = detect_file_type(name, data)
        except FileTypeError as exc:
            raise HTTPException(
                status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, f"{name}: {exc}"
            ) from exc
        prepared.append((name, data, content_type))

    storage = Storage()
    submission = Submission(position_id=position_id, author_id=user.id)
    for name, data, content_type in prepared:
        submission.files.append(
            SourceFile(
                filename=name,
                content_type=content_type,
                storage_key=storage.put(name, data, content_type),
            )
        )
    session.add(submission)
    session.commit()
    process_submission_task.delay(submission.id)
    return submission


@router.get("/me/submissions", response_model=Page[SubmissionOut])
def my_submissions(
    session: DbSession,
    user: CurrentUser,
    limit: Limit = 50,
    offset: Offset = 0,
) -> Page[SubmissionOut]:
    """List the caller's uploads, newest first."""
    query = (
        select(Submission)
        .where(Submission.author_id == user.id)
        .order_by(Submission.created_at.desc(), Submission.id.desc())
    )
    return paginate(session, query, SubmissionOut, limit, offset)


@router.get("/submissions/{submission_id}", response_model=SubmissionOut)
def get_submission(
    submission_id: int, session: DbSession, user: CurrentUser
) -> Submission:
    """Return processing status of a submission."""
    submission = session.get(Submission, submission_id)
    if submission is None or (
        submission.author_id != user.id and user.role != UserRole.ADMIN
    ):
        raise not_found("Submission")
    return submission
