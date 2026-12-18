"""Scans, findings and news & mentions endpoints (Modules B, C)."""

from __future__ import annotations

import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.crypto import get_cipher
from app.core.deps import get_current_user
from app.core.errors import AppError, NotFound
from app.core.ratelimit import get_rate_limiter
from app.db.models import (
    ContentCategory,
    ExposureEvidence,
    ExposureFinding,
    FindingKind,
    FindingStatus,
    NewsMention,
    Organisation,
    RemovalRequest,
    ScanJob,
    User,
)
from app.db.session import get_db
from app.modules.audit.service import audit
from app.modules.billing.service import enforce
from app.modules.common import paginate
from app.modules.discovery.analysis import assess_eligibility
from app.modules.discovery.service import EXPOSURE_CHOICES, add_user_reported, start_scan
from app.modules.identity.router import get_profile
from app.modules.news.service import ASSESSMENTS, GUIDANCE, set_user_assessment

router = APIRouter(tags=["discovery"])


class ScanIn(BaseModel):
    profile_id: uuid.UUID
    scope: list[Literal["web", "news"]] = Field(default_factory=lambda: ["web", "news"], min_length=1)


class ManualFindingIn(BaseModel):
    profile_id: uuid.UUID
    url: str = Field(min_length=10, max_length=2000)
    title: str | None = Field(default=None, max_length=300)
    exposed_types: list[str] = Field(default_factory=lambda: ["full_name"], max_length=len(EXPOSURE_CHOICES))


class NoteIn(BaseModel):
    note: str | None = Field(default=None, max_length=2000)


class AssessIn(BaseModel):
    assessment: Literal["personal_exposure", "inaccurate", "outdated", "potentially_unlawful", "public_interest", "historical"]


def scan_out(j: ScanJob) -> dict:
    return {"id": str(j.id), "profile_id": str(j.profile_id), "status": j.status.value, "trigger": j.trigger, "scope": j.scope,
            "queries_planned": j.queries_planned, "results_seen": j.results_seen, "findings_new": j.findings_new,
            "findings_updated": j.findings_updated, "provider_errors": j.provider_errors,
            "started_at": j.started_at.isoformat() if j.started_at else None,
            "finished_at": j.finished_at.isoformat() if j.finished_at else None, "created_at": j.created_at.isoformat()}  # fmt: skip


def finding_out(f: ExposureFinding, mention: NewsMention | None = None) -> dict:
    out = {
        "id": str(f.id), "profile_id": str(f.profile_id), "kind": f.kind.value, "site_name": f.site_name, "domain": f.domain,
        "source_url": f.source_url, "title": f.title, "description": f.description, "category": f.category.value,
        "exposed_types": f.exposed_types, "confidence": f.confidence, "confidence_band": f.confidence_band,
        "match_reasons": f.match_reasons, "status": f.status.value, "eligibility": f.eligibility,
        "recommended_action": f.recommended_action, "is_demo": f.is_demo, "provider": f.provider_code,
        "reappearance_of_id": str(f.reappearance_of_id) if f.reappearance_of_id else None,
        "first_seen_at": f.first_seen_at.isoformat(), "last_seen_at": f.last_seen_at.isoformat(),
        "last_verified_at": f.last_verified_at.isoformat() if f.last_verified_at else None, "user_note": f.user_note,
    }  # fmt: skip
    if mention:
        out["news"] = {"publisher": mention.publisher, "author": mention.author,
                       "published_at": mention.published_at.isoformat() if mention.published_at else None,
                       "context": mention.context_snippet, "assessment": mention.assessment,
                       "assessment_source": mention.assessment_source, "available_actions": mention.available_actions,
                       "guidance": GUIDANCE.get(mention.assessment)}  # fmt: skip
    return out


def get_finding(db: Session, user: User, finding_id: uuid.UUID) -> ExposureFinding:
    f = db.get(ExposureFinding, finding_id)
    if not f or f.owner_id != user.id:
        raise NotFound("Finding not found.")
    return f


