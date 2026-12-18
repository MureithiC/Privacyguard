"""Removal request engine (Module D)."""

from __future__ import annotations

import uuid
from datetime import timedelta

from fastapi import Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.crypto import get_cipher, sha256_hex
from app.core.errors import AppError, Conflict, NotFound, ProviderError
from app.db.models import (
    ConsentPurpose,
    ConsentRecord,
    ExposureFinding,
    FindingStatus,
    IdentifierType,
    IdentityProfile,
    NewsMention,
    Organisation,
    PersonalIdentifier,
    PrivacyContact,
    RemovalRequest,
    RemovalRequestEvent,
    RequestStatus,
    RequestType,
    SubmissionChannel,
    User,
    VerificationStatus,
)
from app.modules.audit.service import audit
from app.modules.billing.service import enforce
from app.modules.common import now
from app.modules.legal import templates
from app.modules.legal.engine import LegalContext, assess
from app.modules.removal.state import USER_RECORDABLE, check_transition
from app.providers.email.backends import OutgoingEmail
from app.providers.registry import get_mailer

S = RequestStatus
CTX_SUBJ = "removal_requests.subject:{owner}"
CTX_BODY = "removal_requests.body:{owner}"
ACTIONABLE_FINDING = {FindingStatus.confirmed, FindingStatus.removal_requested, FindingStatus.modified,
                      FindingStatus.reappeared, FindingStatus.removed}  # fmt: skip
CONTACT_PURPOSE = {"deindexing": "deindex", "data_broker_opt_out": "opt_out"}


def _decrypt(owner_id, value: str, ctx: str) -> str:
    return get_cipher().decrypt(value, ctx.format(owner=owner_id))


def get_request(db: Session, user: User, request_id: uuid.UUID) -> RemovalRequest:
    r = db.get(RemovalRequest, request_id)
    if not r or r.owner_id != user.id:
        raise NotFound("Removal request not found.")
    return r


def add_event(db: Session, r: RemovalRequest, event_type: str, actor: str, from_s=None, to_s=None, note=None, **data):
    db.add(RemovalRequestEvent(
        request_id=r.id, owner_id=r.owner_id, event_type=event_type, actor=actor,
        from_status=from_s.value if from_s else None, to_status=to_s.value if to_s else None,
        note=note, data=data, created_at=now(),
    ))  # fmt: skip


def transition(db: Session, r: RemovalRequest, target: S, actor: str, note: str | None = None, **data) -> None:
    check_transition(r.status, target)
    prev = r.status
    r.status = target
    if target in (S.removal_verified, S.closed, S.rejected) and not r.resolved_at:
        r.resolved_at = now()
    add_event(db, r, "status_change", actor, prev, target, note, **data)


def approval_hash(r: RemovalRequest) -> str:
    subject = _decrypt(r.owner_id, r.subject_enc, CTX_SUBJ)
    body = _decrypt(r.owner_id, r.body_enc, CTX_BODY)
    return sha256_hex(f"{r.channel.value}\x1f{r.recipient or ''}\x1f{subject}\x1f{body}")


def _verified_contact_email(db: Session, profile: IdentityProfile) -> str | None:
    for i in db.scalars(
        select(PersonalIdentifier).where(
            PersonalIdentifier.profile_id == profile.id, PersonalIdentifier.type == IdentifierType.email,
            PersonalIdentifier.verification_status == VerificationStatus.verified, PersonalIdentifier.deleted_at.is_(None),
        ).order_by(PersonalIdentifier.verified_at)
    ):  # fmt: skip
        return _decrypt(i.owner_id, i.value_enc, "personal_identifiers.value:{owner}")
    return None


def _full_name(db: Session, profile: IdentityProfile) -> str | None:
    i = db.scalar(select(PersonalIdentifier).where(
        PersonalIdentifier.profile_id == profile.id, PersonalIdentifier.type == IdentifierType.full_name,
        PersonalIdentifier.deleted_at.is_(None)))  # fmt: skip
    return _decrypt(i.owner_id, i.value_enc, "personal_identifiers.value:{owner}") if i else None


