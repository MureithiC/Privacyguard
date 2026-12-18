"""News & online mentions (Module C): mention records, assessment and allowed actions (FR-NEWS-1..4)."""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import ExposureFinding, NewsMention
from app.modules.common import now
from app.providers.search.base import RawResult

ASSESSMENTS = {
    "personal_exposure": ["erasure", "remove_contact_info", "anonymisation", "deindexing"],
    "inaccurate": ["rectification", "deindexing"],
    "outdated": ["outdated_removal", "anonymisation", "deindexing"],
    "potentially_unlawful": ["erasure", "deindexing", "rectification"],
    # Journalism: Art. 85 GDPR / Art. 17(3)(a); s.52 Kenya DPA. Do not default to erasure.
    "public_interest": ["rectification", "deindexing"],
    "historical": ["anonymisation", "deindexing", "rectification"],
    "unassessed": ["rectification", "deindexing", "anonymisation"],
}

GUIDANCE = {
    "public_interest": "This looks like public-interest journalism. Publishers can usually rely on journalistic "
    "exemptions, so erasure is unlikely. You can still ask for factual errors to be corrected or, in some "
    "jurisdictions, for search engines to stop showing it for your name.",
    "historical": "Older reporting can stay online as a historical record. Asking for your name to be anonymised "
    "or the article de-indexed is often more successful than deletion.",
    "outdated": "If the information is no longer accurate or relevant, many laws support removal or de-indexing.",
    "inaccurate": "You have a strong basis to request correction of inaccurate personal data.",
    "potentially_unlawful": "If content may be defamatory or unlawful, consider legal advice. A privacy request can run alongside.",
    "personal_exposure": "The article exposes personal details (e.g. contact information) that are not needed for the story.",
    "unassessed": "Tell us what kind of content this is so we can suggest the right request.",
}


def system_assessment(r: RawResult | None, exposed_types: list[str]) -> str:
    contact_exposed = any(t in exposed_types for t in ("email", "phone", "street_address", "address"))
    if contact_exposed:
        return "personal_exposure"
    if r and r.published_at and r.published_at < now() - timedelta(days=365 * 5):
        return "historical"
    return "unassessed"


def upsert_news_mention(db: Session, finding: ExposureFinding, r: RawResult) -> NewsMention:
    m = db.scalar(select(NewsMention).where(NewsMention.finding_id == finding.id))
    if m is None:
        m = NewsMention(finding_id=finding.id, owner_id=finding.owner_id)
        db.add(m)
    m.publisher = r.site_name or finding.domain
    m.author = r.author
    m.published_at = r.published_at
    m.context_snippet = (r.snippet or "")[:600]
    if m.assessment_source != "user":
        m.assessment = system_assessment(r, finding.exposed_types)
    m.available_actions = ASSESSMENTS[m.assessment]
    finding.eligibility = {**(finding.eligibility or {}), "suggested_types": m.available_actions,
                           "reason": GUIDANCE[m.assessment]}  # fmt: skip
    return m


def set_user_assessment(db: Session, finding: ExposureFinding, assessment: str) -> NewsMention:
    m = db.scalar(select(NewsMention).where(NewsMention.finding_id == finding.id))
    if m is None:
        m = NewsMention(finding_id=finding.id, owner_id=finding.owner_id, publisher=finding.site_name)
        db.add(m)
    m.assessment, m.assessment_source = assessment, "user"
    m.available_actions = ASSESSMENTS[assessment]
    finding.eligibility = {**(finding.eligibility or {}), "suggested_types": m.available_actions,
                           "reason": GUIDANCE[assessment]}  # fmt: skip
    return m
