"""Overview dashboard metrics (FR-DASH-1)."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.db.models import (
    AlertStatus,
    BreachFinding,
    ExposureFinding,
    FindingStatus,
    IdentifierType,
    PersonalIdentifier,
    RemovalRequest,
    RequestStatus,
    ScanJob,
    SecurityAlert,
    User,
    VerificationStatus,
)
from app.db.session import get_db

router = APIRouter(tags=["dashboard"])
S = RequestStatus


@router.get("/dashboard/overview")
def overview(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    def count(stmt):
        return db.scalar(select(func.count()).select_from(stmt.subquery())) or 0

    f = select(ExposureFinding.id).where(ExposureFinding.owner_id == user.id)
    total = count(f.where(ExposureFinding.status != FindingStatus.rejected))
    confirmed = count(f.where(ExposureFinding.status.in_([FindingStatus.confirmed, FindingStatus.removal_requested,
                                                          FindingStatus.modified, FindingStatus.reappeared])))  # fmt: skip
    removed = count(f.where(ExposureFinding.status == FindingStatus.removed))
    to_review = count(f.where(ExposureFinding.status == FindingStatus.new))
    r = select(RemovalRequest.id).where(RemovalRequest.owner_id == user.id)
    pending = count(r.where(RemovalRequest.status.in_([S.draft, S.awaiting_approval, S.ready_to_submit, S.submitted, S.delivered,
                                                       S.acknowledged, S.verification_required, S.under_review, S.approved,
                                                       S.partially_fulfilled, S.no_response, S.escalation_required])))  # fmt: skip
    rejected = count(r.where(RemovalRequest.status == S.rejected))
    verified = count(r.where(RemovalRequest.status == S.removal_verified))
    alerts = count(select(SecurityAlert.id).where(SecurityAlert.owner_id == user.id, SecurityAlert.status == AlertStatus.active))
    breaches = count(select(BreachFinding.id).where(BreachFinding.owner_id == user.id))
    by_cat = db.execute(select(ExposureFinding.category, func.count()).where(
        ExposureFinding.owner_id == user.id, ExposureFinding.status != FindingStatus.rejected).group_by(ExposureFinding.category)).all()  # fmt: skip
    unverified_emails = count(select(PersonalIdentifier.id).where(
        PersonalIdentifier.owner_id == user.id, PersonalIdentifier.deleted_at.is_(None),
        PersonalIdentifier.type.in_([IdentifierType.email, IdentifierType.phone]),
        PersonalIdentifier.verification_status != VerificationStatus.verified))  # fmt: skip
    has_name = count(select(PersonalIdentifier.id).where(PersonalIdentifier.owner_id == user.id, PersonalIdentifier.deleted_at.is_(None),
                                                         PersonalIdentifier.type == IdentifierType.full_name))  # fmt: skip
    last_scan = db.scalar(select(ScanJob).where(ScanJob.owner_id == user.id).order_by(ScanJob.created_at.desc()))

    recs = []
    if not user.email_verified_at or unverified_emails:
        recs.append({"code": "verify", "title": "Verify your email and phone", "href": "/app/identity",
                     "why": "Verified details unlock full results, removal requests and breach monitoring."})  # fmt: skip
    if not has_name:
        recs.append({"code": "add_name", "title": "Add your full name", "href": "/app/identity",
                     "why": "We need your name to find pages that mention you."})  # fmt: skip
    if not last_scan:
        recs.append({"code": "scan", "title": "Run your first scan", "href": "/app/footprint", "why": "Find where your data appears."})
    if to_review:
        recs.append({"code": "review", "title": f"Review {to_review} new finding(s)", "href": "/app/footprint?status=new",
                     "why": "Confirm what's about you, so you can request removal."})  # fmt: skip
    if alerts:
        recs.append({"code": "alerts", "title": f"Handle {alerts} active alert(s)", "href": "/app/alerts", "why": "Secure affected accounts."})
    if not user.mfa_enabled:
        recs.append({"code": "mfa", "title": "Turn on two-step sign-in", "href": "/app/security", "why": "Protect your PrivacyGuard account."})

    actionable = confirmed + removed
    progress = round(100 * removed / actionable) if actionable else 0
    return {"data": {
        "total_exposures": total, "confirmed_exposures": confirmed, "to_review": to_review,
        "pending_requests": pending, "removed_records": removed, "verified_removals": verified,
        "rejected_requests": rejected, "active_alerts": alerts, "breaches": breaches,
        "by_category": {c.value: n for c, n in by_cat}, "protection_progress": progress,
        "recommendations": recs[:5],
        "last_scan": {"id": str(last_scan.id), "status": last_scan.status.value, "created_at": last_scan.created_at.isoformat(),
                      "findings_new": last_scan.findings_new} if last_scan else None,
    }}  # fmt: skip


@router.get("/activity")
def activity(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from app.db.models import RemovalRequestEvent

    events = db.scalars(select(RemovalRequestEvent).where(RemovalRequestEvent.owner_id == user.id)
                        .order_by(RemovalRequestEvent.created_at.desc()).limit(10)).all()  # fmt: skip
    scans = db.scalars(select(ScanJob).where(ScanJob.owner_id == user.id).order_by(ScanJob.created_at.desc()).limit(5)).all()
    items = [{"type": "request", "text": e.note or (e.to_status or e.event_type).replace("_", " "), "at": e.created_at.isoformat(),
              "href": f"/app/requests/{e.request_id}"} for e in events]  # fmt: skip
    items += [{"type": "scan", "text": f"{s.trigger.title()} scan {s.status.value}: {s.findings_new} new finding(s)",
               "at": s.created_at.isoformat(), "href": "/app/footprint"} for s in scans]  # fmt: skip
    items.sort(key=lambda x: x["at"], reverse=True)
    return {"data": items[:12]}
