"""Security alerts, remediation checklists and notification fan-out (Module G)."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.crypto import get_cipher
from app.db.models import AlertType, Notification, RemediationAction, SecurityAlert, Severity, User
from app.modules.common import now
from app.providers.email.backends import OutgoingEmail
from app.providers.registry import get_mailer

BREACH_ACTIONS = [
    ("change_password", "Change your password on the affected service"),
    ("rotate_reused", "Change the same password anywhere else you reused it"),
    ("enable_mfa", "Turn on multifactor authentication for the affected account"),
    ("revoke_sessions", "Sign out of all sessions on the affected service"),
    ("review_recovery_email", "Check the account's recovery email address"),
    ("review_recovery_phone", "Check the account's recovery phone number"),
    ("check_logins", "Look for suspicious sign-in activity"),
]
REAPPEAR_ACTIONS = [
    ("review_finding", "Review the new page"),
    ("request_removal", "Send a new removal request"),
]


def breach_severity(data_classes: list[str], sensitive: bool) -> Severity:
    dc = {d.lower() for d in data_classes}
    if sensitive or dc & {"passwords", "credit cards", "bank account numbers", "government issued ids",
                          "social security numbers", "passport numbers"}:  # fmt: skip
        return Severity.critical if dc & {"credit cards", "bank account numbers", "passport numbers",
                                          "government issued ids", "social security numbers"} else Severity.high  # fmt: skip
    if dc & {"phone numbers", "physical addresses", "dates of birth", "security questions and answers", "password hints"}:
        return Severity.medium
    if dc & {"email addresses", "usernames", "names"}:
        return Severity.low
    return Severity.informational


def actions_for_breach(data_classes: list[str]) -> list[tuple[str, str]]:
    dc = {d.lower() for d in data_classes}
    if dc & {"passwords", "password hints"}:
        return BREACH_ACTIONS
    return [a for a in BREACH_ACTIONS if a[0] in ("enable_mfa", "review_recovery_email", "check_logins")]


def raise_alert(
    db: Session, owner_id: uuid.UUID, profile_id: uuid.UUID | None, type_: AlertType, severity: Severity,
    title: str, message: str, dedupe_key: str, related: dict | None = None,
    actions: list[tuple[str, str]] | None = None,
) -> SecurityAlert | None:
    """Idempotent: one alert per (owner, dedupe_key). Returns None if it already existed."""
    if db.scalar(select(SecurityAlert.id).where(SecurityAlert.owner_id == owner_id, SecurityAlert.dedupe_key == dedupe_key)):
        return None
    alert = SecurityAlert(owner_id=owner_id, profile_id=profile_id, type=type_, severity=severity, title=title,
                          message=message, dedupe_key=dedupe_key, related=related or {})  # fmt: skip
    try:
        with db.begin_nested():
            db.add(alert)
            db.flush()
    except IntegrityError:
        return None
    for pos, (code, label) in enumerate(actions or []):
        db.add(RemediationAction(alert_id=alert.id, owner_id=owner_id, code=code, title=label, position=pos))
    notify(db, owner_id, title, message, link=f"/app/alerts?alert={alert.id}", severity=severity)
    return alert


def notify(db: Session, owner_id: uuid.UUID, title: str, body: str, link: str | None = None, severity: Severity | None = None) -> None:
    user = db.get(User, owner_id)
    prefs = (user.notification_prefs if user else {}) or {}
    ts = now()
    if prefs.get("in_app", True):
        db.add(Notification(owner_id=owner_id, channel="in_app", title=title, body=body, link=link, created_at=ts, sent_at=ts))
    if user and prefs.get("email", True) and (severity is None or severity in (Severity.medium, Severity.high, Severity.critical)):
        n = Notification(owner_id=owner_id, channel="email", title=title, body=body, link=link, created_at=ts)
        try:
            to = get_cipher().decrypt(user.email_enc, f"users.email:{user.id}")
            get_mailer().send(OutgoingEmail(to=to, subject=f"PrivacyGuard: {title}",
                                            body=f"{body}\n\nOpen PrivacyGuard to review: {link or '/app'}\n"))  # fmt: skip
            n.sent_at = now()
        except Exception as exc:  # noqa: BLE001 - notification failure must not break monitoring
            n.error = type(exc).__name__
        db.add(n)


def alert_out(a: SecurityAlert) -> dict:
    return {
        "id": str(a.id), "type": a.type.value, "severity": a.severity.value, "title": a.title, "message": a.message,
        "status": a.status.value, "related": a.related, "created_at": a.created_at.isoformat(),
        "acknowledged_at": a.acknowledged_at.isoformat() if a.acknowledged_at else None,
        "actions": [{"id": str(x.id), "code": x.code, "title": x.title,
                     "completed_at": x.completed_at.isoformat() if x.completed_at else None} for x in a.actions],
    }  # fmt: skip
