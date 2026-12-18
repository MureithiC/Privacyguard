"""Continuous monitoring (Module H): schedules, URL re-checks, removal verification, reappearance
detection and deadline sweeps. Every task is idempotent so retries are safe."""

from __future__ import annotations

import ipaddress
import logging
import re
import socket
import uuid
from dataclasses import dataclass
from datetime import timedelta
from urllib.parse import urlsplit

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.crypto import get_cipher, sha256_hex
from app.db.models import (
    AlertType,
    ExposureEvidence,
    ExposureFinding,
    FindingStatus,
    IdentityProfile,
    MonitoredSource,
    MonitoringSchedule,
    PersonalIdentifier,
    RemovalRequest,
    RequestStatus,
    ScheduleKind,
    Severity,
    User,
)
from app.modules.alerts.service import REAPPEAR_ACTIONS, notify, raise_alert
from app.modules.billing.service import entitlements
from app.modules.common import now

logger = logging.getLogger("privacyguard.monitoring")
S = RequestStatus

DEFAULT_INTERVALS = {ScheduleKind.rescan: 720, ScheduleKind.breach_check: 168, ScheduleKind.url_recheck: 168}


def ensure_default_schedules(db: Session, user: User, profile: IdentityProfile) -> None:
    ent = entitlements(db, user)
    for kind, hours in DEFAULT_INTERVALS.items():
        exists = db.scalar(select(MonitoringSchedule.id).where(MonitoringSchedule.profile_id == profile.id,
                                                               MonitoringSchedule.kind == kind))  # fmt: skip
        if not exists:
            db.add(MonitoringSchedule(owner_id=user.id, profile_id=profile.id, kind=kind,
                                      interval_hours=max(hours, ent["min_monitor_hours"] if kind == ScheduleKind.rescan else hours),
                                      next_run_at=now() + timedelta(hours=1)))  # fmt: skip


# ───────── reappearance (FR-MON-4) ─────────
def detect_reappearance(db: Session, finding: ExposureFinding) -> ExposureFinding | None:
    if not finding.exposure_fp:
        return None
    original = db.scalar(select(ExposureFinding).where(
        ExposureFinding.profile_id == finding.profile_id, ExposureFinding.exposure_fp == finding.exposure_fp,
        ExposureFinding.id != finding.id, ExposureFinding.status == FindingStatus.removed,
    ).order_by(ExposureFinding.last_verified_at.desc().nulls_last()))  # fmt: skip
    if not original:
        return None
    finding.reappearance_of_id = original.id
    finding.status = FindingStatus.reappeared
    raise_alert(
        db, finding.owner_id, finding.profile_id, AlertType.reappearance, Severity.high,
        "Information you had removed has appeared again",
        f"The same personal information that was removed from {original.domain} now appears on {finding.domain}. "
        "You can send a new removal request.",
        dedupe_key=f"reappear:{finding.id}", related={"finding_id": str(finding.id), "original_finding_id": str(original.id)},
        actions=REAPPEAR_ACTIONS,
    )  # fmt: skip
    return original


# ───────── URL re-check (FR-MON-2/3) ─────────
class UnsafeUrl(Exception):
    pass


def assert_public_url(url: str) -> None:
    """SSRF guard: only http(s) on default ports to public IP addresses."""
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise UnsafeUrl("unsupported scheme")
    if parts.port not in (None, 80, 443):
        raise UnsafeUrl("non-standard port")
    try:
        infos = socket.getaddrinfo(parts.hostname, None)
    except (socket.gaierror, UnicodeError) as exc:
        raise UnsafeUrl("host does not resolve") from exc
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if not ip.is_global or ip.is_multicast:
            raise UnsafeUrl("non-public address")


@dataclass
class FetchResult:
    status: int | None
    text: str
    simulated: bool = False
    error: str | None = None


def fetch_url(url: str) -> FetchResult:
    try:
        assert_public_url(url)
        with httpx.Client(timeout=15, follow_redirects=False,
                          headers={"User-Agent": get_settings().url_recheck_user_agent}) as client:  # fmt: skip
            current = url
            for _ in range(4):  # follow redirects manually so every hop passes the SSRF guard
                resp = client.get(current)
                if resp.is_redirect and resp.headers.get("location"):
                    current = str(resp.url.join(resp.headers["location"]))
                    assert_public_url(current)
                    continue
                return FetchResult(resp.status_code, resp.text[:500_000])
            return FetchResult(None, "", error="too many redirects")
    except (UnsafeUrl, httpx.HTTPError, OSError, ValueError) as exc:
        return FetchResult(None, "", error=type(exc).__name__)


_TAGS = re.compile(r"<[^>]+>")


