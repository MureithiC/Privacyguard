from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal, Protocol


@dataclass
class RawResult:
    url: str
    title: str | None
    snippet: str | None
    kind: Literal["web", "news"] = "web"
    site_name: str | None = None
    published_at: datetime | None = None
    author: str | None = None
    provider_code: str = ""
    is_demo: bool = False
    extra: dict = field(default_factory=dict)


class SearchProvider(Protocol):
    code: str
    is_demo: bool
    supports: set[str]  # {"web", "news"}

    def search(self, query: str, kind: Literal["web", "news"], limit: int = 20) -> list[RawResult]: ...
