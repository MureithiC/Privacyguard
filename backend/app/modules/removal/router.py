from __future__ import annotations

import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Header, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.core.errors import AppError
from app.db.models import RemovalRequest, RequestStatus, RequestType, User
from app.db.session import get_db
from app.modules.common import paginate
from app.modules.removal import service

router = APIRouter(prefix="/removal-requests", tags=["removal"])


class CreateIn(BaseModel):
    finding_id: uuid.UUID
    request_type: RequestType


class PatchIn(BaseModel):
    subject: str | None = Field(default=None, min_length=3, max_length=300)
    body: str | None = Field(default=None, min_length=20, max_length=20000)


class ApproveIn(BaseModel):
    confirm: Literal[True] = Field(description="Must be true: the user explicitly approves the exact text shown.")


class SubmitIn(BaseModel):
    manual_confirmation: bool = Field(default=False, description="For manual/portal channels: the user confirms they sent it.")


class StatusIn(BaseModel):
    status: RequestStatus
    note: str | None = Field(default=None, max_length=2000)


class ConfirmIn(BaseModel):
    confirm: Literal[True]


@router.post("", status_code=201)
def create(body: CreateIn, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    r = service.create_request(db, user, body.finding_id, body.request_type, request)
    return {"data": service.request_out(db, r, with_events=True)}


@router.get("")
def list_requests(
    status: RequestStatus | None = None,
    group: Literal["all", "action_needed", "in_progress", "resolved"] = "all",
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = select(RemovalRequest).where(RemovalRequest.owner_id == user.id)
    if status:
        q = q.where(RemovalRequest.status == status)
    S = RequestStatus
    groups = {
        "action_needed": [S.draft, S.awaiting_approval, S.ready_to_submit, S.verification_required, S.no_response, S.escalation_required],
        "in_progress": [S.submitted, S.delivered, S.acknowledged, S.under_review, S.approved, S.partially_fulfilled],
        "resolved": [S.removal_verified, S.rejected, S.closed],
    }
    if group in groups:
        q = q.where(RemovalRequest.status.in_(groups[group]))
    rows, meta = paginate(db, q.order_by(RemovalRequest.updated_at.desc()), page, page_size)
    return {"data": [service.request_out(db, r) for r in rows], "meta": meta.model_dump()}


@router.get("/{request_id}")
def read(request_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return {"data": service.request_out(db, service.get_request(db, user, request_id), with_events=True)}


@router.patch("/{request_id}")
def edit(request_id: uuid.UUID, body: PatchIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    r = service.edit_request(db, service.get_request(db, user, request_id), body.subject, body.body)
    return {"data": service.request_out(db, r, with_events=True)}


@router.post("/{request_id}/approve")
def approve(request_id: uuid.UUID, _: ApproveIn, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    r = service.approve_request(db, user, service.get_request(db, user, request_id), request)
    return {"data": service.request_out(db, r, with_events=True)}


@router.post("/{request_id}/submit")
def submit(
    request_id: uuid.UUID,
    body: SubmitIn,
    request: Request,
    idempotency_key: str | None = Header(default=None, max_length=80),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    r, replayed = service.submit_request(
        db, user, service.get_request(db, user, request_id), idempotency_key, body.manual_confirmation, request
    )
    return {"data": service.request_out(db, r, with_events=True), "meta": {"replayed": replayed}}


@router.post("/{request_id}/status")
def record_status(request_id: uuid.UUID, body: StatusIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    r = service.record_status(db, service.get_request(db, user, request_id), body.status, body.note)
    return {"data": service.request_out(db, r, with_events=True)}


@router.post("/{request_id}/follow-up")
def follow_up(request_id: uuid.UUID, _: ConfirmIn, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    r = service.send_follow_up(db, user, service.get_request(db, user, request_id), request)
    return {"data": service.request_out(db, r, with_events=True)}


@router.post("/{request_id}/withdraw")
def withdraw(request_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    r = service.get_request(db, user, request_id)
    if r.status == RequestStatus.closed:
        raise AppError("This request is already closed.", code="already_closed")
    service.transition(db, r, RequestStatus.closed, "user", "Withdrawn by user.")
    db.commit()
    return {"data": service.request_out(db, r, with_events=True)}
