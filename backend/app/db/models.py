"""PrivacyGuard relational schema.

Encrypted columns end in `_enc` (AES-256-GCM, see app.core.crypto); `_fp` columns are keyed
HMAC fingerprints used for uniqueness and lookups without decryption.
"""

from __future__ import annotations

import enum
import uuid
from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, IdMixin, SoftDeleteMixin, TimestampMixin


def _enum(e: type[enum.Enum], name: str):
    return Enum(e, name=name, values_callable=lambda x: [i.value for i in x], native_enum=False, length=40)


# ───────────────────────────── enums ─────────────────────────────
class IdentifierType(str, enum.Enum):
    full_name = "full_name"
    alias = "alias"
    previous_name = "previous_name"
    professional_name = "professional_name"
    email = "email"
    phone = "phone"
    username = "username"
    social_handle = "social_handle"
    website = "website"
    address = "address"
    employer = "employer"
    location = "location"


VERIFIABLE_TYPES = {IdentifierType.email, IdentifierType.phone}


class VerificationStatus(str, enum.Enum):
    unverified = "unverified"
    pending = "pending"
    verified = "verified"
    self_declared = "self_declared"


class ContentCategory(str, enum.Enum):
    search_result = "search_result"
    news = "news"
    blog = "blog"
    directory = "directory"
    people_search = "people_search"
    data_broker = "data_broker"
    social_media = "social_media"
    forum = "forum"
    public_record = "public_record"
    other = "other"


class FindingKind(str, enum.Enum):
    web = "web"
    news = "news"


class FindingStatus(str, enum.Enum):
    new = "new"
    confirmed = "confirmed"
    rejected = "rejected"  # "not me"
    removal_requested = "removal_requested"
    removed = "removed"
    modified = "modified"
    reappeared = "reappeared"


class ScanStatus(str, enum.Enum):
    queued = "queued"
    running = "running"
    completed = "completed"
    partial = "partial"
    failed = "failed"


class RequestType(str, enum.Enum):
    erasure = "erasure"
    remove_contact_info = "remove_contact_info"
    rectification = "rectification"
    anonymisation = "anonymisation"
    restriction = "restriction"
    objection = "objection"
    deindexing = "deindexing"
    outdated_removal = "outdated_removal"
    data_broker_opt_out = "data_broker_opt_out"
    access = "access"


class RequestStatus(str, enum.Enum):
    draft = "draft"
    awaiting_approval = "awaiting_approval"
    ready_to_submit = "ready_to_submit"
    submitted = "submitted"
    delivered = "delivered"
    acknowledged = "acknowledged"
    verification_required = "verification_required"
    under_review = "under_review"
    approved = "approved"
    rejected = "rejected"
    partially_fulfilled = "partially_fulfilled"
    removal_verified = "removal_verified"
    no_response = "no_response"
    escalation_required = "escalation_required"
    closed = "closed"


class SubmissionChannel(str, enum.Enum):
    email = "email"
    portal = "portal"
    api = "api"
    web_form = "web_form"
    manual = "manual"


class Severity(str, enum.Enum):
    informational = "informational"
    low = "low"
    medium = "medium"
    high = "high"
    critical = "critical"


class AlertType(str, enum.Enum):
    breach = "breach"
    new_exposure = "new_exposure"
    reappearance = "reappearance"
    removal_update = "removal_update"
    deadline = "deadline"
    account_security = "account_security"


class AlertStatus(str, enum.Enum):
    active = "active"
    acknowledged = "acknowledged"
    resolved = "resolved"


class ScheduleKind(str, enum.Enum):
    rescan = "rescan"
    breach_check = "breach_check"
    url_recheck = "url_recheck"


class ConsentPurpose(str, enum.Enum):
    terms = "terms"
    privacy_policy = "privacy_policy"
    discovery_processing = "discovery_processing"
    breach_monitoring = "breach_monitoring"
    authorised_agent = "authorised_agent"
    marketing = "marketing"
    request_approval = "request_approval"


