"""Authentication: register, login (+MFA), logout, account email verification, MFA, password change."""

from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select, update
from sqlalchemy.orm import Session as DbSession

from app.core.config import get_settings
from app.core.crypto import get_cipher
from app.core.deps import CSRF_COOKIE, SESSION_COOKIE, AuthContext, client_ip, get_auth, get_current_user
from app.core.errors import AppError, Conflict, Unauthorized
from app.core.ratelimit import get_rate_limiter
from app.core.security import (
    burn_password_check,
    hash_password,
    hash_token,
    ip_hmac,
    needs_rehash,
    new_token,
    new_totp_secret,
    password_problems,
    totp_uri,
    verify_password,
    verify_totp,
)
from app.db.models import (
    ConsentPurpose,
    ConsentRecord,
    IdentifierType,
    IdentityProfile,
    PersonalIdentifier,
    Session,
    User,
    VerificationStatus,
)
from app.db.session import get_db
from app.modules.audit.service import audit
from app.modules.common import mask_email, now
from app.modules.identity.verification import confirm_code, demo_code, issue_code

router = APIRouter(prefix="/auth", tags=["auth"])

TERMS_VERSION = "2026-12-01"


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=256)
    display_name: str | None = Field(default=None, max_length=120)
    full_name: str | None = Field(default=None, max_length=200)
    country: str | None = Field(default=None, min_length=2, max_length=2)
    region: str | None = Field(default=None, max_length=6)
    accept_terms: bool


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(max_length=256)
    otp: str | None = Field(default=None, max_length=10)


class CodeIn(BaseModel):
    code: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")


class PasswordChangeIn(BaseModel):
    current_password: str = Field(max_length=256)
    new_password: str = Field(max_length=256)


class MfaDisableIn(BaseModel):
    password: str = Field(max_length=256)
    code: str = Field(max_length=10)


class MeOut(BaseModel):
    id: str
    email: str
    email_verified: bool
    display_name: str | None
    country: str | None
    region: str | None
    locale: str
    timezone: str
    mfa_enabled: bool
    plan_code: str
    role: str
    notification_prefs: dict


def me_out(user: User) -> MeOut:
    email = get_cipher().decrypt(user.email_enc, f"users.email:{user.id}")
    return MeOut(
        id=str(user.id), email=email, email_verified=user.email_verified_at is not None,
        display_name=user.display_name, country=user.country, region=user.region, locale=user.locale,
        timezone=user.timezone, mfa_enabled=user.mfa_enabled, plan_code=user.plan_code, role=user.role,
        notification_prefs=user.notification_prefs,
    )  # fmt: skip


def _start_session(db: DbSession, user: User, request: Request, response: Response) -> dict:
    s = get_settings()
    token, csrf = new_token(), new_token()
    ts = now()
    db.add(
        Session(
            user_id=user.id, token_hash=hash_token(token), csrf_token=csrf, created_at=ts, last_seen_at=ts,
            expires_at=ts + timedelta(days=s.session_ttl_days),
            user_agent=(request.headers.get("user-agent") or "")[:255], ip_hmac=ip_hmac(client_ip(request)),
        )
    )  # fmt: skip
    max_age = s.session_ttl_days * 86400
    common = {"secure": s.cookie_secure, "samesite": "lax", "domain": s.cookie_domain, "path": "/", "max_age": max_age}
    response.set_cookie(SESSION_COOKIE, token, httponly=True, **common)
    response.set_cookie(CSRF_COOKIE, csrf, httponly=False, **common)
    return {"csrf_token": csrf}


