"""Background tasks. Each opens its own DB session and is safe to retry (idempotent)."""

from __future__ import annotations

import logging
import uuid
from contextlib import contextmanager

from sqlalchemy import delete

from app.db.models import IdentifierVerification, MonitoringSchedule, ScanJob, Session
from app.db.session import get_sessionmaker
from app.modules.common import now
from app.worker.celery_app import celery

logger = logging.getLogger("privacyguard.worker")


@contextmanager
def db_session():
    db = get_sessionmaker()()
    try:
        yield db
    finally:
        db.close()


def run_scan_job(job_id: str) -> None:
    from app.modules.discovery.service import run_scan

    with db_session() as db:
        job = db.get(ScanJob, uuid.UUID(job_id))
        if job and job.status.value == "queued":
            run_scan(db, job)


def run_schedule_job(schedule_id: str) -> None:
    from app.modules.monitoring.service import run_schedule

    with db_session() as db:
        s = db.get(MonitoringSchedule, uuid.UUID(schedule_id))
        if s and s.enabled and s.next_run_at <= now():
            run_schedule(db, s)


@celery.task(name="discovery.run_scan", bind=True, max_retries=3)
def task_run_scan(self, job_id: str):
    run_scan_job(job_id)


@celery.task(name="monitoring.run_schedule", bind=True, max_retries=3)
def task_run_schedule(self, schedule_id: str):
    run_schedule_job(schedule_id)


@celery.task(name="monitoring.dispatch_due")
def task_dispatch_due():
    from app.modules.monitoring.service import due_schedules

    with db_session() as db:
        for s in due_schedules(db):
            task_run_schedule.delay(str(s.id))


@celery.task(name="removal.sweep_deadlines")
def task_sweep_deadlines():
    from app.modules.monitoring.service import sweep_deadlines

    with db_session() as db:
        return sweep_deadlines(db)


@celery.task(name="account.purge")
def task_purge():
    from app.modules.settings.router import purge_deleted_accounts

    with db_session() as db:
        return purge_deleted_accounts(db)


@celery.task(name="auth.expire_sessions")
def task_expire_sessions():
    with db_session() as db:
        db.execute(delete(Session).where(Session.expires_at < now()))
        db.execute(delete(IdentifierVerification).where(IdentifierVerification.expires_at < now()))
        db.commit()