# ───────────────────────────── identity & accounts ─────────────────────────────
class User(IdMixin, TimestampMixin, SoftDeleteMixin, Base):
    __tablename__ = "users"

    email_enc: Mapped[str] = mapped_column(Text)
    email_fp: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    password_hash: Mapped[str] = mapped_column(String(255))
    display_name: Mapped[str | None] = mapped_column(String(120))
    role: Mapped[str] = mapped_column(String(20), default="user")  # user | reviewer | admin
    country: Mapped[str | None] = mapped_column(String(2))
    region: Mapped[str | None] = mapped_column(String(6))  # ISO 3166-2 e.g. US-CA, CA-QC
    locale: Mapped[str] = mapped_column(String(10), default="en")
    timezone: Mapped[str] = mapped_column(String(64), default="UTC")
    mfa_secret_enc: Mapped[str | None] = mapped_column(Text)
    mfa_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    notification_prefs: Mapped[dict] = mapped_column(default=lambda: {"email": True, "in_app": True})
    plan_code: Mapped[str] = mapped_column(String(20), ForeignKey("subscription_plans.code"), default="free")
    failed_logins: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    purge_after: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    profiles: Mapped[list[IdentityProfile]] = relationship(back_populates="owner")


class Session(IdMixin, Base):
    __tablename__ = "sessions"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    csrf_token: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    user_agent: Mapped[str | None] = mapped_column(String(255))
    ip_hmac: Mapped[str | None] = mapped_column(String(64))


class IdentityProfile(IdMixin, TimestampMixin, SoftDeleteMixin, Base):
    __tablename__ = "identity_profiles"

    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    label: Mapped[str] = mapped_column(String(80))
    relationship_to_owner: Mapped[str] = mapped_column(String(30), default="self")  # self | child | spouse | ...
    authority_basis: Mapped[str | None] = mapped_column(String(200))  # recorded authority for non-self profiles
    country: Mapped[str | None] = mapped_column(String(2))
    region: Mapped[str | None] = mapped_column(String(6))
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False)

    owner: Mapped[User] = relationship(back_populates="profiles")
    identifiers: Mapped[list[PersonalIdentifier]] = relationship(back_populates="profile")


class PersonalIdentifier(IdMixin, TimestampMixin, SoftDeleteMixin, Base):
    __tablename__ = "personal_identifiers"
    __table_args__ = (UniqueConstraint("profile_id", "value_fp", name="uq_identifier_profile_value"),)

    profile_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("identity_profiles.id", ondelete="CASCADE"), index=True)
    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    type: Mapped[IdentifierType] = mapped_column(_enum(IdentifierType, "identifier_type"))
    value_enc: Mapped[str] = mapped_column(Text)
    value_fp: Mapped[str] = mapped_column(String(64), index=True)
    display_hint: Mapped[str] = mapped_column(String(80))  # masked, e.g. "j***@gmail.com"
    label: Mapped[str | None] = mapped_column(String(60))
    verification_status: Mapped[VerificationStatus] = mapped_column(
        _enum(VerificationStatus, "verification_status"), default=VerificationStatus.unverified
    )
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    use_for_discovery: Mapped[bool] = mapped_column(Boolean, default=True)
    use_for_monitoring: Mapped[bool] = mapped_column(Boolean, default=True)

    profile: Mapped[IdentityProfile] = relationship(back_populates="identifiers")


class IdentifierVerification(IdMixin, Base):
    __tablename__ = "identifier_verifications"

    identifier_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("personal_identifiers.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    purpose: Mapped[str] = mapped_column(String(30))  # identifier | account_email
    channel: Mapped[str] = mapped_column(String(10))  # email | sms
    code_hash: Mapped[str] = mapped_column(String(64))
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ConsentRecord(IdMixin, Base):
    __tablename__ = "consent_records"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    profile_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("identity_profiles.id", ondelete="CASCADE"))
    purpose: Mapped[ConsentPurpose] = mapped_column(_enum(ConsentPurpose, "consent_purpose"))
    granted: Mapped[bool] = mapped_column(Boolean)
    document_version: Mapped[str] = mapped_column(String(80))
    evidence_hash: Mapped[str | None] = mapped_column(String(64))  # e.g. hash of approved request text
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


# ───────────────────────────── discovery ─────────────────────────────
class DiscoveryProvider(IdMixin, TimestampMixin, Base):
    __tablename__ = "discovery_providers"

    code: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(80))
    kind: Mapped[str] = mapped_column(String(20))  # search | news | breach
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    terms_url: Mapped[str | None] = mapped_column(String(500))
    rate_limit_per_minute: Mapped[int | None] = mapped_column(Integer)
    config: Mapped[dict] = mapped_column(default=dict)


