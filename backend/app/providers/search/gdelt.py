"""GDELT DOC 2.0 API adapter for news mentions (free, no key).

Documentation: https://blog.gdeltproject.org/gdelt-doc-2-0-api-debuts/
  GET https://api.gdeltproject.org/api/v2/doc/doc?query="<exact phrase>"&mode=ArtList&format=JSON&maxrecords=<=250
  Searches a rolling window of the last 3 months of worldwide news, machine-translated from 65 languages.

Article fields parsed: url, title, seendate (YYYYMMDDTHHMMSSZ), domain, language, sourcecountry. The documentation
does not list the JSON fields and the API could not be reached from the build environment, so parsing is defensive:
anything unexpected is skipped rather than failing the scan. GDELT asks for modest request rates; we space requests
at least 5 seconds apart per process. Attribution "News search: The GDELT Project" is shown in the UI.
"""

from __future__ import annotations

import logging
import re
import threading
import time
from datetime import UTC, datetime

import httpx

from app.core.errors import ProviderError
from app.providers.search.base import RawResult

logger = logging.getLogger("privacyguard.providers.gdelt")

_URL = "https://api.gdeltproject.org/api/v2/doc/doc"
ATTRIBUTION = {"name": "The GDELT Project", "url": "https://www.gdeltproject.org"}
_MIN_INTERVAL = 5.0


def _parse_seendate(value: str | None) -> datetime | None:
    if not value:
        return None
    for fmt in ("%Y%m%dT%H%M%SZ", "%Y%m%d%H%M%S"):
        try:
            return datetime.strptime(value, fmt).replace(tzinfo=UTC)
        except ValueError:
            continue
    return None


def gdelt_query(query: str) -> str | None:
    """Turn a planned query such as '"Amina Otieno" "Acme Ltd"' into GDELT syntax: each quoted part stays an
    exact phrase and the phrases are AND-ed (space separated). Very short terms are rejected by GDELT."""
    phrases = [" ".join(p.split()) for p in re.findall(r'"([^"]+)"', query)] or [" ".join(query.split())]
    phrases = [p for p in phrases if len(p) >= 3 and "@" not in p]  # emails are not meaningful news queries
    if not phrases or len(phrases[0]) < 5:
        return None
    return " ".join(f'"{p}"' for p in phrases)


def parse_articles(data: dict) -> list[RawResult]:
    out = []
    for a in data.get("articles") or []:
        if not isinstance(a, dict):
            continue
        url = a.get("url") or ""
        if not url.startswith(("http://", "https://")):
            continue
        out.append(RawResult(
            url=url, title=a.get("title"), snippet=None, kind="news",
            site_name=a.get("domain"), published_at=_parse_seendate(a.get("seendate")), provider_code="gdelt",
            extra={"language": a.get("language"), "source_country": a.get("sourcecountry")},
        ))  # fmt: skip
    return out


class GdeltNewsProvider:
    code = "gdelt"
    is_demo = False
    supports = {"news"}

    _lock = threading.Lock()
    _last = 0.0

    def __init__(self, client: httpx.Client | None = None, timespan: str = "3months"):
        self._client = client or httpx.Client(timeout=30, headers={"User-Agent": "PrivacyGuard"})
        self._timespan = timespan

    def _wait_turn(self) -> None:
        with GdeltNewsProvider._lock:
            wait = _MIN_INTERVAL - (time.monotonic() - GdeltNewsProvider._last)
            if wait > 0:
                time.sleep(wait)
            GdeltNewsProvider._last = time.monotonic()

    def search(self, query, kind, limit=20):
        if kind != "news":
            return []
        q = gdelt_query(query)
        if not q:
            return []
        self._wait_turn()
        params = {"query": q, "mode": "ArtList", "format": "JSON", "maxrecords": min(max(limit, 1), 250),
                  "timespan": self._timespan, "sort": "DateDesc"}  # fmt: skip
        try:
            resp = self._client.get(_URL, params=params)
        except httpx.HTTPError as exc:
            raise ProviderError("News search unavailable") from exc
        if resp.status_code == 429:
            raise ProviderError("News search rate limit reached", code="provider_rate_limited")
        if resp.status_code >= 400:
            raise ProviderError(f"News search error ({resp.status_code})")
        text = resp.text.strip()
        if not text:
            return []  # GDELT returns an empty body when nothing matches
        try:
            data = resp.json()
        except ValueError:
            # GDELT answers some problems (rate, query syntax) with a plain-text message.
            logger.warning("gdelt returned non-JSON", extra={"extra_fields": {"body": text[:120]}})
            if "limit" in text.lower():
                raise ProviderError("News search rate limit reached", code="provider_rate_limited") from None
            return []
        return parse_articles(data if isinstance(data, dict) else {})
