"""Data broker directory (official registries) and one-tap opt-out requests."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.core.errors import NotFound
from app.db.models import ContentCategory, Organisation, PrivacyContact, RequestType, User
from app.db.session import get_db
from app.modules.audit.service import audit
from app.modules.common import paginate
from app.modules.discovery.service import add_user_reported
from app.modules.identity.router import get_profile
from app.modules.legal.broker_registry import CA_DROP_URL, CA_REGISTRY_PAGE
from app.modules.removal import service as removal

router = APIRouter(prefix="/brokers", tags=["brokers"])


class OptOutIn(BaseModel):
    profile_id: uuid.UUID


def _contacts(db: Session, org_ids: list[uuid.UUID]) -> dict[uuid.UUID, list[PrivacyContact]]:
    out: dict[uuid.UUID, list[PrivacyContact]] = {}
    if org_ids:
        for c in db.scalars(select(PrivacyContact).where(PrivacyContact.organisation_id.in_(org_ids), PrivacyContact.active.is_(True),
                                                         PrivacyContact.verified_at.is_not(None))):  # fmt: skip
            out.setdefault(c.organisation_id, []).append(c)
    return out


def broker_out(o: Organisation, contacts: list[PrivacyContact]) -> dict:
    email = next((c for c in contacts if c.channel.value == "email"), None)
    rights = next((c for c in contacts if c.purpose == "rights_page"), None)
    src = (email or rights).source_url if (email or rights) else None
    return {
        "id": str(o.id), "name": o.name, "domain": o.primary_domain, "website": f"https://{o.primary_domain}",
        "privacy_email": email.value if email else None, "rights_page": rights.value if rights else None,
        "source": "California Data Broker Registry" if src == CA_REGISTRY_PAGE else ("Verified contact" if src else None),
        "source_url": src, "can_email": email is not None and removal.can_send_email(o), "is_demo": o.is_demo,
    }  # fmt: skip


@router.get("")
def list_brokers(q: str | None = Query(None, max_length=100), page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=100),
                 user: User = Depends(get_current_user), db: Session = Depends(get_db)):  # fmt: skip
    stmt = select(Organisation).where(Organisation.category.in_([ContentCategory.data_broker, ContentCategory.people_search]))
    from app.providers.registry import get_search_providers

    if not any(p.is_demo for p in get_search_providers()):  # fictional demo brokers only appear alongside demo data
        stmt = stmt.where(Organisation.is_demo.is_(False))
    if q:
        like = f"%{q.strip().lower()}%"
        stmt = stmt.where(or_(func.lower(Organisation.name).like(like), func.lower(Organisation.primary_domain).like(like)))
    items, meta = paginate(db, stmt.order_by(Organisation.is_demo, func.lower(Organisation.name)), page, page_size)
    contacts = _contacts(db, [o.id for o in items])
    meta = {**meta.model_dump(), "drop": {"url": CA_DROP_URL, "eligible": (user.region or "").upper() == "US-CA",
                             "note": "California residents can ask every registered data broker to delete their data "
                                     "with one free request through the state's DROP platform."},
            "registry": {"name": "California Data Broker Registry", "url": CA_REGISTRY_PAGE}}  # fmt: skip
    return {"data": [broker_out(o, contacts.get(o.id, [])) for o in items], "meta": meta}


@router.post("/{org_id}/opt-out", status_code=201)
def opt_out(org_id: uuid.UUID, body: OptOutIn, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Create (or reuse) a finding for this broker and draft an opt-out request for the user to review and approve."""
    org = db.get(Organisation, org_id)
    if not org or org.category not in (ContentCategory.data_broker, ContentCategory.people_search):
        raise NotFound("Data broker not found.")
    profile = get_profile(db, user, body.profile_id)
    f, _ = add_user_reported(db, profile, f"https://{org.primary_domain}/", f"Your data held by {org.name}",
                             ["full_name", "email", "phone", "address"], "data_broker", check_host=False)  # fmt: skip
    db.flush()
    audit(db, "broker.opt_out_started", user.id, "organisation", org.id, request)
    r = removal.create_request(db, user, f.id, RequestType.data_broker_opt_out, request)
    return {"data": removal.request_out(db, r, with_events=True)}