@router.post("/register", status_code=201)
def register(body: RegisterIn, request: Request, response: Response, db: DbSession = Depends(get_db)):
    get_rate_limiter().check(f"register:{ip_hmac(client_ip(request))}", 10, 3600)
    if not body.accept_terms:
        raise AppError("You must accept the Terms and Privacy Policy.", code="terms_required")
    if problems := password_problems(body.password, body.email):
        raise AppError(problems[0], code="weak_password", details={"problems": problems})
    cipher = get_cipher()
    email = body.email.strip()
    fp = cipher.fingerprint("account_email", email)
    if db.scalar(select(User.id).where(User.email_fp == fp)):
        # Enumeration trade-off: registration must say so; protected by rate limiting.
        raise Conflict("An account with this email already exists. Try signing in.", code="email_taken")
    user = User(
        email_fp=fp, email_enc="pending", password_hash=hash_password(body.password), display_name=body.display_name,
        country=body.country.upper() if body.country else None, region=body.region,
    )  # fmt: skip
    db.add(user)
    db.flush()
    user.email_enc = cipher.encrypt(email, f"users.email:{user.id}")
    ts = now()
    for purpose in (ConsentPurpose.terms, ConsentPurpose.privacy_policy):
        db.add(ConsentRecord(user_id=user.id, purpose=purpose, granted=True, document_version=TERMS_VERSION, created_at=ts))

    # Primary identity profile seeded with the account email (and name if given).
    profile = IdentityProfile(owner_id=user.id, label="Me", is_primary=True, country=user.country, region=user.region)
    db.add(profile)
    db.flush()
    ident = PersonalIdentifier(
        profile_id=profile.id, owner_id=user.id, type=IdentifierType.email, value_enc="",
        value_fp=cipher.fingerprint("email", email), display_hint=mask_email(email),
        verification_status=VerificationStatus.pending, label="Account email",
    )  # fmt: skip
    db.add(ident)
    db.flush()
    ident.value_enc = cipher.encrypt(email, f"personal_identifiers.value:{user.id}")
    if body.full_name:
        name_id = PersonalIdentifier(
            profile_id=profile.id, owner_id=user.id, type=IdentifierType.full_name, value_enc="",
            value_fp=cipher.fingerprint("full_name", body.full_name), display_hint=body.full_name[:80],
            verification_status=VerificationStatus.self_declared,
        )  # fmt: skip
        db.add(name_id)
        db.flush()
        name_id.value_enc = cipher.encrypt(body.full_name, f"personal_identifiers.value:{user.id}")

    from app.modules.monitoring.service import ensure_default_schedules

    ensure_default_schedules(db, user, profile)
    ver = issue_code(db, user, purpose="account_email", channel="email", destination=email, identifier=ident)
    audit(db, "auth.register", user.id, "user", user.id, request)
    out = _start_session(db, user, request, response)
    db.commit()
    return {"data": {"user": me_out(user), **out, **demo_code(ver)}}


@router.post("/login")
def login(body: LoginIn, request: Request, response: Response, db: DbSession = Depends(get_db)):
    s = get_settings()
    rl = get_rate_limiter()
    ipk = ip_hmac(client_ip(request))
    rl.check(f"login-ip:{ipk}", s.login_attempts_per_15m * 3, 900, "Too many sign-in attempts. Try again later.")
    fp = get_cipher().fingerprint("account_email", body.email.strip())
    rl.check(f"login-acct:{fp}", s.login_attempts_per_15m, 900, "Too many sign-in attempts. Try again later.")
    user = db.scalar(select(User).where(User.email_fp == fp, User.deleted_at.is_(None)))
    generic = Unauthorized("Invalid email or password.", code="invalid_credentials")
    if not user:
        burn_password_check()
        raise generic
    if user.locked_until and user.locked_until > now():
        burn_password_check()
        raise generic
    if not verify_password(user.password_hash, body.password):
        user.failed_logins += 1
        if user.failed_logins >= s.login_attempts_per_15m:
            user.locked_until = now() + timedelta(minutes=15)
            user.failed_logins = 0
        audit(db, "auth.login_failed", user.id, "user", user.id, request)
        db.commit()
        raise generic
    if user.mfa_enabled:
        if not body.otp:
            raise Unauthorized("Enter the code from your authenticator app.", code="mfa_required")
        secret = get_cipher().decrypt(user.mfa_secret_enc or "", f"users.mfa:{user.id}")
        if not verify_totp(secret, body.otp):
            audit(db, "auth.mfa_failed", user.id, "user", user.id, request)
            db.commit()
            raise Unauthorized("Invalid authentication code.", code="mfa_invalid")
    user.failed_logins = 0
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(body.password)
    out = _start_session(db, user, request, response)
    audit(db, "auth.login", user.id, "user", user.id, request)
    db.commit()
    return {"data": {"user": me_out(user), **out}}


@router.post("/logout", status_code=200)
def logout(response: Response, ctx: AuthContext = Depends(get_auth), db: DbSession = Depends(get_db)):
    ctx.session.revoked_at = now()
    db.commit()
    response.delete_cookie(SESSION_COOKIE, path="/")
    response.delete_cookie(CSRF_COOKIE, path="/")
    return {"data": {"ok": True}}


@router.post("/logout-all")
def logout_all(request: Request, response: Response, ctx: AuthContext = Depends(get_auth), db: DbSession = Depends(get_db)):
    db.execute(
        update(Session).where(Session.user_id == ctx.user.id, Session.revoked_at.is_(None)).values(revoked_at=now())
    )
    audit(db, "auth.logout_all", ctx.user.id, "user", ctx.user.id, request)
    db.commit()
    response.delete_cookie(SESSION_COOKIE, path="/")
    response.delete_cookie(CSRF_COOKIE, path="/")
    return {"data": {"ok": True}}


