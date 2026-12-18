"""Account settings, data export (portability) and account deletion (FR-SET, FR-AUTH-7)."""

from __future__ import annotations

from datetime import timedelta
from zoneinfo import available_timezones

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import delete as sql_delete
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.deps import CSRF_COOKIE, SESSION_COOKIE, get_current_user
from app.core.errors import AppError, Unauthorized
from app.core.security import verify_password
from app.db.models import (
    ConsentRecord,
    ExposureFinding,
    IdentityProfile,
    PersonalIdentifier,
    RemovalRequest,
    SecurityAlert,
    User,
)
from app.db.models import Session as UserSession
from app.db.session import get_db
from app.modules.audit.service import audit
from app.modules.auth.router import me_out
from app.modules.common import now

router = APIRouter(tags=["settings"])
RETENTION_DAYS = 30
LOCALES = {"en"}  # extend as translations are added


class SettingsPatch(BaseModel):
    display_name: str | None = Field(default=None, max_length=120)
    country: str | None = Field(default=None, min_length=2, max_length=2)
    region: str | None = Field(default=None, max_length=6)
    locale: str | None = None
    timezone: str | None = None
    notification_prefs: dict[str, bool] | None = None

    @field_validator("timezone")
    @classmethod
    def _tz(cls, v):
        if v is not None and v not in available_timezones():
            raise ValueError("Unknown time zone")
        return v

    @field_validator("locale")
    @classmethod
    def _locale(cls, v):
        if v is not None and v not in LOCALES:
            raise ValueError("Unsupported language")
        return v


class DeleteIn(BaseModel):
    password: str = Field(max_length=256)
    confirm: str = Field(description='Type "DELETE" to confirm')


@router.get("/settings")
def get_settings_(user: User = Depends(get_current_user)):
    return {"data": me_out(user).model_dump()}


@router.patch("/settings")
def patch_settings(body: SettingsPatch, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    data = body.model_dump(exclude_unset=True)
    if "notification_prefs" in data:
        allowed = {"email", "in_app", "push"}
        data["notification_prefs"] = {**user.notification_prefs, **{k: v for k, v in data["notification_prefs"].items() if k in allowed}}
    if data.get("country"):
        data["country"] = data["country"].upper()
    for k, v in data.items():
        setattr(user, k, v)
    db.commit()
    return {"data": me_out(user).model_dump()}


@router.get("/settings/export")
def export_data(request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Everything we hold about the user, decrypted, as JSON (right of access / portability)."""
    from app.modules.breach.router import list_breaches
    from app.modules.identity.router import identifier_out, profile_out
    from app.modules.removal.service import request_out

    profiles = db.scalars(select(IdentityProfile).where(IdentityProfile.owner_id == user.id, IdentityProfile.deleted_at.is_(None))).all()
    out = {
        "exported_at": now().isoformat(),
        "account": me_out(user).model_dump(),
        "profiles": [
            profile_out(p) | {"identifiers": [identifier_out(i) for i in db.scalars(select(PersonalIdentifier).where(
                PersonalIdentifier.profile_id == p.id, PersonalIdentifier.deleted_at.is_(None)))]} for p in profiles
        ],
        "findings": [{"url": f.source_url, "title": f.title, "category": f.category.value, "status": f.status.value,
                      "confidence": f.confidence, "first_seen_at": f.first_seen_at.isoformat()}
                     for f in db.scalars(select(ExposureFinding).where(ExposureFinding.owner_id == user.id))],
        "removal_requests": [request_out(db, r, with_events=True) for r in
                             db.scalars(select(RemovalRequest).where(RemovalRequest.owner_id == user.id))],
        "breaches": list_breaches(None, 1, 100, user, db)["data"],
        "alerts": [{"title": a.title, "severity": a.severity.value, "status": a.status.value, "created_at": a.created_at.isoformat()}
                   for a in db.scalars(select(SecurityAlert).where(SecurityAlert.owner_id == user.id))],
        "consents": [{"purpose": c.purpose.value, "granted": c.granted, "version": c.document_version,
                      "created_at": c.created_at.isoformat()} for c in db.scalars(select(ConsentRecord).where(ConsentRecord.user_id == user.id))],
    }  # fmt: skip
    audit(db, "account.export", user.id, "user", user.id, request)
    db.commit()
    return {"data": out}


@router.delete("/account")
def delete_account(body: DeleteIn, request: Request, response: Response, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if body.confirm != "DELETE":
        raise AppError('Type "DELETE" to confirm.', code="confirmation_required")
    if not verify_password(user.password_hash, body.password):
        raise Unauthorized("Password is incorrect.", code="invalid_credentials")
    ts = now()
    # Crypto-shred identity data immediately; the row-level purge runs after the retention window.
    db.execute(update(PersonalIdentifier).where(PersonalIdentifier.owner_id == user.id)
               .values(value_enc="", display_hint="[deleted]", deleted_at=ts))  # fmt: skip
    db.execute(update(IdentityProfile).where(IdentityProfile.owner_id == user.id).values(deleted_at=ts))
    db.execute(update(UserSession).where(UserSession.user_id == user.id).values(revoked_at=ts))
    user.deleted_at, user.purge_after = ts, ts + timedelta(days=RETENTION_DAYS)
    user.mfa_secret_enc, user.mfa_enabled = None, False
    audit(db, "account.delete", user.id, "user", user.id, request)
    db.commit()
    response.delete_cookie(SESSION_COOKIE, path="/")
    response.delete_cookie(CSRF_COOKIE, path="/")
    return {"data": {"deleted": True, "purge_after": user.purge_after.isoformat()}}


def purge_deleted_accounts(db: Session) -> int:
    """Hard-delete accounts past their retention window. Database ON DELETE CASCADE removes user-owned rows."""
    ids = db.scalars(select(User.id).where(User.purge_after.is_not(None), User.purge_after <= now())).all()
    if ids:
        db.execute(sql_delete(User).where(User.id.in_(ids)))
    db.commit()
    return len(ids)
