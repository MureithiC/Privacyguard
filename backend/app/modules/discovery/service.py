"""Discovery engine: plan queries, fan out to providers, analyse, dedupe, persist (Module B/C/H)."""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.crypto import get_cipher, sha256_hex
from app.core.errors import AppError, ProviderError
from app.db.models import (
    ContentCategory,
    ExposureEvidence,
    ExposureFinding,
    FindingKind,
    FindingStatus,
    IdentifierType,
    IdentityProfile,
    MonitoredSource,
    Organisation,
    PersonalIdentifier,
    ScanJob,
    ScanStatus,
    VerificationStatus,
)
from app.modules.common import now
from app.modules.discovery.analysis import (
    NAME_TYPES,
    IdentifierValue,
    assess_eligibility,
    canonical_url,
    classify,
    registrable_domain,
    score,
)
from app.providers.registry import get_lookup_providers, get_search_providers
from app.providers.search.base import RawResult

logger = logging.getLogger("privacyguard.discovery")
MAX_QUERIES = 12
CTX = "personal_identifiers.value:{owner}"


def usable_identifiers(db: Session, profile: IdentityProfile) -> list[IdentifierValue]:
    """FR-ID-5: emails/phones must be verified; other identifiers are self-declared and usable."""
    out = []
    cipher = get_cipher()
    for i in db.scalars(
        select(PersonalIdentifier).where(
            PersonalIdentifier.profile_id == profile.id,
            PersonalIdentifier.deleted_at.is_(None),
            PersonalIdentifier.use_for_discovery.is_(True),
        )
    ):
        if i.type in (IdentifierType.email, IdentifierType.phone) and i.verification_status != VerificationStatus.verified:
            continue
        out.append(IdentifierValue(str(i.id), i.type, cipher.decrypt(i.value_enc, CTX.format(owner=i.owner_id))))
    return out


@dataclass
class PlannedQuery:
    text: str
    kind: str


def plan_queries(idents: list[IdentifierValue], scope: list[str]) -> list[PlannedQuery]:
    by_type: dict[IdentifierType, list[str]] = {}
    for i in idents:
        by_type.setdefault(i.type, []).append(i.value)
    names = [v for t in (IdentifierType.full_name, IdentifierType.professional_name, IdentifierType.alias,
                         IdentifierType.previous_name) for v in by_type.get(t, [])]  # fmt: skip
    loc = (by_type.get(IdentifierType.location) or [None])[0]
    employer = (by_type.get(IdentifierType.employer) or [None])[0]
    q: list[PlannedQuery] = []
    if "web" in scope:
        for n in names[:3]:
            q.append(PlannedQuery(f'"{n}"', "web"))
            if loc:
                q.append(PlannedQuery(f'"{n}" "{loc}"', "web"))
        for e in by_type.get(IdentifierType.email, []):
            q.append(PlannedQuery(f'"{e}"', "web"))
        for p in by_type.get(IdentifierType.phone, []):
            q.append(PlannedQuery(f'"{p}"', "web"))
        for u in by_type.get(IdentifierType.username, []) + by_type.get(IdentifierType.social_handle, []):
            q.append(PlannedQuery(f'"{u}"', "web"))
    if "news" in scope:
        for n in names[:2]:
            q.append(PlannedQuery(f'"{n}"', "news"))
            if employer:
                q.append(PlannedQuery(f'"{n}" "{employer}"', "news"))
    seen, unique = set(), []
    for item in q:
        if (item.text, item.kind) not in seen:
            seen.add((item.text, item.kind))
            unique.append(item)
    # Keep room for news queries so web queries cannot crowd them out.
    news = [x for x in unique if x.kind == "news"][:4]
    web = [x for x in unique if x.kind != "news"][: MAX_QUERIES - len(news)]
    return web + news


def _org_for_domain(db: Session, domain: str, category: ContentCategory, site_name: str | None, is_demo: bool) -> Organisation:
    org = db.scalar(select(Organisation).where(Organisation.primary_domain == domain))
    if org:
        return org
    org = Organisation(name=site_name or domain, primary_domain=domain, category=category,
                       is_journalistic=category == ContentCategory.news, is_demo=is_demo)  # fmt: skip
    db.add(org)
    db.flush()
    return org


def _exposure_fp(owner_id: uuid.UUID, matched_ids: list[str], exposed: list[str]) -> str | None:
    non_name = sorted(matched_ids)
    if not non_name:
        return None
    return get_cipher().fingerprint("exposure", f"{owner_id}|{','.join(non_name)}|{','.join(sorted(exposed))}")