class ScanJob(IdMixin, TimestampMixin, Base):
    __tablename__ = "scan_jobs"

    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    profile_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("identity_profiles.id", ondelete="CASCADE"), index=True)
    trigger: Mapped[str] = mapped_column(String(20), default="manual")  # manual | scheduled
    status: Mapped[ScanStatus] = mapped_column(_enum(ScanStatus, "scan_status"), default=ScanStatus.queued)
    scope: Mapped[list] = mapped_column(default=lambda: ["web", "news"])
    queries_planned: Mapped[int] = mapped_column(Integer, default=0)
    results_seen: Mapped[int] = mapped_column(Integer, default=0)
    findings_new: Mapped[int] = mapped_column(Integer, default=0)
    findings_updated: Mapped[int] = mapped_column(Integer, default=0)
    provider_errors: Mapped[list] = mapped_column(default=list)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Organisation(IdMixin, TimestampMixin, Base):
    __tablename__ = "organisations"

    name: Mapped[str] = mapped_column(String(200))
    primary_domain: Mapped[str] = mapped_column(String(253), unique=True)
    other_domains: Mapped[list] = mapped_column(default=list)
    country: Mapped[str | None] = mapped_column(String(2))
    region: Mapped[str | None] = mapped_column(String(6))
    category: Mapped[ContentCategory] = mapped_column(
        _enum(ContentCategory, "content_category"), default=ContentCategory.other
    )
    targets_markets: Mapped[list] = mapped_column(default=list)  # ISO countries it offers services to
    is_ccpa_business: Mapped[bool | None] = mapped_column(Boolean)
    is_journalistic: Mapped[bool] = mapped_column(Boolean, default=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    notes: Mapped[str | None] = mapped_column(Text)

    contacts: Mapped[list[PrivacyContact]] = relationship(back_populates="organisation")


class PrivacyContact(IdMixin, TimestampMixin, Base):
    __tablename__ = "privacy_contacts"
    __table_args__ = (
        CheckConstraint(
            "(verified_at IS NULL) OR (source_url IS NOT NULL)", name="verified_contact_has_source"
        ),
    )

    organisation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), index=True)
    channel: Mapped[SubmissionChannel] = mapped_column(_enum(SubmissionChannel, "submission_channel"))
    value: Mapped[str] = mapped_column(String(500))  # email address or portal/form URL (business data, not PII)
    purpose: Mapped[str] = mapped_column(String(40), default="privacy")  # privacy | dpo | opt_out | deindex
    source_url: Mapped[str | None] = mapped_column(String(500))  # where it was published officially
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    verified_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    instructions: Mapped[str | None] = mapped_column(Text)
    active: Mapped[bool] = mapped_column(Boolean, default=True)

    organisation: Mapped[Organisation] = relationship(back_populates="contacts")


class ExposureFinding(IdMixin, TimestampMixin, Base):
    __tablename__ = "exposure_findings"
    __table_args__ = (
        UniqueConstraint("profile_id", "url_fp", name="uq_finding_profile_url"),
        Index("ix_findings_owner_status", "owner_id", "status"),
        Index("ix_findings_exposure_fp", "profile_id", "exposure_fp"),
    )

    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    profile_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("identity_profiles.id", ondelete="CASCADE"), index=True)
    scan_job_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("scan_jobs.id", ondelete="SET NULL"))
    organisation_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("organisations.id", ondelete="SET NULL"))
    provider_code: Mapped[str] = mapped_column(String(40))
    kind: Mapped[FindingKind] = mapped_column(_enum(FindingKind, "finding_kind"), default=FindingKind.web)
    source_url: Mapped[str] = mapped_column(Text)
    url_fp: Mapped[str] = mapped_column(String(64))
    domain: Mapped[str] = mapped_column(String(253), index=True)
    site_name: Mapped[str | None] = mapped_column(String(200))
    title: Mapped[str | None] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text)
    category: Mapped[ContentCategory] = mapped_column(_enum(ContentCategory, "content_category"))
    exposed_types: Mapped[list] = mapped_column(default=list)  # IdentifierType values / generic types
    matched_identifier_ids: Mapped[list] = mapped_column(default=list)
    exposure_fp: Mapped[str | None] = mapped_column(String(64))
    confidence: Mapped[float] = mapped_column(Float)
    confidence_band: Mapped[str] = mapped_column(String(10))  # possible | likely | strong
    match_reasons: Mapped[list] = mapped_column(default=list)
    status: Mapped[FindingStatus] = mapped_column(_enum(FindingStatus, "finding_status"), default=FindingStatus.new)
    eligibility: Mapped[dict] = mapped_column(default=dict)  # {eligible, reason, suggested_types}
    recommended_action: Mapped[str | None] = mapped_column(String(200))
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    reappearance_of_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("exposure_findings.id", ondelete="SET NULL"))
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    content_hash: Mapped[str | None] = mapped_column(String(64))
    http_status: Mapped[int | None] = mapped_column(Integer)
    user_note: Mapped[str | None] = mapped_column(Text)


