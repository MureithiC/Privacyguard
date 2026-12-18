"""XposedOrNot breach adapter (free, no API key): https://github.com/XposedOrNot/XposedOrNot-API

Endpoints used (response shapes checked against live responses, December 2026):
  GET https://api.xposedornot.com/v1/breach-analytics?email=<email>
      → {"ExposedBreaches": {"breaches_details": [{breach, domain, xposed_data "A;B", xposed_date "2013",
         xposed_records, password_risk, verified "Yes"/"No", details, industry, added, ...}]}, ...}
      → not exposed: {"Error": "Not found", ...} (HTTP 200) or 404
  GET https://api.xposedornot.com/v1/breaches
      → {"exposedBreaches": [{breachID, breachedDate, sensitive, verified, exposedData[], ...}]}
        Used (cached for a day) for the "sensitive" flag, which the per-email analytics omit.

Free-tier limits (README): per IP, 2/second, 25/hour and 100/day for breach-analytics. One deployment shares
one IP, so we keep a daily budget below that and cache results per email for 12 hours, returning a clear
"daily limit reached" error instead of hammering the API. Attribution "Breach data: XposedOrNot" is shown in the UI.
"""

from __future__ import annotations

import logging
import threading
import time
from datetime import date, datetime

import httpx

from app.core.crypto import sha256_hex
from app.core.errors import ProviderError
from app.core.ratelimit import get_rate_limiter
from app.providers.breach.base import BreachRecord

logger = logging.getLogger("privacyguard.providers.xposedornot")

_BASE = "https://api.xposedornot.com/v1"
ATTRIBUTION = {"name": "XposedOrNot", "url": "https://xposedornot.com"}

_CACHE_TTL = 12 * 3600
_CATALOGUE_TTL = 24 * 3600


def _parse_year(value: str | None) -> date | None:
    try:
        return date(int(str(value)[:4]), 1, 1) if value else None
    except ValueError:
        return None


def _parse_dt(value: str | None) -> datetime | None:
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")) if value else None
    except ValueError:
        return None


def parse_details(item: dict, catalogue: dict[str, dict] | None) -> BreachRecord:
    ref = item["breach"]
    meta = (catalogue or {}).get(ref)
    breach_date = _parse_dt(meta.get("breachedDate")).date() if meta and meta.get("breachedDate") else _parse_year(item.get("xposed_date"))
    return BreachRecord(
        provider_code="xposedornot",
        provider_ref=ref,
        title=ref,
        domain=item.get("domain") or None,
        breach_date=breach_date,
        added_date=_parse_dt(item.get("added")),
        pwn_count=item.get("xposed_records") if isinstance(item.get("xposed_records"), int) else None,
        data_classes=[c.strip() for c in (item.get("xposed_data") or "").split(";") if c.strip()],
        description=item.get("details") or None,
        is_verified=str(item.get("verified", "Yes")).lower() in ("yes", "true"),
        # Unknown sensitivity is treated as sensitive: such breaches are only shown to the verified owner.
        is_sensitive=bool(meta.get("sensitive")) if meta is not None else True,
    )


class XposedOrNotProvider:
    code = "xposedornot"
    is_demo = False

    def __init__(self, daily_budget: int = 90, client: httpx.Client | None = None, user_agent: str = "PrivacyGuard"):
        self._client = client or httpx.Client(timeout=20, headers={"User-Agent": user_agent, "Accept": "application/json"})
        self._budget = daily_budget
        self._lock = threading.Lock()
        self._cache: dict[str, tuple[float, list[BreachRecord]]] = {}
        self._catalogue: tuple[float, dict[str, dict]] | None = None

    # ── catalogue (for the sensitive flag and precise dates) ──
    def catalogue(self) -> dict[str, dict] | None:
        with self._lock:
            if self._catalogue and time.time() - self._catalogue[0] < _CATALOGUE_TTL:
                return self._catalogue[1]
        try:
            resp = self._client.get(f"{_BASE}/breaches")
            resp.raise_for_status()
            items = resp.json().get("exposedBreaches") or []
        except (httpx.HTTPError, ValueError):
            logger.warning("xposedornot catalogue unavailable; treating breach sensitivity as unknown")
            return self._catalogue[1] if self._catalogue else None
        cat = {b["breachID"]: b for b in items if isinstance(b, dict) and b.get("breachID")}
        with self._lock:
            self._catalogue = (time.time(), cat)
        return cat

    def breaches_for_email(self, email: str) -> list[BreachRecord]:
        key = sha256_hex(email.strip().lower())  # cache key only; never logged or stored
        with self._lock:
            hit = self._cache.get(key)
            if hit and time.time() - hit[0] < _CACHE_TTL:
                return hit[1]
        rl = get_rate_limiter()
        rl.check("provider:xon:minute", 20, 60, "Breach checks are busy, please try again in a minute.")
        rl.check("provider:xon:day", self._budget, 86400,
                 "Today's free breach-check capacity has been used. Please try again tomorrow.")  # fmt: skip
        try:
            resp = self._client.get(f"{_BASE}/breach-analytics", params={"email": email.strip()})
        except httpx.HTTPError as exc:
            raise ProviderError("Breach provider unavailable") from exc
        if resp.status_code == 404:
            records: list[BreachRecord] = []
        elif resp.status_code == 429:
            raise ProviderError("The free breach service is busy. Please try again later.", code="provider_rate_limited")
        elif resp.status_code >= 400:
            raise ProviderError(f"Breach provider error ({resp.status_code})")
        else:
            try:
                data = resp.json()
            except ValueError as exc:
                raise ProviderError("Breach provider returned an unexpected response") from exc
            details = ((data.get("ExposedBreaches") or {}).get("breaches_details") or []) if isinstance(data, dict) else []
            if not details:
                records = []  # {"Error": "Not found"} or no breaches
            else:
                cat = self.catalogue()
                records = [parse_details(d, cat) for d in details if isinstance(d, dict) and d.get("breach")]
        with self._lock:
            self._cache[key] = (time.time(), records)
            if len(self._cache) > 5000:  # bound memory
                self._cache.pop(next(iter(self._cache)))
        return records
