"""Identity profiles and personal identifiers (Module A)."""

from __future__ import annotations

import uuid

import phonenumbers
from email_validator import EmailNotValidError, validate_email
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.crypto import get_cipher
from app.core.deps import get_current_user
from app.core.errors import AppError, Conflict, NotFound
from app.core.ratelimit import get_rate_limiter
from app.db.models import (
    VERIFIABLE_TYPES,
    IdentifierType,
    IdentityProfile,
    PersonalIdentifier,
    User,
    VerificationStatus,
)
from app.db.session import get_db
from app.modules.audit.service import audit
from app.modules.billing.service import enforce
from app.modules.common import mask_value, now
from app.modules.identity.verification import confirm_code, demo_code, issue_code

router = APIRouter(tags=["identity"])


# ───────── schemas ─────────
class ProfileIn(BaseModel):
    label: str = Field(min_length=1, max_length=80)
    relationship_to_owner: str = Field(default="self", max_length=30)
    authority_basis: str | None = Field(default=None, max_length=200)
    country: str | None = Field(default=None, min_length=2, max_length=2)
    region: str | None = Field(default=None, max_length=6)


class ProfilePatch(BaseModel):
    label: str | None = Field(default=None, min_length=1, max_length=80)
    country: str | None = Field(default=None, min_length=2, max_length=2)
    region: str | None = Field(default=None, max_length=6)
    authority_basis: str | None = Field(default=None, max_length=200)


class IdentifierIn(BaseModel):
    profile_id: uuid.UUID
    type: IdentifierType
    value: str = Field(min_length=1, max_length=300)
    label: str | None = Field(default=None, max_length=60)


class IdentifierPatch(BaseModel):
    value: str | None = Field(default=None, min_length=1, max_length=300)
    label: str | None = Field(default=None, max_length=60)
    use_for_discovery: bool | None = None
    use_for_monitoring: bool | None = None


class CodeIn(BaseModel):
    code: str = Field(pattern=r"^\d{6}$")


# ───────── helpers ─────────
CTX = "personal_identifiers.value:{owner}"


def get_profile(db: Session, user: User, profile_id: uuid.UUID) -> IdentityProfile:
    p = db.get(IdentityProfile, profile_id)
    if not p or p.owner_id != user.id or p.deleted_at:
        raise NotFound("Profile not found.")
    return p


def get_identifier(db: Session, user: User, identifier_id: uuid.UUID) -> PersonalIdentifier:
    i = db.get(PersonalIdentifier, identifier_id)
    if not i or i.owner_id != user.id or i.deleted_at:
        raise NotFound("Identifier not found.")
    return i


def decrypt_identifier(i: PersonalIdentifier) -> str:
    return get_cipher().decrypt(i.value_enc, CTX.format(owner=i.owner_id))


def normalise_identifier(kind: IdentifierType, value: str, default_region: str | None) -> str:
    value = value.strip()
    if kind == IdentifierType.email:
        try:
            return validate_email(value, check_deliverability=False).normalized
        except EmailNotValidError as exc:
            raise AppError("Enter a valid email address.", code="invalid_email") from exc
    if kind == IdentifierType.phone:
        try:
            num = phonenumbers.parse(value, (default_region or "US").upper())
        except phonenumbers.NumberParseException as exc:
            raise AppError("Enter a valid phone number with country code.", code="invalid_phone") from exc
        if not phonenumbers.is_valid_number(num):
            raise AppError("Enter a valid phone number with country code.", code="invalid_phone")
        return phonenumbers.format_number(num, phonenumbers.PhoneNumberFormat.E164)
    if kind in (IdentifierType.username, IdentifierType.social_handle):
        return value.lstrip("@")
    if kind == IdentifierType.website and not value.startswith(("http://", "https://")):
        return "https://" + value
    return " ".join(value.split())


