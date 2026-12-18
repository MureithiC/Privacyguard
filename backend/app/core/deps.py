"""Request-scoped dependencies: database session, current user, CSRF check, client IP."""

from __future__ import annotations

import hmac
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from app.core.config import get_settings
from app.core.errors import Forbidden, Unauthorized
from app.core.security import hash_token
from app.db.models import Session, User
from app.db.session import get_db

SESSION_COOKIE = "pg_session"
CSRF_COOKIE = "pg_csrf"
CSRF_HEADER = "x-csrf-token"
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


@dataclass
class AuthContext:
    user: User
    session: Session


def client_ip(request: Request) -> str | None:
    # Behind a trusted proxy (ALB/CloudFront) uvicorn's --proxy-headers sets request.client.
    return request.client.host if request.client else None


def _load_session(db: DbSession, request: Request) -> AuthContext | None:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        auth = request.headers.get("authorization", "")
        if auth.lower().startswith("bearer "):
            token = auth[7:].strip()
    if not token:
        return None
    now = datetime.now(UTC)
    sess = db.scalar(select(Session).where(Session.token_hash == hash_token(token)))
    if not sess or sess.revoked_at or sess.expires_at <= now:
        return None
    user = db.get(User, sess.user_id)
    if not user or user.deleted_at:
        return None
    # Sliding expiry, written at most once an hour to limit write load.
    if now - sess.last_seen_at > timedelta(hours=1):
        sess.last_seen_at = now
        sess.expires_at = now + timedelta(days=get_settings().session_ttl_days)
        db.commit()
    return AuthContext(user=user, session=sess)


def get_auth(request: Request, db: DbSession = Depends(get_db)) -> AuthContext:
    ctx = _load_session(db, request)
    if ctx is None:
        raise Unauthorized("Sign in to continue.")
    if request.method not in SAFE_METHODS and request.cookies.get(SESSION_COOKIE):
        # Cookie-authenticated, state-changing request → require double-submit CSRF token.
        header = request.headers.get(CSRF_HEADER, "")
        if not header or not hmac.compare_digest(header, ctx.session.csrf_token):
            raise Forbidden("Missing or invalid CSRF token.", code="csrf_failed")
    return ctx


def get_current_user(ctx: AuthContext = Depends(get_auth)) -> User:
    return ctx.user


def get_optional_user(request: Request, db: DbSession = Depends(get_db)) -> User | None:
    ctx = _load_session(db, request)
    return ctx.user if ctx else None


def require_role(*roles: str):
    def _dep(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise Forbidden("You do not have permission for this action.")
        return user

    return _dep
