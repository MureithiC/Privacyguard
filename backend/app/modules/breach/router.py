from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.deps import get_current_user
from app.core.ratelimit import get_rate_limiter
from app.db.models import BreachFinding, PersonalIdentifier, User
from app.db.session import get_db
from app.modules.breach.service import breach_out, check_profile
from app.modules.common import paginate
from app.modules.identity.router import get_profile

router = APIRouter(tags=["breach"])


class CheckIn(BaseModel):
    profile_id: uuid.UUID


@router.get("/breaches")
def list_breaches(
    profile_id: uuid.UUID | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = select(BreachFinding).options(selectinload(BreachFinding.breach)).where(BreachFinding.owner_id == user.id)
    if profile_id:
        q = q.where(BreachFinding.profile_id == profile_id)
    rows, meta = paginate(db, q.order_by(BreachFinding.first_detected_at.desc()), page, page_size)
    idents = {i.id: i for i in db.scalars(select(PersonalIdentifier).where(PersonalIdentifier.owner_id == user.id))}
    return {"data": [breach_out(b, idents.get(b.identifier_id)) for b in rows], "meta": meta.model_dump()}


@router.post("/breaches/check")
def check(body: CheckIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    profile = get_profile(db, user, body.profile_id)
    get_rate_limiter().check(f"breach-check:{user.id}", 6, 3600, "You can run a breach check a few times per hour.")
    return {"data": check_profile(db, profile)}
