"""Legal registry (public read), assessment preview, and the reviewer-only contact registry."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field, HttpUrl
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, require_role
from app.core.errors import AppError, Conflict, NotFound
from app.db.models import ContentCategory, Organisation, PrivacyContact, RequestType, SubmissionChannel, User
from app.db.session import get_db
from app.modules.audit.service import audit
from app.modules.common import now
from app.modules.discovery.analysis import registrable_domain
from app.modules.legal.engine import LegalContext, assess, list_frameworks
from app.modules.legal.registry import DISCLAIMER

router = APIRouter(tags=["legal"])


class AssessIn(BaseModel):
    request_type: RequestType
    user_country: str | None = Field(default=None, min_length=2, max_length=2)
    user_region: str | None = Field(default=None, max_length=6)
    org_country: str | None = Field(default=None, min_length=2, max_length=2)
    org_targets_markets: list[str] = Field(default_factory=list, max_length=50)
    content_category: ContentCategory | None = None
    is_journalism: bool = False


@router.get("/legal/frameworks")
def frameworks():
    return {"data": list_frameworks(), "meta": {"disclaimer": DISCLAIMER}}


@router.post("/legal/assess")
def assess_preview(body: AssessIn, user: User = Depends(get_current_user)):
    ctx = LegalContext(
        request_type=body.request_type.value, user_country=body.user_country or user.country,
        user_region=body.user_region or user.region, org_country=body.org_country,
        org_targets_markets=body.org_targets_markets,
        content_category=body.content_category.value if body.content_category else None, is_journalism=body.is_journalism,
    )  # fmt: skip
    return {"data": assess(ctx)}


# ───────── reviewer-only: organisations & verified privacy contacts ─────────
class OrgIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    domain: str = Field(min_length=3, max_length=253)
    country: str | None = Field(default=None, min_length=2, max_length=2)
    category: ContentCategory = ContentCategory.other
    targets_markets: list[str] = Field(default_factory=list)
    is_ccpa_business: bool | None = None
    is_journalistic: bool = False


class ContactIn(BaseModel):
    channel: SubmissionChannel
    value: str = Field(min_length=3, max_length=500)
    purpose: str = Field(default="privacy", pattern=r"^(privacy|dpo|opt_out|deindex)$")
    source_url: HttpUrl = Field(description="Official page where this contact is published. Required.")
    instructions: str | None = Field(default=None, max_length=2000)


reviewer = require_role("reviewer", "admin")


def _contact_out(c: PrivacyContact) -> dict:
    return {"id": str(c.id), "channel": c.channel.value, "value": c.value, "purpose": c.purpose, "source_url": c.source_url,
            "verified_at": c.verified_at.isoformat() if c.verified_at else None, "active": c.active,
            "instructions": c.instructions}  # fmt: skip


@router.get("/admin/organisations")
def list_orgs(_: User = Depends(reviewer), db: Session = Depends(get_db)):
    orgs = db.scalars(select(Organisation).order_by(Organisation.name).limit(500)).all()
    return {"data": [{"id": str(o.id), "name": o.name, "domain": o.primary_domain, "country": o.country,
                      "category": o.category.value, "is_demo": o.is_demo,
                      "contacts": [_contact_out(c) for c in o.contacts]} for o in orgs]}  # fmt: skip


@router.post("/admin/organisations", status_code=201)
def upsert_org(body: OrgIn, request: Request, user: User = Depends(reviewer), db: Session = Depends(get_db)):
    domain = registrable_domain(body.domain if "://" in body.domain else f"https://{body.domain}")
    org = db.scalar(select(Organisation).where(Organisation.primary_domain == domain))
    if org is None:
        org = Organisation(name=body.name, primary_domain=domain)
        db.add(org)
    org.name, org.country, org.category = body.name, body.country, body.category
    org.targets_markets, org.is_ccpa_business, org.is_journalistic = body.targets_markets, body.is_ccpa_business, body.is_journalistic
    db.flush()
    audit(db, "admin.org_upsert", user.id, "organisation", org.id, request)
    db.commit()
    return {"data": {"id": str(org.id), "domain": org.primary_domain}}


@router.post("/admin/organisations/{org_id}/contacts", status_code=201)
def add_contact(org_id: uuid.UUID, body: ContactIn, request: Request, user: User = Depends(reviewer), db: Session = Depends(get_db)):
    org = db.get(Organisation, org_id)
    if not org:
        raise NotFound("Organisation not found.")
    if body.channel == SubmissionChannel.email and ("@" not in body.value or " " in body.value):
        raise AppError("Enter a valid email address.", code="invalid_email")
    if body.channel != SubmissionChannel.email and not body.value.startswith("https://"):
        raise AppError("Portal and form contacts must be https URLs.", code="invalid_url")
    if any(c.value == body.value and c.active for c in org.contacts):
        raise Conflict("This contact already exists.")
    c = PrivacyContact(organisation_id=org.id, channel=body.channel, value=body.value, purpose=body.purpose,
                       source_url=str(body.source_url), instructions=body.instructions)  # fmt: skip
    db.add(c)
    db.flush()
    audit(db, "admin.contact_add", user.id, "privacy_contact", c.id, request)
    db.commit()
    return {"data": _contact_out(c)}


@router.post("/admin/contacts/{contact_id}/verify")
def verify_contact(contact_id: uuid.UUID, request: Request, user: User = Depends(reviewer), db: Session = Depends(get_db)):
    """A reviewer confirms they checked `source_url` (the organisation's own site) and it lists this contact."""
    c = db.get(PrivacyContact, contact_id)
    if not c:
        raise NotFound("Contact not found.")
    if not c.source_url:
        raise AppError("A contact needs an official source URL before it can be verified.", code="source_required")
    c.verified_at, c.verified_by = now(), user.id
    audit(db, "admin.contact_verify", user.id, "privacy_contact", c.id, request)
    db.commit()
    return {"data": _contact_out(c)}


@router.post("/admin/contacts/{contact_id}/deactivate")
def deactivate_contact(contact_id: uuid.UUID, request: Request, user: User = Depends(reviewer), db: Session = Depends(get_db)):
    c = db.get(PrivacyContact, contact_id)
    if not c:
        raise NotFound("Contact not found.")
    c.active = False
    audit(db, "admin.contact_deactivate", user.id, "privacy_contact", c.id, request)
    db.commit()
    return {"data": _contact_out(c)}
