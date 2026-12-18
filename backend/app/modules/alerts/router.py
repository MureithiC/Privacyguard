from __future__ import annotations

import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select, update
from sqlalchemy.orm import Session, selectinload

from app.core.deps import get_current_user
from app.core.errors import NotFound
from app.db.models import AlertStatus, Notification, RemediationAction, SecurityAlert, Severity, User
from app.db.session import get_db
from app.modules.alerts.service import alert_out
from app.modules.common import now, paginate

router = APIRouter(tags=["alerts"])


@router.get("/alerts")
def list_alerts(
    status: AlertStatus | None = None,
    severity: Severity | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = select(SecurityAlert).options(selectinload(SecurityAlert.actions)).where(SecurityAlert.owner_id == user.id)
    if status:
        q = q.where(SecurityAlert.status == status)
    if severity:
        q = q.where(SecurityAlert.severity == severity)
    rows, meta = paginate(db, q.order_by(SecurityAlert.created_at.desc()), page, page_size)
    return {"data": [alert_out(a) for a in rows], "meta": meta.model_dump()}


def _alert(db: Session, user: User, alert_id: uuid.UUID) -> SecurityAlert:
    a = db.get(SecurityAlert, alert_id)
    if not a or a.owner_id != user.id:
        raise NotFound("Alert not found.")
    return a


@router.post("/alerts/{alert_id}/acknowledge")
def acknowledge(alert_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    a = _alert(db, user, alert_id)
    if a.status == AlertStatus.active:
        a.status, a.acknowledged_at = AlertStatus.acknowledged, now()
    db.commit()
    return {"data": alert_out(a)}


@router.post("/alerts/{alert_id}/actions/{action_id}")
def toggle_action(
    alert_id: uuid.UUID, action_id: uuid.UUID, done: bool = True,
    user: User = Depends(get_current_user), db: Session = Depends(get_db),
):  # fmt: skip
    a = _alert(db, user, alert_id)
    act = db.get(RemediationAction, action_id)
    if not act or act.alert_id != a.id:
        raise NotFound("Action not found.")
    act.completed_at = now() if done else None
    db.flush()
    if a.actions and all(x.completed_at for x in a.actions):
        a.status = AlertStatus.resolved
        a.acknowledged_at = a.acknowledged_at or now()
    elif a.status == AlertStatus.resolved:
        a.status = AlertStatus.acknowledged
    db.commit()
    db.refresh(a)
    return {"data": alert_out(a)}


@router.get("/notifications")
def list_notifications(
    unread: bool = False, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    q = select(Notification).where(Notification.owner_id == user.id, Notification.channel == "in_app")
    if unread:
        q = q.where(Notification.read_at.is_(None))
    rows = db.scalars(q.order_by(Notification.created_at.desc()).limit(50)).all()
    return {"data": [{"id": str(n.id), "title": n.title, "body": n.body, "link": n.link, "created_at": n.created_at.isoformat(),
                      "read": n.read_at is not None} for n in rows]}  # fmt: skip


@router.post("/notifications/read")
def mark_read(scope: Literal["all"] = "all", user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.execute(update(Notification).where(Notification.owner_id == user.id, Notification.read_at.is_(None)).values(read_at=now()))
    db.commit()
    return {"data": {"ok": True}}