def ingest_result(
    db: Session, profile: IdentityProfile, job: ScanJob | None, r: RawResult, idents: list[IdentifierValue]
) -> tuple[ExposureFinding | None, bool]:
    """Analyse one provider result and upsert a finding. Returns (finding, is_new)."""
    if not r.url.startswith(("http://", "https://")):
        return None, False
    canon = canonical_url(r.url)
    domain = registrable_domain(canon)
    category = classify(domain, r.title, r.snippet, r.kind, r.extra.get("category_hint"))
    m = score(idents, r.title, r.snippet, category, r.extra.get("matched_by_ids"))
    if not m.matched_ids:
        return None, False  # nothing of the user's appears: not a finding
    cipher = get_cipher()
    url_fp = cipher.fingerprint("url", canon)
    ts = now()
    finding = db.scalar(select(ExposureFinding).where(ExposureFinding.profile_id == profile.id, ExposureFinding.url_fp == url_fp))
    id_types = {i.id: i.type for i in idents}
    strong_ids = [i for i in m.matched_ids if id_types[i] not in NAME_TYPES]
    exp_fp = _exposure_fp(profile.owner_id, strong_ids, [t for t in m.exposed_types if t not in ("full_name", "alias")])
    is_new = finding is None
    if is_new:
        org = _org_for_domain(db, domain, category, r.site_name, r.is_demo)
        finding = ExposureFinding(
            owner_id=profile.owner_id, profile_id=profile.id, scan_job_id=job.id if job else None,
            organisation_id=org.id, provider_code=r.provider_code, kind=FindingKind(r.kind), source_url=canon,
            url_fp=url_fp, domain=domain, site_name=r.site_name, category=category, first_seen_at=ts,
            confidence=m.confidence, confidence_band=m.band, is_demo=r.is_demo, status=FindingStatus.new,
        )  # fmt: skip
        db.add(finding)
    elif finding.status == FindingStatus.removed:
        finding.status = FindingStatus.reappeared  # same URL is back
    finding.title = (r.title or "")[:500] or None
    finding.description = (r.snippet or "")[:2000] or None
    finding.last_seen_at = ts
    finding.exposed_types = m.exposed_types
    finding.matched_identifier_ids = m.matched_ids
    finding.match_reasons = m.reasons
    finding.exposure_fp = exp_fp
    if finding.status not in (FindingStatus.confirmed, FindingStatus.rejected):
        finding.confidence, finding.confidence_band = m.confidence, m.band
    finding.eligibility, finding.recommended_action = assess_eligibility(
        finding.category, finding.confidence_band, finding.status.value
    )
    db.flush()
    if r.snippet:
        db.add(ExposureEvidence(
            finding_id=finding.id, owner_id=profile.owner_id, kind="snippet", captured_at=ts,
            content_hash=sha256_hex(r.snippet),
            snippet_enc=cipher.encrypt(r.snippet[:2000], f"exposure_evidence.snippet:{profile.owner_id}"),
            meta={"provider": r.provider_code, "query_kind": r.kind},
        ))  # fmt: skip
    if r.kind == "news":
        from app.modules.news.service import upsert_news_mention

        upsert_news_mention(db, finding, r)
    if is_new:
        db.add(MonitoredSource(finding_id=finding.id, owner_id=profile.owner_id, url=canon, next_check_at=ts))
        from app.modules.monitoring.service import detect_reappearance

        detect_reappearance(db, finding)
    return finding, is_new


def run_scan(db: Session, job: ScanJob) -> ScanJob:
    profile = db.get(IdentityProfile, job.profile_id)
    if not profile or profile.deleted_at:
        job.status = ScanStatus.failed
        db.commit()
        return job
    job.status, job.started_at = ScanStatus.running, now()
    db.commit()
    idents = usable_identifiers(db, profile)
    if not any(i.type in NAME_TYPES or i.type in (IdentifierType.email, IdentifierType.username) for i in idents):
        job.status, job.finished_at = ScanStatus.failed, now()
        job.provider_errors = [{"provider": "-", "error": "Add your name, a username or a verified email first."}]
        db.commit()
        return job
    queries = plan_queries(idents, job.scope)
    job.queries_planned = len(queries)
    ctx = _demo_context(idents)
    errors: list[dict] = []
    seen_urls: set[str] = set()
    for provider in get_search_providers(ctx):
        for q in queries:
            if q.kind not in provider.supports:
                continue
            try:
                results = provider.search(q.text, q.kind)
            except ProviderError as exc:
                errors.append({"provider": provider.code, "error": exc.message})
                break  # stop hammering a failing provider
            for r in results:
                job.results_seen += 1
                key = canonical_url(r.url)
                if key in seen_urls:
                    continue
                seen_urls.add(key)
                finding, is_new = ingest_result(db, profile, job, r, idents)
                if finding is None:
                    continue
                if is_new:
                    job.findings_new += 1
                else:
                    job.findings_updated += 1
        db.commit()
    # Exact-identifier lookups on public profile services.
    for lp in get_lookup_providers():
        try:
            results = lp.lookup(idents)
        except ProviderError as exc:
            errors.append({"provider": lp.code, "error": exc.message})
            continue
        for r in results:
            job.results_seen += 1
            key = canonical_url(r.url)
            if key in seen_urls:
                continue
            seen_urls.add(key)
            finding, is_new = ingest_result(db, profile, job, r, idents)
            if finding is not None:
                job.findings_new += is_new
                job.findings_updated += not is_new
        db.commit()
    job.provider_errors = errors
    job.status = ScanStatus.partial if errors and job.results_seen else ScanStatus.failed if errors else ScanStatus.completed
    job.finished_at = now()
    if job.trigger == "scheduled" and job.findings_new:
        from app.db.models import AlertType, Severity
        from app.modules.alerts.service import raise_alert

        raise_alert(db, profile.owner_id, profile.id, AlertType.new_exposure, Severity.medium,
                    f"{job.findings_new} new place(s) mention you",
                    "Monitoring found new pages that may expose your personal information. Review them and request removal where appropriate.",
                    dedupe_key=f"scan:{job.id}", related={"scan_job_id": str(job.id)})  # fmt: skip
    db.commit()
    return job


