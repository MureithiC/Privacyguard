"""Authoritative removal-request state machine (FR-REM-9)."""

from __future__ import annotations

from app.core.errors import Conflict
from app.db.models import RequestStatus as S

TERMINAL = {S.closed}
OPEN_AFTER_SUBMIT = {S.submitted, S.delivered, S.acknowledged, S.verification_required, S.under_review,
                     S.approved, S.partially_fulfilled, S.no_response, S.escalation_required}  # fmt: skip

TRANSITIONS: dict[S, set[S]] = {
    S.draft: {S.awaiting_approval, S.closed},
    S.awaiting_approval: {S.draft, S.ready_to_submit, S.closed},
    S.ready_to_submit: {S.awaiting_approval, S.submitted, S.closed},
    S.submitted: {S.delivered, S.acknowledged, S.verification_required, S.under_review, S.approved, S.rejected,
                  S.partially_fulfilled, S.no_response, S.removal_verified, S.closed},
    S.delivered: {S.acknowledged, S.verification_required, S.under_review, S.approved, S.rejected,
                  S.partially_fulfilled, S.no_response, S.removal_verified, S.closed},
    S.acknowledged: {S.verification_required, S.under_review, S.approved, S.rejected, S.partially_fulfilled,
                     S.no_response, S.removal_verified, S.closed},
    S.verification_required: {S.under_review, S.approved, S.rejected, S.no_response, S.removal_verified, S.closed},
    S.under_review: {S.approved, S.rejected, S.partially_fulfilled, S.no_response, S.removal_verified, S.closed},
    S.approved: {S.removal_verified, S.partially_fulfilled, S.closed},
    S.partially_fulfilled: {S.removal_verified, S.escalation_required, S.closed},
    S.rejected: {S.escalation_required, S.closed},
    S.no_response: {S.acknowledged, S.under_review, S.approved, S.rejected, S.escalation_required,
                    S.removal_verified, S.closed},
    S.escalation_required: {S.under_review, S.approved, S.removal_verified, S.closed},
    S.removal_verified: {S.closed},
    S.closed: set(),
}  # fmt: skip

# Statuses a user may record by hand (organisation responses). Submission and approval have their own endpoints.
USER_RECORDABLE = {S.delivered, S.acknowledged, S.verification_required, S.under_review, S.approved, S.rejected,
                   S.partially_fulfilled, S.removal_verified, S.escalation_required, S.closed}  # fmt: skip


def check_transition(current: S, target: S) -> None:
    if target not in TRANSITIONS[current]:
        raise Conflict(
            f"A request cannot move from '{current.value}' to '{target.value}'.",
            code="invalid_transition",
            details={"from": current.value, "to": target.value, "allowed": sorted(t.value for t in TRANSITIONS[current])},
        )