def resolve_contact(db: Session, org: Organisation | None, request_type: str) -> PrivacyContact | None:
    """FR-REM-3: only contacts verified against an official source are ever used."""
    if not org:
        return None
    contacts = list(db.scalars(select(PrivacyContact).where(
        PrivacyContact.organisation_id == org.id, PrivacyContact.active.is_(True),
        PrivacyContact.verified_at.is_not(None), PrivacyContact.source_url.is_not(None))))  # fmt: skip
    wanted = CONTACT_PURPOSE.get(request_type)
    for c in contacts:
        if wanted and c.purpose == wanted:
            return c
    for c in contacts:
        if c.purpose in ("privacy", "dpo"):
            return c
    return contacts[0] if contacts else None


def create_request(db: Session, user: User, finding_id: uuid.UUID, request_type: RequestType, http: Request | None) -> RemovalRequest:
    f = db.get(ExposureFinding, finding_id)
    if not f or f.owner_id != user.id:
        raise NotFound("Finding not found.")
    if f.status == FindingStatus.rejected:
        raise AppError("You marked this finding as not about you.", code="finding_rejected")
    if f.status not in ACTIONABLE_FINDING:
        raise AppError("Confirm that this finding is about you before requesting removal.", code="confirm_first")
    allowed = set((f.eligibility or {}).get("suggested_types", [])) | {"access"}
    if request_type.value not in allowed:
        raise AppError("This request type isn't suitable for this finding.", code="type_not_suitable",
                       details={"suggested_types": sorted(allowed)})  # fmt: skip
    profile = db.get(IdentityProfile, f.profile_id)
    contact_email = _verified_contact_email(db, profile)
    if not contact_email:
        raise AppError("Verify an email address on this profile first. Organisations will reply to it.", code="verify_email_first")
    existing = db.scalar(select(RemovalRequest).where(
        RemovalRequest.finding_id == f.id, RemovalRequest.request_type == request_type,
        RemovalRequest.status.not_in([S.closed, S.rejected, S.removal_verified])))  # fmt: skip
    if existing:
        raise Conflict("There is already an open request of this type for this finding.", code="duplicate_request",
                       details={"request_id": str(existing.id)})  # fmt: skip
    enforce(db, user, "request")

    org = db.get(Organisation, f.organisation_id) if f.organisation_id else None
    contact = resolve_contact(db, org, request_type.value)
    mention = db.scalar(select(NewsMention).where(NewsMention.finding_id == f.id))
    legal = assess(LegalContext(
        request_type=request_type.value, user_country=profile.country or user.country,
        user_region=profile.region or user.region, org_country=org.country if org else None,
        org_targets_markets=org.targets_markets if org else [], org_is_ccpa_business=org.is_ccpa_business if org else None,
        content_category=f.category.value,
        is_journalism=bool(org and org.is_journalistic) or (mention is not None and mention.assessment in ("public_interest", "historical")),
    ))  # fmt: skip
    primary = legal["applicable"][0] if legal["applicable"] else None
    tpl = templates.find_template(db, legal["template_framework"], request_type.value)
    subject, body = templates.render(tpl, {
        "request_type": request_type.value, "framework_code": primary["code"] if primary else None,
        "organisation": org.name if org else f.domain, "url": f.source_url,
        "data_types": ", ".join(t.replace("_", " ") for t in f.exposed_types) or "my personal information",
        "legal_basis": f"{primary['legislation']}, {primary['article']}" if primary and primary["article"] else None,
        "full_name": _full_name(db, profile) or user.display_name or "[Your name]",
        "contact_email": contact_email, "today": templates.today_str(),
    })  # fmt: skip

    if contact and contact.channel == SubmissionChannel.email and not can_send_email(org):
        # No real email service is configured: the user sends it from their own inbox to the official address.
        channel, recipient = SubmissionChannel.manual, contact.value
    elif contact:
        channel, recipient = contact.channel, contact.value
    else:
        channel, recipient = SubmissionChannel.manual, None
    cipher = get_cipher()
    r = RemovalRequest(
        owner_id=user.id, profile_id=profile.id, finding_id=f.id, organisation_id=org.id if org else None,
        contact_id=contact.id if contact else None, template_id=tpl.id if tpl else None, request_type=request_type,
        channel=channel, recipient=recipient, status=S.draft, subject_enc="", body_enc="",
        legal_basis=legal, framework_codes=[a["code"] for a in legal["applicable"]],
    )  # fmt: skip
    db.add(r)
    db.flush()
    r.subject_enc = cipher.encrypt(subject, CTX_SUBJ.format(owner=user.id))
    r.body_enc = cipher.encrypt(body, CTX_BODY.format(owner=user.id))
    add_event(db, r, "created", "user", None, S.draft, data_finding=str(f.id))
    transition(db, r, S.awaiting_approval, "system", "Draft generated. Review it, then approve.")
    audit(db, "removal.create", user.id, "removal_request", r.id, http, type=request_type.value)
    db.commit()
    return r