class ExposureEvidence(IdMixin, Base):
    __tablename__ = "exposure_evidence"

    finding_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("exposure_findings.id", ondelete="CASCADE"), index=True)
    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(30))  # snippet | recheck | screenshot | removal_check
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    http_status: Mapped[int | None] = mapped_column(Integer)
    content_hash: Mapped[str | None] = mapped_column(String(64))
    snippet_enc: Mapped[str | None] = mapped_column(Text)  # may contain personal data → encrypted
    object_key: Mapped[str | None] = mapped_column(String(500))  # S3 key for screenshots (SSE-KMS)
    meta: Mapped[dict] = mapped_column(default=dict)


class NewsMention(IdMixin, TimestampMixin, Base):
    __tablename__ = "news_mentions"

    finding_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("exposure_findings.id", ondelete="CASCADE"), unique=True
    )
    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    publisher: Mapped[str | None] = mapped_column(String(200))
    author: Mapped[str | None] = mapped_column(String(200))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    context_snippet: Mapped[str | None] = mapped_column(Text)
    assessment: Mapped[str] = mapped_column(String(40), default="unassessed")
    # personal_exposure | inaccurate | outdated | potentially_unlawful | public_interest | historical | unassessed
    assessment_source: Mapped[str] = mapped_column(String(10), default="system")  # system | user
    available_actions: Mapped[list] = mapped_column(default=list)


class MonitoredSource(IdMixin, TimestampMixin, Base):
    __tablename__ = "monitored_sources"
    __table_args__ = (UniqueConstraint("finding_id", name="uq_monitored_finding"),)

    finding_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("exposure_findings.id", ondelete="CASCADE"))
    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    url: Mapped[str] = mapped_column(Text)
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_status: Mapped[int | None] = mapped_column(Integer)
    last_content_hash: Mapped[str | None] = mapped_column(String(64))
    identifiers_present: Mapped[bool | None] = mapped_column(Boolean)
    consecutive_gone: Mapped[int] = mapped_column(Integer, default=0)
    next_check_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)


# ───────────────────────────── legal ─────────────────────────────
class JurisdictionRule(IdMixin, TimestampMixin, Base):
    __tablename__ = "jurisdiction_rules"
    __table_args__ = (UniqueConstraint("framework_code", "version", name="uq_rule_framework_version"),)

    framework_code: Mapped[str] = mapped_column(String(20), index=True)  # GDPR, UK_GDPR, KE_DPA ...
    version: Mapped[int] = mapped_column(Integer, default=1)
    jurisdiction: Mapped[str] = mapped_column(String(80))
    legislation: Mapped[str] = mapped_column(String(200))
    definition: Mapped[dict] = mapped_column()  # rights, conditions, deadlines, exemptions, authority, links
    last_reviewed: Mapped[date] = mapped_column(Date)
    reviewed_by: Mapped[str | None] = mapped_column(String(120))
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class LegalRequestTemplate(IdMixin, TimestampMixin, Base):
    __tablename__ = "legal_request_templates"
    __table_args__ = (
        UniqueConstraint("framework_code", "request_type", "locale", "version", name="uq_template_key"),
    )

    framework_code: Mapped[str] = mapped_column(String(20))  # or GENERIC
    request_type: Mapped[RequestType] = mapped_column(_enum(RequestType, "request_type"))
    locale: Mapped[str] = mapped_column(String(10), default="en")
    version: Mapped[int] = mapped_column(Integer, default=1)
    subject_template: Mapped[str] = mapped_column(Text)
    body_template: Mapped[str] = mapped_column(Text)
    last_reviewed: Mapped[date] = mapped_column(Date)
    active: Mapped[bool] = mapped_column(Boolean, default=True)


