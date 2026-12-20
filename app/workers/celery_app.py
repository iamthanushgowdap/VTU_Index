"""Celery application configuration and beat schedule."""

from celery import Celery
from app.core.config import get_settings

settings = get_settings()

celery_app = Celery(
    "vtu_academic_search",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
    include=["app.workers.tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    beat_schedule={
        "scheduled-source-scans": {
            "task": "app.workers.tasks.schedule_enabled_sources",
            "schedule": 60 * 60 * 6,  # every 6 hours; per-source frequency respected inside task
        },
        "scheduled-url-verification": {
            "task": "app.workers.tasks.verify_resources_batch",
            "schedule": 60 * 60 * 12,  # every 12 hours
            "kwargs": {"limit": 100},
        },
    },
)
