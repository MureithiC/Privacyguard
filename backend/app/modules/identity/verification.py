"""One-time verification codes for account emails and identifiers (FR-ID-4)."""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.security import hash_code, new_code
from app.db.models import IdentifierVerification, PersonalIdentifier, User
from app.modules.common import now
from app.providers.email.backends import OutgoingEmail
from app.providers.registry import get_mailer, get_sms

CODE_TTL = timedelta(minutes=15)
MAX_ATTEMPTS = 5


def issue_code(
    db: Session,
    user: User,
    purpose: str,
    channel: str,
    destination: str,
    identifier: PersonalIdentifier | None = None,
) -> IdentifierVerification:
    # Invalidate older outstanding codes for the same target.
    q = update(IdentifierVerification).where(
        IdentifierVerification.user_id == user.id,
        IdentifierVerification.purpose == purpose,
        IdentifierVerification.consumed_at.is_(None),
    )
    if identifier is not None and purpose == "identifier":
        q = q.where(IdentifierVerification.identifier_id == identifier.id)
    db.execute(q.values(consumed_at=now()))

    code = new_code()
    ver = IdentifierVerification(
        user_id=user.id, identifier_id=identifier.id if identifier else None, purpose=purpose, channel=channel,
        code_hash="", created_at=now(), expires_at=now() + CODE_TTL,
    )  # fmt: skip
    db.add(ver)
    db.flush()
    ver.code_hash = hash_code(code, str(ver.id))
    ver.demo_code = code  # transient attribute, never stored; only returned when DEMO_SHOW_CODES is on
    text = f"Your PrivacyGuard verification code is {code}. It expires in 15 minutes. If you didn't ask for it, ignore this message."
    if channel == "email":
        get_mailer().send(OutgoingEmail(to=destination, subject="Your PrivacyGuard verification code", body=text))
    else:
        get_sms().send(destination, text)
    return ver


def confirm_code(
    db: Session, user: User, purpose: str, code: str, identifier_id=None
) -> IdentifierVerification:
    q = select(IdentifierVerification).where(
        IdentifierVerification.user_id == user.id,
        IdentifierVerification.purpose == purpose,
        IdentifierVerification.consumed_at.is_(None),
        IdentifierVerification.expires_at > now(),
    )
    if identifier_id is not None:
        q = q.where(IdentifierVerification.identifier_id == identifier_id)
    ver = db.scalar(q.order_by(IdentifierVerification.created_at.desc()))
    if not ver:
        raise AppError("No active code. Request a new one.", code="code_expired")
    if ver.attempts >= MAX_ATTEMPTS:
        ver.consumed_at = now()
        db.commit()
        raise AppError("Too many attempts. Request a new code.", code="code_locked")
    if hash_code(code, str(ver.id)) != ver.code_hash:
        ver.attempts += 1
        db.commit()
        raise AppError("That code is incorrect.", code="code_invalid", details={"attempts_left": MAX_ATTEMPTS - ver.attempts})
    ver.consumed_at = now()
    return ver


def demo_code(ver: IdentifierVerification) -> dict:
    """Response fields for public demos without an email service (DEMO_SHOW_CODES; refused in production)."""
    from app.core.config import get_settings

    return {"demo_code": getattr(ver, "demo_code", None)} if get_settings().demo_show_codes else {}
