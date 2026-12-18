from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Protocol


@dataclass
class BreachRecord:
    provider_code: str
    provider_ref: str
    title: str
    domain: str | None
    breach_date: date | None
    added_date: datetime | None
    pwn_count: int | None
    data_classes: list[str] = field(default_factory=list)
    description: str | None = None
    is_verified: bool = True
    is_sensitive: bool = False
    is_demo: bool = False


class BreachProvider(Protocol):
    code: str
    is_demo: bool

    def breaches_for_email(self, email: str) -> list[BreachRecord]: ...
