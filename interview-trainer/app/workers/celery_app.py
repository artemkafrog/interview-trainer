"""Celery application and background tasks."""

from celery import Celery

from app.core.config import get_settings

celery_app = Celery(
    "interview_trainer",
    broker=get_settings().redis_url,
    backend=get_settings().redis_url,
)
celery_app.conf.task_acks_late = True
celery_app.autodiscover_tasks(["app.workers"], related_name="tasks")
