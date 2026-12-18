from __future__ import annotations

import uuid
from datetime import timedelta

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.core.errors import AppError, NotFound
from app.core.ratelimit import get_rate_limiter
from app.db.models import MonitoringSchedule, ScheduleKind, User
from app.db.session import get_db
from app.modules.billing.service import entitlements
from app.modules.common import now
from app.modules.identity.router import get_profile
from app.modules.monitoring.service import recheck_profile, run_schedule

router = APIRouter(prefix="/monitoring", tags=["monitoring"])


class ScheduleUpdate(BaseModel):
    schedule_id: uuid.UUID
    interval_hours: int | None = Field(default=None, ge=1, le=24 * 90)
    enabled: bool | None = None


class RunIn(BaseModel):
    profile_id: uuid.UUID
    kind: ScheduleKind


def _out(s: MonitoringSchedule) -> dict:
    return {"id": str(s.id), "profile_id": str(s.profile_id), "kind": s.kind.value, "interval_hours": s.interval_hours,
            "enabled": s.enabled, "next_run_at": s.next_run_at.isoformat(),
            "last_run_at": s.last_run_at.isoformat() if s.last_run_at else None, "last_result": s.last_result}  # fmt: skip


@router.get("")
def list_schedules(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(MonitoringSchedule).where(MonitoringSchedule.owner_id == user.id).order_by(MonitoringSchedule.kind)).all()
    return {"data": [_out(s) for s in rows], "meta": {"min_interval_hours": entitlements(db, user)["min_monitor_hours"]}}


@router.post("")
def update_schedule(body: ScheduleUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    s = db.get(MonitoringSchedule, body.schedule_id)
    if not s or s.owner_id != user.id:
        raise NotFound("Schedule not found.")
    if body.interval_hours is not None:
        minimum = entitlements(db, user)["min_monitor_hours"] if s.kind == ScheduleKind.rescan else 24
        if body.interval_hours < minimum:
            raise AppError(f"Your plan allows this check at most every {minimum} hours.", code="plan_limit",
                           details={"min_interval_hours": minimum})  # fmt: skip
        s.interval_hours = body.interval_hours
        s.next_run_at = min(s.next_run_at, now() + timedelta(hours=body.interval_hours))
    if body.enabled is not None:
        s.enabled = body.enabled
    db.commit()
    return {"data": _out(s)}


@router.post("/run")
def run_now(body: RunIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    profile = get_profile(db, user, body.profile_id)
    get_rate_limiter().check(f"monitor-run:{user.id}:{body.kind.value}", 6, 3600)
    if body.kind == ScheduleKind.url_recheck:
        return {"data": recheck_profile(db, profile)}
    s = db.scalar(select(MonitoringSchedule).where(MonitoringSchedule.profile_id == profile.id, MonitoringSchedule.kind == body.kind))
    if not s:
        raise NotFound("Schedule not found.")
    return {"data": run_schedule(db, s)}