def _visible_text(html: str) -> str:
    return " ".join(_TAGS.sub(" ", html).casefold().split())


def _demo_fetch(db: Session, f: ExposureFinding) -> FetchResult:
    """Demo findings live on .example domains: simulate the site complying once a request was submitted."""
    req = db.scalar(select(RemovalRequest).where(RemovalRequest.finding_id == f.id, RemovalRequest.submitted_at.is_not(None)))
    if req:
        return FetchResult(404, "", simulated=True)
    return FetchResult(200, f.description or "", simulated=True)


def recheck_finding(db: Session, f: ExposureFinding) -> dict:
    src = db.scalar(select(MonitoredSource).where(MonitoredSource.finding_id == f.id))
    res = _demo_fetch(db, f) if f.is_demo else fetch_url(f.source_url)
    ts = now()
    result = {"finding_id": str(f.id), "status": res.status, "simulated": res.simulated}
    if res.status is None:
        result["error"] = res.error
        if src:
            src.last_checked_at, src.next_check_at = ts, ts + timedelta(days=1)
        return result
    text = _visible_text(res.text)
    content_hash = sha256_hex(text) if text else None
    cipher = get_cipher()
    present = None
    if text:
        idents = db.scalars(select(PersonalIdentifier).where(PersonalIdentifier.id.in_(
            [uuid.UUID(i) for i in (f.matched_identifier_ids or [])]))).all()  # fmt: skip
        values = [cipher.decrypt(i.value_enc, f"personal_identifiers.value:{i.owner_id}") for i in idents if i.value_enc]
        present = any(" ".join(v.casefold().split()) in text for v in values) if values else None
    gone = res.status in (404, 410) or present is False
    db.add(ExposureEvidence(finding_id=f.id, owner_id=f.owner_id, kind="recheck", captured_at=ts, http_status=res.status,
                            content_hash=content_hash, meta={"simulated": res.simulated, "identifiers_present": present}))  # fmt: skip
    if src:
        src.last_checked_at, src.last_status, src.identifiers_present = ts, res.status, present
        src.consecutive_gone = src.consecutive_gone + 1 if gone else 0
        src.last_content_hash = content_hash
        src.next_check_at = ts + timedelta(days=7)
    f.http_status, f.last_verified_at = res.status, ts
    if gone:
        _on_content_gone(db, f, res)
        result["gone"] = True
    elif f.content_hash and content_hash and content_hash != f.content_hash and f.status in (FindingStatus.confirmed, FindingStatus.new):
        f.status = FindingStatus.modified
        result["modified"] = True
    if content_hash:
        f.content_hash = content_hash
    return result


ARCHIVE_GUIDANCE = [
    "The Internet Archive keeps its own copies of web pages, separately from the website. Removing the original page "
    "does not remove the archived copy.",
    "Open the archived copy to see what it shows. If it exposes your personal information, the Internet Archive's "
    "help page says to email info@archive.org with the link(s), the time period you want excluded, the period you "
    "controlled the site (if you did), and any other helpful information.",
    "Fill in the bracketed parts of the draft below and send it from your own email. The Internet Archive reviews "
    "each request and does not guarantee the outcome.",
]


def archive_status(f: ExposureFinding) -> dict:
    """Whether the Internet Archive holds a copy of this finding's page. Never raises."""
    from app.core.errors import ProviderError
    from app.providers.archive import HELP_URL, INTIMATE_IMAGES_URL, SOURCE, removal_draft
    from app.providers.registry import get_archive

    out: dict = {"source": SOURCE, "help_url": HELP_URL, "intimate_images_url": INTIMATE_IMAGES_URL,
                 "guidance": ARCHIVE_GUIDANCE, "checked_at": now().isoformat(), "draft": None,
                 "archived": None, "snapshot_url": None, "captured_at": None}  # fmt: skip
    if f.is_demo:
        return out | {"note": "Demo data is not checked against the archive."}
    archive = get_archive()
    if archive is None:
        return out | {"note": "Archive checks are switched off on this site."}
    try:
        snap = archive.closest(f.source_url)
    except ProviderError as exc:
        return out | {"error": exc.message}
    if snap is None:
        return out | {"archived": False}
    return out | {"archived": True, **snap, "draft": removal_draft(f.source_url, snap["snapshot_url"])}


def _warn_if_archived(db: Session, f: ExposureFinding) -> None:
    st = archive_status(f)
    if st.get("archived"):
        raise_alert(db, f.owner_id, f.profile_id, AlertType.removal_update, Severity.low,
                    f"An archived copy of the page on {f.domain} may still exist",
                    "The page is gone from the website, but the Internet Archive has a copy from "
                    f"{(st.get('captured_at') or '')[:10] or 'an earlier date'}. Review it and request removal if it "
                    "shows your personal information.",
                    dedupe_key=f"archive:{f.id}", related={"finding_id": str(f.id), "snapshot_url": st["snapshot_url"]})  # fmt: skip