def _demo_context(idents: list[IdentifierValue]) -> dict:
    ctx: dict = {}
    for i in idents:
        key = {IdentifierType.full_name: "name", IdentifierType.location: "location", IdentifierType.phone: "phone",
               IdentifierType.email: "email", IdentifierType.username: "username", IdentifierType.employer: "employer"}.get(i.type)  # fmt: skip
        if key and key not in ctx:
            ctx[key] = i.value
    return ctx


def start_scan(db: Session, owner_id: uuid.UUID, profile: IdentityProfile, scope: list[str], trigger: str = "manual") -> ScanJob:
    if not get_search_providers() and not get_lookup_providers():
        raise AppError("No discovery provider is configured.", code="no_provider")
    job = ScanJob(owner_id=owner_id, profile_id=profile.id, scope=scope, trigger=trigger)
    db.add(job)
    db.commit()
    from app.worker.dispatch import dispatch

    dispatch("run_scan", str(job.id))
    db.refresh(job)
    return job


EXPOSURE_CHOICES = ("full_name", "email", "phone", "address", "location", "username", "date_of_birth", "photo",
                    "relatives", "employer", "other")  # fmt: skip


def add_user_reported(db: Session, profile: IdentityProfile, url: str, title: str | None, exposed_types: list[str],
                      category_hint: str | None = None, check_host: bool = True) -> tuple[ExposureFinding, bool]:
    """A page the user found themselves (or a data broker they chose from the registry directory).

    The user asserts it is about them, so it is created as confirmed. Nothing is fetched now; scheduled re-checks
    fetch it later through the SSRF guard to verify removal."""
    from app.modules.monitoring.service import UnsafeUrl, assert_public_url

    if not url.startswith(("http://", "https://")):
        raise ValueError("invalid_url")
    canon = canonical_url(url)
    if check_host:  # registry domains skip this; every later fetch re-checks through the SSRF guard anyway
        try:
            assert_public_url(canon)
        except UnsafeUrl as exc:
            raise ValueError("unknown_host" if str(exc) == "host does not resolve" else "invalid_url") from exc
    domain = registrable_domain(canon)
    cipher = get_cipher()
    url_fp = cipher.fingerprint("url", canon)
    existing = db.scalar(select(ExposureFinding).where(ExposureFinding.profile_id == profile.id, ExposureFinding.url_fp == url_fp))
    if existing:
        if existing.status in (FindingStatus.new, FindingStatus.rejected):
            existing.status = FindingStatus.confirmed
            existing.eligibility, existing.recommended_action = assess_eligibility(existing.category, existing.confidence_band, "confirmed")
        return existing, False
    org = db.scalar(select(Organisation).where(Organisation.primary_domain == domain))
    hint = category_hint or (org.category.value if org and org.category != ContentCategory.other else None)
    category = classify(domain, title, None, "web", hint)
    if category == ContentCategory.search_result:
        category = ContentCategory.other  # a page the user visited is a website page, not a search-engine result
    if org is None:
        org = _org_for_domain(db, domain, category, None, False)
    names = [i.id for i in usable_identifiers(db, profile) if i.type in NAME_TYPES]
    ts = now()
    f = ExposureFinding(
        owner_id=profile.owner_id, profile_id=profile.id, organisation_id=org.id, provider_code="user",
        kind=FindingKind.web, source_url=canon, url_fp=url_fp, domain=domain, site_name=org.name, category=category,
        first_seen_at=ts, last_seen_at=ts, confidence=1.0, confidence_band="strong", is_demo=org.is_demo,
        status=FindingStatus.confirmed, title=(title or f"Your information on {org.name}")[:500],
        exposed_types=[t for t in exposed_types if t in EXPOSURE_CHOICES] or ["full_name"],
        matched_identifier_ids=names, match_reasons=["You added this page yourself."],
    )  # fmt: skip
    f.exposure_fp = _exposure_fp(profile.owner_id, [], [t for t in f.exposed_types if t not in ("full_name", "alias")])
    f.eligibility, f.recommended_action = assess_eligibility(category, "strong", "confirmed")
    db.add(f)
    db.flush()
    db.add(MonitoredSource(finding_id=f.id, owner_id=profile.owner_id, url=canon, next_check_at=ts))
    return f, True