@router.get("/me")
def me(ctx: AuthContext = Depends(get_auth)):
    return {"data": {"user": me_out(ctx.user), "csrf_token": ctx.session.csrf_token}}


@router.post("/verify-email/request")
def request_email_verification(user: User = Depends(get_current_user), db: DbSession = Depends(get_db)):
    if user.email_verified_at:
        return {"data": {"sent": False, "already_verified": True}}
    get_rate_limiter().check(f"verify-email:{user.id}", 5, 3600)
    email = get_cipher().decrypt(user.email_enc, f"users.email:{user.id}")
    ident = db.scalar(
        select(PersonalIdentifier).where(
            PersonalIdentifier.owner_id == user.id,
            PersonalIdentifier.value_fp == get_cipher().fingerprint("email", email),
            PersonalIdentifier.deleted_at.is_(None),
        )
    )
    ver = issue_code(db, user, purpose="account_email", channel="email", destination=email, identifier=ident)
    db.commit()
    return {"data": {"sent": True, **demo_code(ver)}}


@router.post("/verify-email")
def verify_email(body: CodeIn, request: Request, user: User = Depends(get_current_user), db: DbSession = Depends(get_db)):
    ver = confirm_code(db, user, "account_email", body.code)
    user.email_verified_at = now()
    if ver.identifier_id:
        ident = db.get(PersonalIdentifier, ver.identifier_id)
        if ident and ident.owner_id == user.id:
            ident.verification_status = VerificationStatus.verified
            ident.verified_at = now()
    audit(db, "auth.email_verified", user.id, "user", user.id, request)
    db.commit()
    return {"data": {"verified": True}}


@router.post("/password")
def change_password(body: PasswordChangeIn, request: Request, ctx: AuthContext = Depends(get_auth), db: DbSession = Depends(get_db)):
    user = ctx.user
    if not verify_password(user.password_hash, body.current_password):
        raise Unauthorized("Current password is incorrect.", code="invalid_credentials")
    email = get_cipher().decrypt(user.email_enc, f"users.email:{user.id}")
    if problems := password_problems(body.new_password, email):
        raise AppError(problems[0], code="weak_password", details={"problems": problems})
    user.password_hash = hash_password(body.new_password)
    # Revoke every other session.
    db.execute(
        update(Session)
        .where(Session.user_id == user.id, Session.id != ctx.session.id, Session.revoked_at.is_(None))
        .values(revoked_at=now())
    )
    audit(db, "auth.password_changed", user.id, "user", user.id, request)
    db.commit()
    return {"data": {"ok": True}}


@router.post("/mfa/setup")
def mfa_setup(user: User = Depends(get_current_user), db: DbSession = Depends(get_db)):
    if user.mfa_enabled:
        raise Conflict("Multifactor authentication is already enabled.")
    secret = new_totp_secret()
    user.mfa_secret_enc = get_cipher().encrypt(secret, f"users.mfa:{user.id}")
    email = get_cipher().decrypt(user.email_enc, f"users.email:{user.id}")
    db.commit()
    return {"data": {"secret": secret, "otpauth_uri": totp_uri(secret, email)}}


@router.post("/mfa/enable")
def mfa_enable(body: CodeIn, request: Request, user: User = Depends(get_current_user), db: DbSession = Depends(get_db)):
    if not user.mfa_secret_enc:
        raise AppError("Start MFA setup first.", code="mfa_not_setup")
    secret = get_cipher().decrypt(user.mfa_secret_enc, f"users.mfa:{user.id}")
    if not verify_totp(secret, body.code):
        raise AppError("That code is not valid. Check your device's clock and try again.", code="mfa_invalid")
    user.mfa_enabled = True
    audit(db, "auth.mfa_enabled", user.id, "user", user.id, request)
    db.commit()
    return {"data": {"mfa_enabled": True}}


@router.post("/mfa/disable")
def mfa_disable(body: MfaDisableIn, request: Request, user: User = Depends(get_current_user), db: DbSession = Depends(get_db)):
    if not user.mfa_enabled:
        return {"data": {"mfa_enabled": False}}
    secret = get_cipher().decrypt(user.mfa_secret_enc or "", f"users.mfa:{user.id}")
    if not verify_password(user.password_hash, body.password) or not verify_totp(secret, body.code):
        raise Unauthorized("Password or code is incorrect.", code="invalid_credentials")
    user.mfa_enabled = False
    user.mfa_secret_enc = None
    audit(db, "auth.mfa_disabled", user.id, "user", user.id, request)
    db.commit()
    return {"data": {"mfa_enabled": False}}

