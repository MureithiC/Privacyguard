from __future__ import annotations

import uuid

from fastapi import Request
from sqlalchemy.orm import Session

from app.core.logging import request_id_var
from app.core.security import ip_hmac
from app.db.models import AuditLog
from app.modules.common import now


def audit(
    db: Session,
    action: str,
    actor_id: uuid.UUID | None,
    target_type: str | None = None,
    target_id: object | None = None,
    request: Request | None = None,
    **meta,
) -> None:
    db.add(
        AuditLog(
            actor_user_id=actor_id,
            action=action,
            target_type=target_type,
            target_id=str(target_id) if target_id else None,
            ip_hmac=ip_hmac(request.client.host) if request and request.client else None,
            request_id=request_id_var.get(),
            meta=meta,
            created_at=now(),
        )
    )