def identifier_out(i: PersonalIdentifier, reveal: bool = True) -> dict:
    return {
        "id": str(i.id), "profile_id": str(i.profile_id), "type": i.type.value,
        "value": decrypt_identifier(i) if reveal else None, "display_hint": i.display_hint, "label": i.label,
        "verification_status": i.verification_status.value,
        "verified_at": i.verified_at.isoformat() if i.verified_at else None,
        "use_for_discovery": i.use_for_discovery, "use_for_monitoring": i.use_for_monitoring,
        "created_at": i.created_at.isoformat() if i.created_at else None,
    }  # fmt: skip


def profile_out(p: IdentityProfile, identifiers: list[PersonalIdentifier] | None = None) -> dict:
    out = {
        "id": str(p.id), "label": p.label, "relationship_to_owner": p.relationship_to_owner,
        "authority_basis": p.authority_basis, "country": p.country, "region": p.region, "is_primary": p.is_primary,
        "created_at": p.created_at.isoformat() if p.created_at else None,
    }  # fmt: skip
    if identifiers is not None:
        out["identifiers"] = [identifier_out(i) for i in identifiers]
    return out


def live_identifiers(db: Session, profile_id: uuid.UUID) -> list[PersonalIdentifier]:
    return list(
        db.scalars(
            select(PersonalIdentifier)
            .where(PersonalIdentifier.profile_id == profile_id, PersonalIdentifier.deleted_at.is_(None))
            .order_by(PersonalIdentifier.created_at)
        )
    )