# ───────────────────────────── removal ─────────────────────────────
class RemovalRequest(IdMixin, TimestampMixin, Base):
    __tablename__ = "removal_requests"
    __table_args__ = (
        Index(
            "uq_open_request_per_finding_type",
            "finding_id",
            "request_type",
            unique=True,
            postgresql_where="status NOT IN ('closed','rejected','removal_verified')",
        ),
    )

    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    profile_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("identity_profiles.id", ondelete="CASCADE"), index=True)
    finding_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("exposure_findings.id", ondelete="CASCADE"), index=True)
    organisation_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("organisations.id", ondelete="SET NULL"))
    contact_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("privacy_contacts.id", ondelete="SET NULL"))
    template_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("legal_request_templates.id", ondelete="SET NULL"))
    request_type: Mapped[RequestType] = mapped_column(_enum(RequestType, "request_type"))
    channel: Mapped[SubmissionChannel] = mapped_column(_enum(SubmissionChannel, "submission_channel"))
    status: Mapped[RequestStatus] = mapped_column(
        _enum(RequestStatus, "request_status"), default=RequestStatus.draft, index=True
    )
    recipient: Mapped[str | None] = mapped_column(String(500))
    subject_enc: Mapped[str] = mapped_column(Text)
    body_enc: Mapped[str] = mapped_column(Text)
    legal_basis: Mapped[dict] = mapped_column(default=dict)  # engine output snapshot
    framework_codes: Mapped[list] = mapped_column(default=list)
    approval_hash: Mapped[str | None] = mapped_column(String(64))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    submission_idempotency_key: Mapped[str | None] = mapped_column(String(80), unique=True)
    submission_evidence: Mapped[dict] = mapped_column(default=dict)
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    follow_up_count: Mapped[int] = mapped_column(Integer, default=0)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class RemovalRequestEvent(IdMixin, Base):
    __tablename__ = "removal_request_events"

    request_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("removal_requests.id", ondelete="CASCADE"), index=True)
    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    event_type: Mapped[str] = mapped_column(String(40))  # status_change | edited | submission_failed | note | ...
    from_status: Mapped[str | None] = mapped_column(String(40))
    to_status: Mapped[str | None] = mapped_column(String(40))
    actor: Mapped[str] = mapped_column(String(20))  # user | system | organisation
    note: Mapped[str | None] = mapped_column(Text)
    data: Mapped[dict] = mapped_column(default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


# ───────────────────────────── breach ─────────────────────────────
class BreachEvent(IdMixin, TimestampMixin, Base):
    __tablename__ = "breach_events"
    __table_args__ = (UniqueConstraint("provider_code", "provider_ref", name="uq_breach_provider_ref"),)

    provider_code: Mapped[str] = mapped_column(String(40))
    provider_ref: Mapped[str] = mapped_column(String(200))  # HIBP "Name"
    title: Mapped[str] = mapped_column(String(200))
    domain: Mapped[str | None] = mapped_column(String(253))
    breach_date: Mapped[date | None] = mapped_column(Date)
    added_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    pwn_count: Mapped[int | None] = mapped_column(Integer)
    data_classes: Mapped[list] = mapped_column(default=list)
    description: Mapped[str | None] = mapped_column(Text)  # provider HTML stripped to text
    is_verified: Mapped[bool] = mapped_column(Boolean, default=True)
    is_sensitive: Mapped[bool] = mapped_column(Boolean, default=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)


class BreachFinding(IdMixin, TimestampMixin, Base):
    __tablename__ = "breach_findings"
    __table_args__ = (UniqueConstraint("identifier_id", "breach_event_id", name="uq_breach_finding"),)

    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    profile_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("identity_profiles.id", ondelete="CASCADE"), index=True)
    identifier_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("personal_identifiers.id", ondelete="CASCADE"))
    breach_event_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("breach_events.id", ondelete="CASCADE"))
    severity: Mapped[Severity] = mapped_column(_enum(Severity, "severity"))
    first_detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    breach: Mapped[BreachEvent] = relationship()


