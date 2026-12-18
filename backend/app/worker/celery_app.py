"""Celery application and beat schedule. Run with:
    celery -A app.worker.celery_app worker -l info
    celery -A app.worker.celery_app beat -l info
"""

from __future__ import annotations

from celery import Celery

from app.core.config import get_settings

settings = get_settings()
broker = settings.redis_url or "memory://"

celery = Celery("privacyguard", broker=broker, backend=None, include=["app.worker.tasks"])
celery.conf.update(
    task_acks_late=True,  # with idempotent tasks: a crashed worker's task is retried, not lost
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    task_default_retry_delay=60,
    task_time_limit=900,
    timezone="UTC",
    beat_schedule={
        "dispatch-due-monitoring": {"task": "monitoring.dispatch_due", "schedule": 300.0},
        "sweep-deadlines": {"task": "removal.sweep_deadlines", "schedule": 3600.0},
        "purge-deleted-accounts": {"task": "account.purge", "schedule": 86400.0},
        "expire-sessions": {"task": "auth.expire_sessions", "schedule": 86400.0},
    },
)