def edit_request(db: Session, r: RemovalRequest, subject: str | None, body: str | None) -> RemovalRequest:
    if r.status not in (S.draft, S.awaiting_approval, S.ready_to_submit):
        raise Conflict("A request can only be edited before it is submitted.", code="not_editable")
    cipher = get_cipher()
    changed = False
    if subject is not None and subject != _decrypt(r.owner_id, r.subject_enc, CTX_SUBJ):
        r.subject_enc, changed = cipher.encrypt(subject, CTX_SUBJ.format(owner=r.owner_id)), True
    if body is not None and body != _decrypt(r.owner_id, r.body_enc, CTX_BODY):
        r.body_enc, changed = cipher.encrypt(body, CTX_BODY.format(owner=r.owner_id)), True
    if changed:
        add_event(db, r, "edited", "user")
        if r.status == S.ready_to_submit:  # FR-REM-6: edits invalidate the approval
            r.approval_hash, r.approved_at = None, None
            transition(db, r, S.awaiting_approval, "system", "Edited after approval: please approve again.")
        elif r.status == S.draft:
            transition(db, r, S.awaiting_approval, "system")
    db.commit()
    return r


def approve_request(db: Session, user: User, r: RemovalRequest, http: Request | None) -> RemovalRequest:
    if r.status != S.awaiting_approval:
        raise Conflict("Only a request awaiting approval can be approved.", code="invalid_transition")
    h = approval_hash(r)
    r.approval_hash, r.approved_at = h, now()
    db.add(ConsentRecord(user_id=user.id, profile_id=r.profile_id, purpose=ConsentPurpose.request_approval,
                         granted=True, document_version=f"removal_request:{r.id}", evidence_hash=h, created_at=now()))  # fmt: skip
    transition(db, r, S.ready_to_submit, "user", "Approved by user.", approval_hash=h)
    audit(db, "removal.approve", user.id, "removal_request", r.id, http)
    db.commit()
    return r


