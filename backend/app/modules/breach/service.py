"""Breach monitoring (Module F). Plaintext passwords are never received, stored or displayed (FR-BR-3)."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.crypto import get_cipher
from app.core.errors import AppError
from app.db.models import (
    AlertType,
    BreachEvent,
    BreachFinding,
    IdentifierType,
    IdentityProfile,
    PersonalIdentifier,
    VerificationStatus,
)
from app.modules.alerts.service import actions_for_breach, breach_severity, raise_alert
from app.modules.common import now
from app.providers.breach.base import BreachRecord
from app.providers.registry import get_breach_provider


def upsert_breach_event(db: Session, rec: BreachRecord) -> BreachEvent:
    ev = db.scalar(select(BreachEvent).where(BreachEvent.provider_code == rec.provider_code, BreachEvent.provider_ref == rec.provider_ref))
    if ev is None:
        ev = BreachEvent(provider_code=rec.provider_code, provider_ref=rec.provider_ref, title=rec.title)
        try:
            with db.begin_nested():
                db.add(ev)
                db.flush()
        except IntegrityError:  # concurrent worker created it
            ev = db.scalar(select(BreachEvent).where(BreachEvent.provider_code == rec.provider_code,
                                                     BreachEvent.provider_ref == rec.provider_ref))  # fmt: skip
    ev.title, ev.domain, ev.breach_date, ev.added_date = rec.title, rec.domain, rec.breach_date, rec.added_date
    ev.pwn_count, ev.data_classes, ev.description = rec.pwn_count, rec.data_classes, rec.description
    ev.is_verified, ev.is_sensitive, ev.is_demo = rec.is_verified, rec.is_sensitive, rec.is_demo
    return ev


def check_profile(db: Session, profile: IdentityProfile) -> dict:
    """Check every verified, monitored email on a profile. Idempotent: findings/alerts are unique."""
    provider = get_breach_provider()
    if provider is None:
        raise AppError("No breach intelligence provider is configured.", code="no_provider")
    cipher = get_cipher()
    emails = db.scalars(select(PersonalIdentifier).where(
        PersonalIdentifier.profile_id == profile.id, PersonalIdentifier.type == IdentifierType.email,
        PersonalIdentifier.verification_status == VerificationStatus.verified,
        PersonalIdentifier.use_for_monitoring.is_(True), PersonalIdentifier.deleted_at.is_(None))).all()  # fmt: skip
    new_findings = 0
    for ident in emails:
        email = cipher.decrypt(ident.value_enc, f"personal_identifiers.value:{ident.owner_id}")
        for rec in provider.breaches_for_email(email):
            ev = upsert_breach_event(db, rec)
            exists = db.scalar(select(BreachFinding.id).where(BreachFinding.identifier_id == ident.id,
                                                              BreachFinding.breach_event_id == ev.id))  # fmt: skip
            if exists:
                continue
            sev = breach_severity(ev.data_classes, ev.is_sensitive)
            bf = BreachFinding(owner_id=profile.owner_id, profile_id=profile.id, identifier_id=ident.id,
                               breach_event_id=ev.id, severity=sev, first_detected_at=now())  # fmt: skip
            db.add(bf)
            db.flush()
            new_findings += 1
            pw = any(d.lower() == "passwords" for d in ev.data_classes)
            raise_alert(
                db, profile.owner_id, profile.id, AlertType.breach, sev,
                f"Your email was found in the {ev.title} breach",
                f"Your email address {ident.display_hint} was found in a known data breach ({ev.title}"
                f"{', ' + ev.breach_date.strftime('%B %Y') if ev.breach_date else ''}). Exposed data: "
                f"{', '.join(ev.data_classes) or 'unknown'}. "
                + ("Change your password on that service immediately, and anywhere you reused it." if pw
                   else "Review the affected service and stay alert for phishing."),
                dedupe_key=f"breach:{ident.id}:{ev.id}", related={"breach_finding_id": str(bf.id)},
                actions=actions_for_breach(ev.data_classes),
            )  # fmt: skip
    db.commit()
    return {"emails_checked": len(emails), "new_findings": new_findings}


def breach_out(bf: BreachFinding, ident: PersonalIdentifier | None) -> dict:
    ev = bf.breach
    return {
        "id": str(bf.id), "severity": bf.severity.value, "first_detected_at": bf.first_detected_at.isoformat(),
        "identifier": ident.display_hint if ident else None, "identifier_id": str(bf.identifier_id),
        "breach": {
            "name": ev.provider_ref, "title": ev.title, "domain": ev.domain,
            "breach_date": ev.breach_date.isoformat() if ev.breach_date else None, "pwn_count": ev.pwn_count,
            "data_classes": ev.data_classes, "description": ev.description, "is_verified": ev.is_verified,
            "is_sensitive": ev.is_sensitive, "is_demo": ev.is_demo, "provider": ev.provider_code,
        },
    }  # fmt: skip


def check_now(db: Session, owner_id: uuid.UUID, profile: IdentityProfile) -> dict:
    return check_profile(db, profile)