# ───────── profiles ─────────
@router.get("/profiles")
def list_profiles(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    profiles = db.scalars(
        select(IdentityProfile)
        .where(IdentityProfile.owner_id == user.id, IdentityProfile.deleted_at.is_(None))
        .order_by(IdentityProfile.is_primary.desc(), IdentityProfile.created_at)
    ).all()
    return {"data": [profile_out(p, live_identifiers(db, p.id)) for p in profiles]}


@router.post("/profiles", status_code=201)
def create_profile(body: ProfileIn, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    enforce(db, user, "profile")
    if body.relationship_to_owner != "self" and not body.authority_basis:
        raise AppError("Describe your authority to manage this person's data (e.g. parent of a minor).", code="authority_required")
    p = IdentityProfile(owner_id=user.id, **body.model_dump())
    db.add(p)
    db.flush()
    from app.modules.monitoring.service import ensure_default_schedules

    ensure_default_schedules(db, user, p)
    audit(db, "profile.create", user.id, "identity_profile", p.id, request)
    db.commit()
    return {"data": profile_out(p, [])}


@router.get("/profiles/{profile_id}")
def read_profile(profile_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_profile(db, user, profile_id)
    return {"data": profile_out(p, live_identifiers(db, p.id))}


@router.patch("/profiles/{profile_id}")
def update_profile(profile_id: uuid.UUID, body: ProfilePatch, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_profile(db, user, profile_id)
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(p, k, v.upper() if k == "country" and v else v)
    db.commit()
    return {"data": profile_out(p, live_identifiers(db, p.id))}


@router.delete("/profiles/{profile_id}")
def delete_profile(profile_id: uuid.UUID, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Erase a profile: identifiers are crypto-shredded (ciphertext overwritten) and the row soft-deleted.
    Findings and requests cascade when the purge job hard-deletes the profile after the retention window."""
    p = get_profile(db, user, profile_id)
    ts = now()
    for i in live_identifiers(db, p.id):
        i.value_enc, i.display_hint, i.deleted_at = "", "[deleted]", ts
    p.deleted_at = ts
    audit(db, "profile.delete", user.id, "identity_profile", p.id, request)
    db.commit()
    return {"data": {"deleted": True}}


# ───────── identifiers ─────────
@router.post("/identifiers", status_code=201)
def add_identifier(body: IdentifierIn, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_profile(db, user, body.profile_id)
    value = normalise_identifier(body.type, body.value, p.country or user.country)
    cipher = get_cipher()
    fp = cipher.fingerprint(body.type.value, value)
    if db.scalar(
        select(PersonalIdentifier.id).where(
            PersonalIdentifier.profile_id == p.id, PersonalIdentifier.value_fp == fp, PersonalIdentifier.deleted_at.is_(None)
        )
    ):
        raise Conflict("This identifier is already on the profile.", code="duplicate_identifier")
    status = VerificationStatus.unverified if body.type in VERIFIABLE_TYPES else VerificationStatus.self_declared
    i = PersonalIdentifier(
        profile_id=p.id, owner_id=user.id, type=body.type, value_enc=cipher.encrypt(value, CTX.format(owner=user.id)),
        value_fp=fp, display_hint=mask_value(body.type.value, value), label=body.label, verification_status=status,
    )  # fmt: skip
    db.add(i)
    db.flush()
    audit(db, "identifier.add", user.id, "personal_identifier", i.id, request, type=body.type.value)
    db.commit()
    return {"data": identifier_out(i)}


@router.patch("/identifiers/{identifier_id}")
def update_identifier(identifier_id: uuid.UUID, body: IdentifierPatch, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    i = get_identifier(db, user, identifier_id)
    data = body.model_dump(exclude_unset=True)
    if "value" in data:
        p = db.get(IdentityProfile, i.profile_id)
        value = normalise_identifier(i.type, data.pop("value"), p.country or user.country)
        i.value_enc = get_cipher().encrypt(value, CTX.format(owner=user.id))
        i.value_fp = get_cipher().fingerprint(i.type.value, value)
        i.display_hint = mask_value(i.type.value, value)
        if i.type in VERIFIABLE_TYPES:  # a changed email/phone must be verified again
            i.verification_status, i.verified_at = VerificationStatus.unverified, None
    for k, v in data.items():
        setattr(i, k, v)
    db.commit()
    return {"data": identifier_out(i)}


@router.delete("/identifiers/{identifier_id}")
def delete_identifier(identifier_id: uuid.UUID, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    i = get_identifier(db, user, identifier_id)
    i.value_enc, i.display_hint, i.deleted_at = "", "[deleted]", now()
    audit(db, "identifier.delete", user.id, "personal_identifier", i.id, request)
    db.commit()
    return {"data": {"deleted": True}}


@router.post("/identifiers/{identifier_id}/send-code")
def send_identifier_code(identifier_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    i = get_identifier(db, user, identifier_id)
    if i.type not in VERIFIABLE_TYPES:
        raise AppError("Only emails and phone numbers can be verified.", code="not_verifiable")
    if i.verification_status == VerificationStatus.verified:
        return {"data": {"sent": False, "already_verified": True}}
    get_rate_limiter().check(f"idcode:{i.id}", 5, 3600, "Too many codes requested. Try again later.")
    ver = issue_code(db, user, "identifier", "email" if i.type == IdentifierType.email else "sms", decrypt_identifier(i), i)
    i.verification_status = VerificationStatus.pending
    db.commit()
    return {"data": {"sent": True, "channel": "email" if i.type == IdentifierType.email else "sms", **demo_code(ver)}}


@router.post("/identifiers/{identifier_id}/verify")
def verify_identifier(identifier_id: uuid.UUID, body: CodeIn, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    i = get_identifier(db, user, identifier_id)
    confirm_code(db, user, "identifier", body.code, identifier_id=i.id)
    i.verification_status, i.verified_at = VerificationStatus.verified, now()
    if i.type == IdentifierType.email and not user.email_verified_at:
        account_email = get_cipher().decrypt(user.email_enc, f"users.email:{user.id}")
        if account_email.casefold() == decrypt_identifier(i).casefold():
            user.email_verified_at = now()  # verifying the account email as an identifier verifies the account too
    audit(db, "identifier.verified", user.id, "personal_identifier", i.id, request, type=i.type.value)
    db.commit()
    return {"data": identifier_out(i)}
