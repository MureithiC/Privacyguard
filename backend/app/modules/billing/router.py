from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.deps import get_current_user
from app.core.errors import AppError, NotFound
from app.db.models import SubscriptionPlan, User
from app.db.session import get_db
from app.modules.audit.service import audit
from app.modules.billing.service import entitlements

router = APIRouter(prefix="/billing", tags=["billing"])


class PlanIn(BaseModel):
    plan_code: str


def _plan(p: SubscriptionPlan) -> dict:
    return {"code": p.code, "name": p.name, "prices": p.prices, "entitlements": p.entitlements}


@router.get("/plans")
def plans(db: Session = Depends(get_db)):
    rows = db.scalars(select(SubscriptionPlan).where(SubscriptionPlan.active.is_(True)).order_by(SubscriptionPlan.position)).all()
    return {"data": [_plan(p) for p in rows]}


@router.get("/subscription")
def subscription(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return {"data": {"plan_code": user.plan_code, "entitlements": entitlements(db, user),
                     "payments_enabled": False,
                     "note": "Payment capture (Stripe) is not enabled in this build."}}  # fmt: skip


@router.post("/plan")
def change_plan(body: PlanIn, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Downgrades are always allowed. Upgrades need a payment provider, so outside production they are
    allowed as a clearly-labelled demo switch, and in production they are refused until Stripe is wired."""
    plan = db.get(SubscriptionPlan, body.plan_code)
    if not plan or not plan.active:
        raise NotFound("Plan not found.")
    current = db.get(SubscriptionPlan, user.plan_code)
    is_upgrade = current is None or plan.position > current.position
    if is_upgrade and get_settings().is_production:
        raise AppError("Online payments are not available yet.", code="payments_unavailable")
    user.plan_code = plan.code
    audit(db, "billing.plan_change", user.id, "user", user.id, request, plan=plan.code, demo=is_upgrade)
    db.commit()
    return {"data": {"plan_code": user.plan_code, "entitlements": plan.entitlements, "demo_switch": is_upgrade}}