def submit_request(
    db: Session, user: User, r: RemovalRequest, idempotency_key: str | None, manual_confirmation: bool, http: Request | None
) -> tuple[RemovalRequest, bool]:
    """Returns (request, replayed). FR-REM-7/8."""
    if idempotency_key:
        prior = db.scalar(select(RemovalRequest).where(RemovalRequest.submission_idempotency_key == idempotency_key))
        if prior:
            if prior.id != r.id or prior.owner_id != user.id:
                raise Conflict("Idempotency key already used for a different request.", code="idempotency_conflict")
            return prior, True
    if r.status != S.ready_to_submit or not r.approval_hash:
        raise Conflict("This request must be approved before it can be submitted.", code="approval_required")
    if approval_hash(r) != r.approval_hash:
        r.approval_hash = None
        transition(db, r, S.awaiting_approval, "system", "Content changed since approval.")
        db.commit()
        raise Conflict("The request changed after you approved it. Please review and approve again.", code="approval_stale")

    subject = _decrypt(r.owner_id, r.subject_enc, CTX_SUBJ)
    body = _decrypt(r.owner_id, r.body_enc, CTX_BODY)
    evidence: dict = {"channel": r.channel.value, "content_sha256": r.approval_hash}
    if r.channel == SubmissionChannel.email:
        contact = db.get(PrivacyContact, r.contact_id) if r.contact_id else None
        if not contact or not contact.verified_at or not contact.active or contact.value != r.recipient:
            raise AppError("The privacy contact is no longer verified. Submit manually instead.", code="contact_unverified")
        profile = db.get(IdentityProfile, r.profile_id)
        reply_to = _verified_contact_email(db, profile)
        try:
            res = get_mailer().send(OutgoingEmail(
                to=r.recipient, subject=subject, body=body, reply_to=reply_to, cc=[reply_to] if reply_to else [],
                headers={"X-PrivacyGuard-Request": str(r.id)},
            ))  # fmt: skip
        except ProviderError as exc:
            add_event(db, r, "submission_failed", "system", note=exc.message, error_code=exc.code)
            audit(db, "removal.submit_failed", user.id, "removal_request", r.id, http)
            db.commit()
            raise
        evidence |= {"message_id": res.message_id, "recipient": r.recipient, "provider": res.provider}
    else:
        if not manual_confirmation:
            raise AppError(
                "This organisation has no verified email channel. Send the request yourself using the guidance, then confirm you have sent it.",
                code="manual_confirmation_required",
            )
        evidence |= {"manual": True, "confirmed_by_user": True}
    ts = now()
    evidence["submitted_at"] = ts.isoformat()
    r.submitted_at, r.submission_evidence = ts, evidence
    r.submission_idempotency_key = idempotency_key or f"auto:{r.id}"
    r.due_at = ts + timedelta(days=int(r.legal_basis.get("response_deadline_days") or 30))
    transition(db, r, S.submitted, "system", "Request sent." if r.channel == SubmissionChannel.email else "Marked as sent by you.", **evidence)
    f = db.get(ExposureFinding, r.finding_id)
    if f and f.status != FindingStatus.removed:
        f.status = FindingStatus.removal_requested
    audit(db, "removal.submit", user.id, "removal_request", r.id, http, channel=r.channel.value)
    db.commit()
    return r, False


def record_status(db: Session, r: RemovalRequest, target: S, note: str | None) -> RemovalRequest:
    if target not in USER_RECORDABLE:
        raise AppError("That status can't be set by hand.", code="invalid_status")
    transition(db, r, target, "user", note)
    if target == S.removal_verified:
        f = db.get(ExposureFinding, r.finding_id)
        if f:
            f.status = FindingStatus.removed
    db.commit()
    return r


def request_out(db: Session, r: RemovalRequest, with_events: bool = False) -> dict:
    org = db.get(Organisation, r.organisation_id) if r.organisation_id else None
    f = db.get(ExposureFinding, r.finding_id)
    contact = db.get(PrivacyContact, r.contact_id) if r.contact_id else None
    out = {
        "id": str(r.id), "finding_id": str(r.finding_id), "profile_id": str(r.profile_id),
        "request_type": r.request_type.value, "status": r.status.value, "channel": r.channel.value,
        "recipient": r.recipient, "organisation": {"name": org.name, "domain": org.primary_domain} if org else None,
        "contact": {"source_url": contact.source_url, "verified_at": contact.verified_at.isoformat() if contact.verified_at else None,
                    "instructions": contact.instructions} if contact else None,
        "finding": {"title": f.title, "url": f.source_url, "domain": f.domain, "is_demo": f.is_demo} if f else None,
        "subject": _decrypt(r.owner_id, r.subject_enc, CTX_SUBJ), "body": _decrypt(r.owner_id, r.body_enc, CTX_BODY),
        "legal_basis": r.legal_basis, "approved_at": r.approved_at.isoformat() if r.approved_at else None,
        "submitted_at": r.submitted_at.isoformat() if r.submitted_at else None,
        "due_at": r.due_at.isoformat() if r.due_at else None, "follow_up_count": r.follow_up_count,
        "submission_evidence": r.submission_evidence, "created_at": r.created_at.isoformat(),
        "updated_at": r.updated_at.isoformat() if r.updated_at else None,
        "manual_guidance": None if r.channel == SubmissionChannel.email else manual_guidance(f, contact),
    }  # fmt: skip
    if with_events:
        events = db.scalars(select(RemovalRequestEvent).where(RemovalRequestEvent.request_id == r.id)
                            .order_by(RemovalRequestEvent.created_at)).all()  # fmt: skip
        out["events"] = [{"id": str(e.id), "event_type": e.event_type, "from_status": e.from_status, "to_status": e.to_status,
                          "actor": e.actor, "note": e.note, "created_at": e.created_at.isoformat()} for e in events]  # fmt: skip
    return out


