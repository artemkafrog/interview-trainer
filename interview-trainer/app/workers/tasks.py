"""Background tasks executed by Celery workers."""

from app.db.session import SessionLocal
from app.services.llm.client import AnthropicClient
from app.services.pipeline import process_submission
from app.services.storage import Storage
from app.workers.celery_app import celery_app


@celery_app.task(name="process_submission", max_retries=2)
def process_submission_task(submission_id: int) -> int:
    """Process an uploaded submission in the background."""
    with SessionLocal() as session:
        return process_submission(
            session, submission_id, AnthropicClient(), Storage()
        )
