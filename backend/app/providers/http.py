"""Shared helper for free, public, key-less APIs.

Every call: identifies PrivacyGuard in the User-Agent (with the site's own public address, as Wikimedia and others
ask), stays inside a per-provider budget below the provider's published unauthenticated limit, caches answers for a
few hours so repeat scans don't hit the provider again, and turns network or provider trouble into ProviderError so
one failing source never fails a whole scan. Request URLs carry identifiers, so they are never logged.
"""

from __future__ import annotations

import hashlib
import re
import threading
import time
from html import unescape
from typing import Any

import httpx

from app.core.errors import ProviderError
from app.core.ratelimit import get_rate_limiter

_TAG = re.compile(r"<[^>]+>")


def strip_html(text: str | None) -> str:
    """Plain text from a small HTML fragment (profile bios, search snippets). Output is only ever shown as text."""
    if not text:
        return ""
    return " ".join(unescape(_TAG.sub(" ", text)).split())


def user_agent() -> str:
    from app.core.config import get_settings

    return f"PrivacyGuard/1.0 (personal privacy checks; +{get_settings().public_web_url})"


class PublicApi:
    """Base for one public API. Subclasses set `code`, `budget` = (requests, window_seconds)."""

    code = "public"
    budget: tuple[int, int] = (60, 3600)
    cache_ttl = 6 * 3600
    _MAX_CACHE = 2000

    def __init__(self, client: httpx.Client | None = None):
        self._client = client or httpx.Client(timeout=20, follow_redirects=False)
        self._cache: dict[str, tuple[float, Any]] = {}
        self._lock = threading.Lock()

    def get_json(self, url: str, params: dict | None = None, *, not_found_ok: bool = True) -> Any:
        """GET JSON. Returns None for 404 when not_found_ok. Raises ProviderError otherwise on failure."""
        key = hashlib.sha256(f"{url}?{sorted((params or {}).items())}".encode()).hexdigest()
        with self._lock:
            hit = self._cache.get(key)
            if hit and time.time() - hit[0] < self.cache_ttl:
                return hit[1]
        allowed, _ = get_rate_limiter().hit(f"provider:{self.code}", *self.budget)
        if not allowed:
            raise ProviderError("This free source is busy right now. It will be included in your next scan.",
                                code="provider_rate_limited")  # fmt: skip
        try:
            resp = self._client.get(url, params=params, headers={"User-Agent": user_agent(), "Accept": "application/json"})
        except httpx.HTTPError as exc:
            raise ProviderError("Source unavailable") from exc
        if resp.status_code == 404 and not_found_ok:
            data = None
        elif resp.status_code == 429:
            raise ProviderError("This free source is busy right now.", code="provider_rate_limited")
        elif resp.status_code >= 400:
            raise ProviderError(f"Source error ({resp.status_code})")
        else:
            try:
                data = resp.json()
            except ValueError as exc:
                raise ProviderError("Unexpected answer from source") from exc
        with self._lock:
            if len(self._cache) >= self._MAX_CACHE:
                self._cache.clear()
            self._cache[key] = (time.time(), data)
        return data
