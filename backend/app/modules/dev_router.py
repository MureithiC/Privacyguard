"""DEVELOPMENT ONLY. Shows emails captured by the console/memory backend so verification codes and
removal requests can be seen without a mail server. Only mounted when DEV_MAILBOX=true and
ENVIRONMENT is development/test; the production config validator refuses DEV_MAILBOX=true."""

from __future__ import annotations

from fastapi import APIRouter

from app.providers.email.backends import MemoryEmailBackend
from app.providers.registry import get_mailer

router = APIRouter(prefix="/dev", tags=["dev"])


@router.get("/outbox")
def outbox(limit: int = 20):
    m = get_mailer()
    if not isinstance(m, MemoryEmailBackend):
        return {"data": []}
    items = list(reversed(m.outbox))[: min(limit, 100)]
    return {"data": [{"to": e.to, "subject": e.subject, "body": e.body, "reply_to": e.reply_to} for e in items]}