def can_send_email(org: Organisation | None) -> bool:
    """Real organisations are only emailed through a real email service; demo organisations use the demo outbox."""
    from app.core.config import get_settings

    return get_settings().email_backend in ("smtp", "memory") or bool(org and org.is_demo)  # memory = test double for SMTP


def manual_guidance(f: ExposureFinding | None, contact: PrivacyContact | None) -> list[str]:
    if contact and contact.channel == SubmissionChannel.email:
        src = f" (from {contact.source_url})" if contact.source_url else ""
        return [f"Email the request below from your own email address to their official privacy address: {contact.value}{src}",
                "Use the subject line shown, and keep their reply. Do not send ID unless they explain why they need it.",
                "Come back and click 'I have sent it' so we can track the response deadline."]  # fmt: skip
    if contact:
        return [f"Open the organisation's official privacy request page: {contact.value}",
                "Copy the request text below into their form. Do not upload ID unless they explain why they need it.",
                "Come back and click 'I have sent it' so we can track the deadline."]  # fmt: skip
    domain = f.domain if f else "the website"
    return [
        f"We don't yet have a verified privacy contact for {domain}. We never guess email addresses.",
        f"Look for a 'Privacy policy', 'Do not sell my info', 'Opt out' or 'Contact' link at the bottom of {domain}.",
        "Use the official privacy email or form you find there, and paste the request text below.",
        "Come back and click 'I have sent it' so we can track the response deadline.",
    ]


def send_follow_up(db: Session, user: User, r: RemovalRequest, http: Request | None) -> RemovalRequest:
    if r.status not in (S.no_response, S.submitted, S.delivered, S.acknowledged) or not r.due_at or r.due_at > now():
        raise Conflict("A follow-up can be sent once the response deadline has passed.", code="follow_up_not_due")
    if r.follow_up_count >= 2:
        raise Conflict("You've already sent two follow-ups. Consider escalating to the regulator.", code="follow_up_limit")
    subject = "Follow-up: " + _decrypt(r.owner_id, r.subject_enc, CTX_SUBJ)
    body = (f"Dear Privacy Team,\n\nI sent you the request below on {r.submitted_at:%d %B %Y}. "
            "I have not received a response within the applicable deadline. Please respond without further delay.\n\n"
            "----- Original request -----\n" + _decrypt(r.owner_id, r.body_enc, CTX_BODY))  # fmt: skip
    if r.channel == SubmissionChannel.email:
        profile = db.get(IdentityProfile, r.profile_id)
        reply_to = _verified_contact_email(db, profile)
        try:
            res = get_mailer().send(OutgoingEmail(to=r.recipient or "", subject=subject, body=body, reply_to=reply_to,
                                                  cc=[reply_to] if reply_to else []))  # fmt: skip
        except ProviderError as exc:
            add_event(db, r, "follow_up_failed", "system", note=exc.message)
            db.commit()
            raise
        add_event(db, r, "follow_up_sent", "system", note="Follow-up sent.", message_id=res.message_id)
    else:
        add_event(db, r, "follow_up_prepared", "system", note="Follow-up text prepared for manual sending.")
    r.follow_up_count += 1
    r.due_at = now() + timedelta(days=14)
    audit(db, "removal.follow_up", user.id, "removal_request", r.id, http)
    db.commit()
    return r
