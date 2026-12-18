"""Brave Search API adapter (official, licensed API: https://api-dashboard.search.brave.com/)."""

from __future__ import annotations

import logging
from datetime import datetime

import httpx

from app.core.errors import ProviderError
from app.providers.search.base import RawResult

logger = logging.getLogger("privacyguard.providers.brave")

_BASE = "https://api.search.brave.com/res/v1"


def _parse_date(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


class BraveSearchProvider:
    code = "brave"
    is_demo = False
    supports = {"web", "news"}

    def __init__(self, api_key: str, client: httpx.Client | None = None):
        if not api_key:
            raise ValueError("BRAVE_API_KEY is required for the brave provider")
        self._client = client or httpx.Client(timeout=15)
        self._headers = {"Accept": "application/json", "X-Subscription-Token": api_key}

    def search(self, query, kind, limit=20):
        path = "/web/search" if kind == "web" else "/news/search"
        try:
            resp = self._client.get(
                _BASE + path, params={"q": query, "count": min(limit, 20), "safesearch": "off"}, headers=self._headers
            )
        except httpx.HTTPError as exc:
            raise ProviderError("Search provider unavailable") from exc
        if resp.status_code == 429:
            raise ProviderError("Search provider rate limit reached", code="provider_rate_limited")
        if resp.status_code >= 400:
            logger.warning("brave search failed", extra={"extra_fields": {"status": resp.status_code}})
            raise ProviderError(f"Search provider error ({resp.status_code})")
        data = resp.json()
        items = data.get("web", {}).get("results", []) if kind == "web" else data.get("results", [])
        out = []
        for it in items:
            meta = it.get("meta_url") or {}
            profile = it.get("profile") or {}
            out.append(
                RawResult(
                    url=it.get("url", ""),
                    title=it.get("title"),
                    snippet=it.get("description"),
                    kind=kind,
                    site_name=profile.get("name") or meta.get("hostname"),
                    published_at=_parse_date(it.get("page_age")),
                    provider_code=self.code,
                )
            )
        return [r for r in out if r.url.startswith(("http://", "https://"))]
