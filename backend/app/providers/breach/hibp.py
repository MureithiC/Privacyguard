"""Have I Been Pwned API v3 adapter (https://haveibeenpwned.com/API/v3).

Requires a paid API key. Rate limits depend on the subscription; we enforce our own limit
in front of it and honour `retry-after` on 429.
"""

from __future__ import annotations

import html
import re
import time
from datetime import date, datetime
from urllib.parse import quote

import httpx

from app.core.errors import ProviderError
from app.core.ratelimit import get_rate_limiter
from app.providers.breach.base import BreachRecord

_BASE = "https://haveibeenpwned.com/api/v3"
_TAGS = re.compile(r"<[^>]+>")


def _strip_html(text: str | None) -> str | None:
    return html.unescape(_TAGS.sub("", text)) if text else None


def parse_breach(item: dict) -> BreachRecord:
    bd = item.get("BreachDate")
    ad = item.get("AddedDate")
    return BreachRecord(
        provider_code="hibp",
        provider_ref=item["Name"],
        title=item.get("Title") or item["Name"],
        domain=item.get("Domain") or None,
        breach_date=date.fromisoformat(bd) if bd else None,
        added_date=datetime.fromisoformat(ad.replace("Z", "+00:00")) if ad else None,
        pwn_count=item.get("PwnCount"),
        data_classes=list(item.get("DataClasses") or []),
        description=_strip_html(item.get("Description")),
        is_verified=bool(item.get("IsVerified", True)),
        is_sensitive=bool(item.get("IsSensitive", False)),
    )


class HibpProvider:
    code = "hibp"
    is_demo = False

    def __init__(self, api_key: str, user_agent: str, rate_per_minute: int = 10, client: httpx.Client | None = None):
        if not api_key:
            raise ValueError("HIBP_API_KEY is required for the hibp provider")
        self._client = client or httpx.Client(timeout=15)
        self._headers = {"hibp-api-key": api_key, "user-agent": user_agent}
        self._rate = rate_per_minute

    def breaches_for_email(self, email: str) -> list[BreachRecord]:
        get_rate_limiter().check("provider:hibp", self._rate, 60, "Breach provider is busy, try again shortly")
        url = f"{_BASE}/breachedaccount/{quote(email.strip(), safe='')}"
        params = {"truncateResponse": "false", "includeUnverified": "true"}
        for attempt in range(2):
            try:
                resp = self._client.get(url, params=params, headers=self._headers)
            except httpx.HTTPError as exc:
                raise ProviderError("Breach provider unavailable") from exc
            if resp.status_code == 404:
                return []
            if resp.status_code == 429 and attempt == 0:
                time.sleep(min(int(resp.headers.get("retry-after", "2")), 10))
                continue
            if resp.status_code == 401:
                raise ProviderError("Breach provider rejected the API key", code="provider_auth")
            if resp.status_code >= 400:
                raise ProviderError(f"Breach provider error ({resp.status_code})")
            return [parse_breach(i) for i in resp.json()]
        raise ProviderError("Breach provider rate limit reached", code="provider_rate_limited")
