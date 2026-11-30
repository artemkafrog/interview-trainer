"""File upload endpoints that start the AI pipeline."""

from pathlib import PurePath

from fastapi import APIRouter, HTTPException, UploadFile, status

from app.api.deps import CurrentUser, DbSession
from app.core.config import get_settings
from app.db.models import Position, SourceFile, Submission
from app.schemas.api import SubmissionOut
from app.services.extraction.extractors import supported_extensions
from app.services.storage import Storage
from app.workers.tasks import process_submission_task

router = APIRouter(tags=["submissions"])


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
    if session.get(Position, position_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Position not found")
    if not 0 < len(files) <= settings.max_files_per_submission:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Bad file count")

    storage = Storage()
    submission = Submission(position_id=position_id, author_id=user.id)
    for upload in files:
        name = PurePath(upload.filename or "file").name
        if PurePath(name).suffix.lower() not in supported_extensions():
            raise HTTPException(
                status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                f"Unsupported file: {name}",
            )
        data = await upload.read()
        if len(data) > settings.max_upload_mb * 1024 * 1024:
            raise HTTPException(
                status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                f"File too large: {name}",
            )
        content_type = upload.content_type or "application/octet-stream"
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


@router.get("/submissions/{submission_id}", response_model=SubmissionOut)
def get_submission(
    submission_id: int, session: DbSession, user: CurrentUser
) -> Submission:
    """Return processing status of a submission."""
    submission = session.get(Submission, submission_id)
    if submission is None or (
        submission.author_id != user.id and user.role.value != "admin"
    ):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    return submission