# ───────────────────────────── alerts & notifications ─────────────────────────────
class SecurityAlert(IdMixin, TimestampMixin, Base):
    __tablename__ = "security_alerts"
    __table_args__ = (UniqueConstraint("owner_id", "dedupe_key", name="uq_alert_dedupe"),)

    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    profile_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("identity_profiles.id", ondelete="CASCADE"))
    type: Mapped[AlertType] = mapped_column(_enum(AlertType, "alert_type"))
    severity: Mapped[Severity] = mapped_column(_enum(Severity, "severity"))
    title: Mapped[str] = mapped_column(String(200))
    message: Mapped[str] = mapped_column(Text)
    status: Mapped[AlertStatus] = mapped_column(_enum(AlertStatus, "alert_status"), default=AlertStatus.active)
    dedupe_key: Mapped[str] = mapped_column(String(120))
    related: Mapped[dict] = mapped_column(default=dict)  # {breach_finding_id | finding_id | request_id}
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    actions: Mapped[list[RemediationAction]] = relationship(back_populates="alert", order_by="RemediationAction.position")


class RemediationAction(IdMixin, TimestampMixin, Base):
    __tablename__ = "remediation_actions"

    alert_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("security_alerts.id", ondelete="CASCADE"), index=True)
    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    code: Mapped[str] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(String(200))
    position: Mapped[int] = mapped_column(Integer, default=0)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    alert: Mapped[SecurityAlert] = relationship(back_populates="actions")


class MonitoringSchedule(IdMixin, TimestampMixin, Base):
    __tablename__ = "monitoring_schedules"
    __table_args__ = (UniqueConstraint("profile_id", "kind", name="uq_schedule_profile_kind"),)

    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    profile_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("identity_profiles.id", ondelete="CASCADE"))
    kind: Mapped[ScheduleKind] = mapped_column(_enum(ScheduleKind, "schedule_kind"))
    interval_hours: Mapped[int] = mapped_column(Integer)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    next_run_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_result: Mapped[dict] = mapped_column(default=dict)


class Notification(IdMixin, Base):
    __tablename__ = "notifications"

    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    channel: Mapped[str] = mapped_column(String(10))  # in_app | email | push
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text)
    link: Mapped[str | None] = mapped_column(String(300))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error: Mapped[str | None] = mapped_column(String(300))


# ───────────────────────────── billing ─────────────────────────────
class SubscriptionPlan(Base):
    __tablename__ = "subscription_plans"

    code: Mapped[str] = mapped_column(String(20), primary_key=True)
    name: Mapped[str] = mapped_column(String(60))
    prices: Mapped[dict] = mapped_column(default=dict)  # {"USD": 700, "EUR": 650, "KES": 90000} minor units/month
    entitlements: Mapped[dict] = mapped_column(default=dict)
    position: Mapped[int] = mapped_column(Integer, default=0)
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class Payment(IdMixin, TimestampMixin, Base):
    __tablename__ = "payments"
    __table_args__ = (UniqueConstraint("provider", "provider_ref", name="uq_payment_provider_ref"),)

    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    plan_code: Mapped[str] = mapped_column(ForeignKey("subscription_plans.code"))
    provider: Mapped[str] = mapped_column(String(20))  # stripe
    provider_ref: Mapped[str] = mapped_column(String(120))  # never card data
    amount_minor: Mapped[int] = mapped_column(Integer)
    currency: Mapped[str] = mapped_column(String(3))
    status: Mapped[str] = mapped_column(String(20))
    period_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    period_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


# ───────────────────────────── audit ─────────────────────────────
class AuditLog(IdMixin, Base):
    __tablename__ = "audit_logs"

    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, index=True)  # no FK: kept after user purge
    action: Mapped[str] = mapped_column(String(60), index=True)
    target_type: Mapped[str | None] = mapped_column(String(40))
    target_id: Mapped[str | None] = mapped_column(String(64))
    ip_hmac: Mapped[str | None] = mapped_column(String(64))
    request_id: Mapped[str | None] = mapped_column(String(64))
    meta: Mapped[dict] = mapped_column(default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
