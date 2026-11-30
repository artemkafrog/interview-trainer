"""Submission processing pipeline: extract -> normalize -> moderate."""

import hashlib
import logging
import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.base import SubmissionStatus, TaskKind, TaskStatus
from app.db.models import Position, Submission, Task
from app.services.extraction.base import (
    ExtractedContent,
    UnsupportedFileError,
)
from app.services.extraction.extractors import extract
from app.services.llm.client import LLMClient
from app.services.llm.schemas import ParsedTask
from app.services.storage import Storage

logger = logging.getLogger(__name__)


def make_fingerprint(question: str) -> str:
    """Return a hash of the normalized question used for deduplication."""
    normalized = re.sub(r"\W+", " ", question.lower()).strip()
    return hashlib.sha256(normalized.encode()).hexdigest()


def decide_status(parsed: ParsedTask) -> TaskStatus:
    """Auto-publish confident items, send doubtful ones to admins."""
    threshold = get_settings().auto_publish_threshold
    if parsed.issues or parsed.confidence < threshold:
        return TaskStatus.NEEDS_REVIEW
    if parsed.kind == TaskKind.THEORY and not parsed.answer:
        return TaskStatus.NEEDS_REVIEW
    return TaskStatus.PUBLISHED


def _extract_all(
    submission: Submission, storage: Storage
) -> list[ExtractedContent]:
    """Download and extract every file of a submission."""
    contents: list[ExtractedContent] = []
    for source in submission.files:
        try:
            item = extract(source.filename, storage.get(source.storage_key))
        except UnsupportedFileError:
            logger.warning("Skipping unsupported file %s", source.filename)
            continue
        if not item.is_empty:
            contents.append(item)
    return contents


def process_submission(
    session: Session,
    submission_id: int,
    llm: LLMClient,
    storage: Storage,
) -> int:
    """Run the full pipeline for one submission.

    Returns:
        The number of tasks created.
    """
    submission = session.get(Submission, submission_id)
    if submission is None:
        raise ValueError(f"Submission {submission_id} not found")
    position = session.get(Position, submission.position_id)

    submission.status = SubmissionStatus.PROCESSING
    session.commit()
    try:
        contents = _extract_all(submission, storage)
        if not contents:
            raise ValueError("No readable content in uploaded files")
        batch = llm.parse_tasks(contents, position.title)
        created = 0
        for parsed in batch.tasks:
            fingerprint = make_fingerprint(parsed.question)
            exists = session.scalar(
                select(Task.id).where(
                    Task.position_id == position.id,
                    Task.fingerprint == fingerprint,
                )
            )
            if exists:
                continue
            session.add(
                Task(
                    position_id=position.id,
                    submission_id=submission.id,
                    author_id=submission.author_id,
                    kind=parsed.kind,
                    title=parsed.title,
                    question=parsed.question,
                    answer=parsed.answer,
                    solution=parsed.solution,
                    code_language=parsed.code_language,
                    difficulty=parsed.difficulty,
                    topics=parsed.topics,
                    confidence=parsed.confidence,
                    status=decide_status(parsed),
                    review_note="; ".join(parsed.issues) or None,
                    fingerprint=fingerprint,
                )
            )
            created += 1
        submission.status = SubmissionStatus.DONE
        submission.error = batch.rejected_reason
        session.commit()
        return created
    except Exception as exc:
        session.rollback()
        submission.status = SubmissionStatus.FAILED
        submission.error = str(exc)[:1000]
        session.commit()
        logger.exception("Submission %s failed", submission_id)
        return 0
