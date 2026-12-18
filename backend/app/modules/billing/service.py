"""Plans, entitlements and quota enforcement (FR-BILL-1). Payment capture is NOT implemented in the MVP:
`PaymentProvider` defines the Stripe adapter interface for phase 12."""

from __future__ import annotations

from datetime import timedelta
from typing import Protocol

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import PlanLimit
from app.db.models import IdentityProfile, RemovalRequest, ScanJob, SubscriptionPlan, User
from app.modules.common import now

PLANS = [
    {
        "code": "free", "name": "Free", "position": 0, "prices": {"USD": 0, "EUR": 0, "GBP": 0, "KES": 0},
        "entitlements": {"profiles": 1, "scans_per_month": 1, "requests_per_month": 3, "min_monitor_hours": 720,
                         "monitored_emails": 1, "news": True, "auto_follow_up": False},
    },
    {
        "code": "personal", "name": "Personal", "position": 1, "prices": {"USD": 700, "EUR": 650, "GBP": 550, "KES": 90000},
        "entitlements": {"profiles": 1, "scans_per_month": 5, "requests_per_month": 25, "min_monitor_hours": 168,
                         "monitored_emails": 5, "news": True, "auto_follow_up": True},
    },
    {
        "code": "premium", "name": "Premium", "position": 2, "prices": {"USD": 1400, "EUR": 1300, "GBP": 1100, "KES": 180000},
        "entitlements": {"profiles": 1, "scans_per_month": 31, "requests_per_month": 1000, "min_monitor_hours": 24,
                         "monitored_emails": 20, "news": True, "auto_follow_up": True},
    },
    {
        "code": "family", "name": "Family", "position": 3, "prices": {"USD": 2400, "EUR": 2200, "GBP": 1900, "KES": 310000},
        "entitlements": {"profiles": 5, "scans_per_month": 62, "requests_per_month": 1000, "min_monitor_hours": 24,
                         "monitored_emails": 50, "news": True, "auto_follow_up": True},
    },
]  # fmt: skip


def seed_plans(db: Session) -> None:
    for p in PLANS:
        existing = db.get(SubscriptionPlan, p["code"])
        if existing:
            existing.name, existing.prices, existing.entitlements = p["name"], p["prices"], p["entitlements"]
        else:
            db.add(SubscriptionPlan(**p))
    db.flush()


# ALL_FREE (default): every user gets every feature at no charge. The limits below are fair-use limits that keep
# the free data sources (XposedOrNot, GDELT) and the sending reputation healthy, not paywalls.
FREE_FOR_ALL = {"profiles": 5, "scans_per_month": 30, "requests_per_month": 200, "min_monitor_hours": 24,
                "monitored_emails": 10, "news": True, "auto_follow_up": True}  # fmt: skip


def entitlements(db: Session, user: User) -> dict:
    from app.core.config import get_settings

    if get_settings().all_free:
        return FREE_FOR_ALL
    plan = db.get(SubscriptionPlan, user.plan_code)
    return plan.entitlements if plan else PLANS[0]["entitlements"]


def _month_start():
    return now() - timedelta(days=30)


def enforce(db: Session, user: User, what: str) -> None:
    ent = entitlements(db, user)
    if what == "profile":
        used = db.scalar(
            select(func.count()).where(IdentityProfile.owner_id == user.id, IdentityProfile.deleted_at.is_(None))
        )
        limit = ent["profiles"]
    elif what == "scan":
        used = db.scalar(
            select(func.count()).where(
                ScanJob.owner_id == user.id, ScanJob.trigger == "manual", ScanJob.created_at >= _month_start()
            )
        )
        limit = ent["scans_per_month"]
    elif what == "request":
        used = db.scalar(
            select(func.count()).where(RemovalRequest.owner_id == user.id, RemovalRequest.created_at >= _month_start())
        )
        limit = ent["requests_per_month"]
    else:
        raise ValueError(what)
    if (used or 0) >= limit:
        raise PlanLimit(
            f"Your {user.plan_code.title()} plan allows {limit} {what}(s) in this period.",
            details={"limit": limit, "used": used, "upgrade_url": "/app/billing"},
        )


class PaymentProvider(Protocol):
    """Stripe adapter interface (not implemented in MVP). Only provider references are ever stored."""

    def create_checkout(self, user_id: str, plan_code: str, currency: str) -> str: ...
    def handle_webhook(self, payload: bytes, signature: str) -> None: ...