def _on_content_gone(db: Session, f: ExposureFinding, res: FetchResult) -> None:
    from app.modules.removal.service import transition

    reqs = db.scalars(select(RemovalRequest).where(RemovalRequest.finding_id == f.id, RemovalRequest.status.in_(
        [S.submitted, S.delivered, S.acknowledged, S.verification_required, S.under_review, S.approved,
         S.partially_fulfilled, S.no_response, S.escalation_required]))).all()  # fmt: skip
    note = (f"Re-check: page returned HTTP {res.status}" if res.status in (404, 410) else
            "Re-check: your details no longer appear on the page") + (" (simulated for demo data)" if res.simulated else "")
    for r in reqs:
        transition(db, r, S.removal_verified, "system", note, http_status=res.status, simulated=res.simulated)
        notify(db, r.owner_id, "Removal verified", f"Your information is no longer shown at {f.domain}.",
               link=f"/app/requests/{r.id}")  # fmt: skip
    if reqs or f.status in (FindingStatus.removal_requested,):
        f.status = FindingStatus.removed
        _warn_if_archived(db, f)


def recheck_profile(db: Session, profile: IdentityProfile, limit: int = 50) -> dict:
    findings = db.scalars(select(ExposureFinding).where(
        ExposureFinding.profile_id == profile.id,
        ExposureFinding.status.in_([FindingStatus.confirmed, FindingStatus.removal_requested, FindingStatus.modified,
                                    FindingStatus.reappeared, FindingStatus.new]),
    ).order_by(ExposureFinding.last_verified_at.asc().nulls_first()).limit(limit)).all()  # fmt: skip
    results = [recheck_finding(db, f) for f in findings]
    db.commit()
    return {"checked": len(results), "gone": sum(1 for r in results if r.get("gone"))}


# ───────── deadlines (FR-REM-10) ─────────
def sweep_deadlines(db: Session) -> int:
    from app.modules.removal.service import transition

    overdue = db.scalars(select(RemovalRequest).where(
        RemovalRequest.due_at < now(), RemovalRequest.status.in_([S.submitted, S.delivered, S.acknowledged]))).all()  # fmt: skip
    for r in overdue:
        transition(db, r, S.no_response, "system", "The response deadline passed without a reply. You can send a follow-up or escalate.")
        raise_alert(db, r.owner_id, r.profile_id, AlertType.deadline, Severity.low, "A removal request is overdue",
                    "An organisation hasn't responded within the legal deadline. You can send a follow-up or complain to the regulator.",
                    dedupe_key=f"deadline:{r.id}:{r.follow_up_count}", related={"request_id": str(r.id)})  # fmt: skip
    db.commit()
    return len(overdue)


# ───────── scheduler ─────────
def due_schedules(db: Session, limit: int = 200) -> list[MonitoringSchedule]:
    return list(db.scalars(select(MonitoringSchedule).where(
        MonitoringSchedule.enabled.is_(True), MonitoringSchedule.next_run_at <= now()).limit(limit)))  # fmt: skip


def run_schedule(db: Session, sched: MonitoringSchedule) -> dict:
    profile = db.get(IdentityProfile, sched.profile_id)
    if not profile or profile.deleted_at:
        sched.enabled = False
        db.commit()
        return {"skipped": "profile deleted"}
    result: dict
    try:
        if sched.kind == ScheduleKind.breach_check:
            from app.modules.breach.service import check_profile

            result = check_profile(db, profile)
        elif sched.kind == ScheduleKind.url_recheck:
            result = recheck_profile(db, profile)
        else:
            from app.db.models import ScanJob
            from app.modules.discovery.service import run_scan

            job = ScanJob(owner_id=profile.owner_id, profile_id=profile.id, trigger="scheduled", scope=["web", "news"])
            db.add(job)
            db.commit()
            job = run_scan(db, job)
            result = {"scan_job_id": str(job.id), "new": job.findings_new}
    except Exception as exc:  # noqa: BLE001 - keep the scheduler alive; record the failure
        db.rollback()
        logger.exception("scheduled run failed")
        result = {"error": type(exc).__name__}
    sched = db.get(MonitoringSchedule, sched.id)
    sched.last_run_at, sched.last_result = now(), result
    sched.next_run_at = now() + timedelta(hours=sched.interval_hours)
    db.commit()
    return result