# ───────── scans ─────────
@router.post("/scans", status_code=202)
def create_scan(body: ScanIn, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    profile = get_profile(db, user, body.profile_id)
    get_rate_limiter().check(f"scan:{user.id}", 10, 3600, "Too many scans. Try again later.")
    enforce(db, user, "scan")
    audit(db, "scan.start", user.id, "identity_profile", profile.id, request)
    job = start_scan(db, user.id, profile, body.scope)
    return {"data": scan_out(job)}


@router.get("/scans")
def list_scans(page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
               user: User = Depends(get_current_user), db: Session = Depends(get_db)):  # fmt: skip
    rows, meta = paginate(db, select(ScanJob).where(ScanJob.owner_id == user.id).order_by(ScanJob.created_at.desc()), page, page_size)
    return {"data": [scan_out(j) for j in rows], "meta": meta.model_dump()}


@router.get("/scans/{scan_id}")
def read_scan(scan_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    j = db.get(ScanJob, scan_id)
    if not j or j.owner_id != user.id:
        raise NotFound("Scan not found.")
    return {"data": scan_out(j)}


# ───────── findings ─────────
SORTS = {
    "confidence": ExposureFinding.confidence.desc(),
    "-confidence": ExposureFinding.confidence.asc(),
    "newest": ExposureFinding.first_seen_at.desc(),
    "oldest": ExposureFinding.first_seen_at.asc(),
    "domain": ExposureFinding.domain.asc(),
}


@router.get("/findings")
def list_findings(
    profile_id: uuid.UUID | None = None,
    kind: FindingKind | None = None,
    category: ContentCategory | None = None,
    status: FindingStatus | None = None,
    band: Literal["possible", "likely", "strong"] | None = None,
    include_rejected: bool = False,
    q: str | None = Query(default=None, max_length=100),
    sort: Literal["confidence", "-confidence", "newest", "oldest", "domain"] = "confidence",
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(ExposureFinding).where(ExposureFinding.owner_id == user.id)
    if profile_id:
        stmt = stmt.where(ExposureFinding.profile_id == profile_id)
    if kind:
        stmt = stmt.where(ExposureFinding.kind == kind)
    if category:
        stmt = stmt.where(ExposureFinding.category == category)
    if status:
        stmt = stmt.where(ExposureFinding.status == status)
    elif not include_rejected:
        stmt = stmt.where(ExposureFinding.status != FindingStatus.rejected)
    if band:
        stmt = stmt.where(ExposureFinding.confidence_band == band)
    if q:
        like = f"%{q.replace('%', '').replace('_', '')}%"
        stmt = stmt.where(or_(ExposureFinding.title.ilike(like), ExposureFinding.domain.ilike(like),
                              ExposureFinding.site_name.ilike(like)))  # fmt: skip
    rows, meta = paginate(db, stmt.order_by(SORTS[sort], ExposureFinding.id), page, page_size)
    mentions = {m.finding_id: m for m in db.scalars(select(NewsMention).where(NewsMention.finding_id.in_([r.id for r in rows])))} if rows else {}
    return {"data": [finding_out(f, mentions.get(f.id)) for f in rows], "meta": meta.model_dump()}


@router.get("/findings/{finding_id}")
def read_finding(finding_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    f = get_finding(db, user, finding_id)
    mention = db.scalar(select(NewsMention).where(NewsMention.finding_id == f.id))
    out = finding_out(f, mention)
    cipher = get_cipher()
    ev = db.scalars(select(ExposureEvidence).where(ExposureEvidence.finding_id == f.id).order_by(ExposureEvidence.captured_at.desc()).limit(20)).all()
    out["evidence"] = [{"kind": e.kind, "captured_at": e.captured_at.isoformat(), "http_status": e.http_status,
                        "snippet": cipher.decrypt(e.snippet_enc, f"exposure_evidence.snippet:{e.owner_id}") if e.snippet_enc else None,
                        "meta": e.meta} for e in ev]  # fmt: skip
    org = db.get(Organisation, f.organisation_id) if f.organisation_id else None
    out["organisation"] = {"name": org.name, "domain": org.primary_domain, "country": org.country,
                           "has_verified_contact": any(c.verified_at for c in org.contacts)} if org else None  # fmt: skip
    reqs = db.scalars(select(RemovalRequest).where(RemovalRequest.finding_id == f.id).order_by(RemovalRequest.created_at.desc())).all()
    out["removal_requests"] = [{"id": str(r.id), "request_type": r.request_type.value, "status": r.status.value,
                                "created_at": r.created_at.isoformat()} for r in reqs]  # fmt: skip
    return {"data": out}


def _set_status(db: Session, f: ExposureFinding, status: FindingStatus) -> None:
    f.status = status
    f.eligibility, f.recommended_action = assess_eligibility(f.category, f.confidence_band, status.value)
    if f.kind == FindingKind.news:
        m = db.scalar(select(NewsMention).where(NewsMention.finding_id == f.id))
        if m and status != FindingStatus.rejected:
            f.eligibility = {**f.eligibility, "suggested_types": m.available_actions, "reason": GUIDANCE[m.assessment]}


@router.post("/findings/manual", status_code=201)
def add_manual_finding(body: ManualFindingIn, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Add a page you found yourself (any site, including ones our sources don't cover)."""
    get_rate_limiter().check(f"manual-finding:{user.id}", 30, 3600, "You've added a lot of pages. Please try again later.")
    profile = get_profile(db, user, body.profile_id)
    try:
        f, _ = add_user_reported(db, profile, body.url.strip(), body.title, body.exposed_types)
    except ValueError as exc:
        if str(exc) == "unknown_host":
            raise AppError("We couldn't find that website. Check the address and try again.", code="unknown_host") from None
        raise AppError("Enter a full public web address starting with https://", code="invalid_url") from None
    audit(db, "finding.manual_add", user.id, "exposure_finding", f.id, request)
    db.commit()
    return {"data": finding_out(f)}


@router.post("/findings/{finding_id}/confirm")
def confirm_finding(finding_id: uuid.UUID, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    f = get_finding(db, user, finding_id)
    if f.status in (FindingStatus.new, FindingStatus.rejected, FindingStatus.modified, FindingStatus.reappeared):
        _set_status(db, f, FindingStatus.confirmed)
    audit(db, "finding.confirm", user.id, "exposure_finding", f.id, request)
    db.commit()
    return {"data": finding_out(f, db.scalar(select(NewsMention).where(NewsMention.finding_id == f.id)))}


@router.post("/findings/{finding_id}/reject")
def reject_finding(finding_id: uuid.UUID, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    f = get_finding(db, user, finding_id)
    open_req = db.scalar(select(RemovalRequest.id).where(RemovalRequest.finding_id == f.id, RemovalRequest.submitted_at.is_not(None)))
    if open_req:
        raise AppError("A request was already sent for this finding. Withdraw it first.", code="has_requests")
    _set_status(db, f, FindingStatus.rejected)
    audit(db, "finding.reject", user.id, "exposure_finding", f.id, request)
    db.commit()
    return {"data": finding_out(f)}


@router.patch("/findings/{finding_id}")
def note_finding(finding_id: uuid.UUID, body: NoteIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    f = get_finding(db, user, finding_id)
    f.user_note = body.note
    db.commit()
    return {"data": finding_out(f)}


# ───────── news & mentions ─────────
@router.get("/findings/{finding_id}/archive")
def finding_archive(finding_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Whether the Internet Archive holds a copy of this page, with guidance on asking for its removal."""
    from app.modules.monitoring.service import archive_status

    f = get_finding(db, user, finding_id)
    get_rate_limiter().check(f"archive:{user.id}", 60, 3600, "Too many archive checks. Please try again later.")
    return {"data": archive_status(f)}


@router.get("/mentions")
def list_mentions(
    profile_id: uuid.UUID | None = None,
    assessment: str | None = Query(default=None, max_length=40),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = (select(ExposureFinding).join(NewsMention, NewsMention.finding_id == ExposureFinding.id)
            .where(ExposureFinding.owner_id == user.id, ExposureFinding.status != FindingStatus.rejected))  # fmt: skip
    if profile_id:
        stmt = stmt.where(ExposureFinding.profile_id == profile_id)
    if assessment:
        stmt = stmt.where(NewsMention.assessment == assessment)
    rows, meta = paginate(db, stmt.order_by(NewsMention.published_at.desc().nulls_last()), page, page_size)
    mentions = {m.finding_id: m for m in db.scalars(select(NewsMention).where(NewsMention.finding_id.in_([r.id for r in rows])))} if rows else {}
    return {"data": [finding_out(f, mentions.get(f.id)) for f in rows], "meta": meta.model_dump(),
            "assessments": {k: {"actions": v, "guidance": GUIDANCE[k]} for k, v in ASSESSMENTS.items()}}  # fmt: skip


@router.post("/mentions/{finding_id}/assessment")
def assess_mention(finding_id: uuid.UUID, body: AssessIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    f = get_finding(db, user, finding_id)
    m = set_user_assessment(db, f, body.assessment)
    db.commit()
    return {"data": finding_out(f, m)}
