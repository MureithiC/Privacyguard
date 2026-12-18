from __future__ import annotations

from datetime import UTC, datetime
from typing import Generic, TypeVar

from pydantic import BaseModel, ConfigDict
from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

T = TypeVar("T")


def now() -> datetime:
    return datetime.now(UTC)


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class PageMeta(BaseModel):
    page: int
    page_size: int
    total: int


class Page(BaseModel, Generic[T]):
    data: list[T]
    meta: PageMeta


class Envelope(BaseModel, Generic[T]):
    data: T


def paginate(db: Session, stmt: Select, page: int, page_size: int) -> tuple[list, PageMeta]:
    page = max(page, 1)
    page_size = min(max(page_size, 1), 100)
    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0
    rows = db.scalars(stmt.offset((page - 1) * page_size).limit(page_size)).all()
    return list(rows), PageMeta(page=page, page_size=page_size, total=total)


def mask_email(email: str) -> str:
    local, _, domain = email.partition("@")
    return f"{local[:1]}***@{domain}" if domain else "***"


def mask_value(kind: str, value: str) -> str:
    if kind == "email":
        return mask_email(value)
    if kind == "phone":
        return f"{value[:4]}•••{value[-2:]}" if len(value) > 6 else "•••"
    if kind in {"address"}:
        return value[:6] + "…" if len(value) > 6 else value
    return value if len(value) <= 80 else value[:77] + "…"
