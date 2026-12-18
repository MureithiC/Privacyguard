"""Provider registry: the only place that maps configuration to concrete adapters (dependency injection).

Tests override these with `set_override()`.
"""

from __future__ import annotations

from functools import lru_cache

from app.core.config import get_settings
from app.providers.breach.base import BreachProvider
from app.providers.email.backends import (
    ConsoleEmailBackend,
    EmailBackend,
    MemoryEmailBackend,
    SmtpEmailBackend,
)
from app.providers.llm.client import AnthropicLLM, LLMClient, NullLLM
from app.providers.search.base import SearchProvider
from app.providers.sms.backends import ConsoleSmsBackend, MemorySmsBackend

_overrides: dict[str, object] = {}


def set_override(name: str, value: object | None) -> None:
    if value is None:
        _overrides.pop(name, None)
    else:
        _overrides[name] = value


class DemoProviderInProduction(RuntimeError):
    pass


def _guard_demo(provider) -> None:
    if getattr(provider, "is_demo", False) and get_settings().is_production:
        raise DemoProviderInProduction(f"Demo provider {provider.code!r} cannot run in production")


@lru_cache
def _gdelt():
    from app.providers.search.gdelt import GdeltNewsProvider

    return GdeltNewsProvider()


@lru_cache
def _public_source(code: str):
    """One shared instance per free public source, so its cache and budget are reused across scans."""
    from app.providers.lookup.profiles import ALL
    from app.providers.search.community import HackerNewsSearch, WikipediaSearch

    if code == "hackernews":
        return HackerNewsSearch()
    if code == "wikipedia":
        return WikipediaSearch(lang=get_settings().wikipedia_lang)
    return ALL[code]() if code in ALL else None


def get_lookup_providers() -> list:
    if "lookup" in _overrides:
        return _overrides["lookup"]  # type: ignore[return-value]
    return [p for p in (_public_source(c) for c in get_settings().lookup_providers) if p is not None]


@lru_cache
def _wayback():
    from app.providers.archive import WaybackArchive

    return WaybackArchive()


def get_archive():
    """The archived-copies checker, or None when switched off (ARCHIVE_CHECK=false)."""
    if "archive" in _overrides:
        return _overrides["archive"]
    return _wayback() if get_settings().archive_check else None


@lru_cache
def _xposedornot():
    """One shared instance so its per-email cache and catalogue cache are reused."""
    from app.providers.breach.xposedornot import XposedOrNotProvider

    s = get_settings()
    return XposedOrNotProvider(daily_budget=s.xon_daily_budget, user_agent=s.hibp_user_agent)


def get_search_providers(context: dict | None = None) -> list[SearchProvider]:
    if "search" in _overrides:
        return _overrides["search"]  # type: ignore[return-value]
    s = get_settings()
    providers: list[SearchProvider] = []
    for code in s.search_providers:
        if code == "brave" and s.brave_api_key:
            from app.providers.search.brave import BraveSearchProvider

            providers.append(BraveSearchProvider(s.brave_api_key))
        elif code == "gdelt":
            providers.append(_gdelt())
        elif code in ("hackernews", "wikipedia"):
            providers.append(_public_source(code))
        elif code == "demo":
            from app.providers.search.demo import DemoSearchProvider

            providers.append(DemoSearchProvider(context))
    for p in providers:
        _guard_demo(p)
    return providers


def get_breach_provider() -> BreachProvider | None:
    if "breach" in _overrides:
        return _overrides["breach"]  # type: ignore[return-value]
    s = get_settings()
    for code in s.breach_providers:
        if code == "hibp" and s.hibp_api_key:
            from app.providers.breach.hibp import HibpProvider

            p = HibpProvider(s.hibp_api_key, s.hibp_user_agent, s.hibp_rate_per_minute)
        elif code == "xposedornot":
            p = _xposedornot()
        elif code == "demo":
            from app.providers.breach.demo import DemoBreachProvider

            p = DemoBreachProvider()
        else:
            continue
        _guard_demo(p)
        return p
    return None


@lru_cache
def _default_mailer() -> EmailBackend:
    s = get_settings()
    if s.email_backend == "smtp":
        return SmtpEmailBackend(s.smtp_host, s.smtp_port, s.smtp_username, s.smtp_password, s.smtp_starttls, s.mail_from)
    if s.email_backend == "memory":
        return MemoryEmailBackend()
    return ConsoleEmailBackend()


def get_mailer() -> EmailBackend:
    return _overrides.get("mailer") or _default_mailer()  # type: ignore[return-value]


@lru_cache
def _default_sms():
    return MemorySmsBackend() if get_settings().sms_backend == "memory" else ConsoleSmsBackend()


def get_sms():
    return _overrides.get("sms") or _default_sms()


@lru_cache
def _default_llm() -> LLMClient:
    s = get_settings()
    if s.llm_provider == "anthropic" and s.anthropic_api_key:
        return AnthropicLLM(s.anthropic_api_key, s.llm_model)
    return NullLLM()


def get_llm() -> LLMClient:
    return _overrides.get("llm") or _default_llm()  # type: ignore[return-value]
