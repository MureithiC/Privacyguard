"""Application configuration, read from environment variables (12-factor).

Every secret has a development default that is *refused* when ENVIRONMENT=production,
so a misconfigured production deploy fails at boot instead of running with known keys.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
from functools import lru_cache
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_DEV_DATA_KEY = base64.b64encode(b"dev-only-data-key-32-bytes-long!").decode()
_DEV_FP_KEY = base64.b64encode(b"dev-only-fingerprint-key-32bytes").decode()
_DEV_SECRET = "dev-only-secret-change-me"  # noqa: S105 - refused in production


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    environment: Literal["development", "test", "staging", "production"] = "development"
    app_name: str = "PrivacyGuard"
    public_web_url: str = "http://localhost:3000"
    api_prefix: str = "/api/v1"

    database_url: str = "postgresql+psycopg://privacyguard:privacyguard@localhost:5432/privacyguard"
    redis_url: str | None = None  # None → in-memory rate limiter, eager tasks

    # "key_id:base64key,key_id:base64key"; the first key encrypts, all keys decrypt.
    data_encryption_keys: str = f"k1:{_DEV_DATA_KEY}"
    fingerprint_key: str = _DEV_FP_KEY
    secret_key: str = _DEV_SECRET

    session_ttl_days: int = 14
    cookie_secure: bool = False
    cookie_domain: str | None = None

    # Providers. Empty list → feature disabled; "demo" providers never run in production.
    search_providers: list[str] = Field(default_factory=lambda: ["demo"])
    breach_providers: list[str] = Field(default_factory=lambda: ["demo"])
    # Exact-identifier profile lookups (gravatar, github, gitlab, bluesky, mastodon, stackexchange). "free" in
    # SEARCH_PROVIDERS turns them all on unless this is set explicitly.
    lookup_providers: list[str] = Field(default_factory=list)
    wikipedia_lang: str = "en"
    # Ask the Internet Archive whether archived copies of a finding's page exist (free, no key).
    archive_check: bool = True
    brave_api_key: str | None = None
    hibp_api_key: str | None = None
    hibp_user_agent: str = "PrivacyGuard-Monitor"
    hibp_rate_per_minute: int = 10
    # XposedOrNot free API allows 100 breach-analytics calls per day per IP; keep headroom.
    xon_daily_budget: int = 90

    email_backend: Literal["console", "smtp", "memory"] = "console"
    smtp_host: str = "localhost"
    smtp_port: int = 1025
    smtp_username: str | None = None
    smtp_password: str | None = None
    smtp_starttls: bool = False
    mail_from: str = "PrivacyGuard <requests@privacyguard.example>"
    mail_reply_to: str | None = None

    sms_backend: Literal["console", "memory"] = "console"

    llm_provider: Literal["none", "anthropic"] = "none"
    anthropic_api_key: str | None = None
    llm_model: str = "claude-haiku-5-5"

    quick_check_per_hour: int = 5
    login_attempts_per_15m: int = 10
    tasks_eager: bool = True
    dev_mailbox: bool = False  # dev-only: exposes captured emails at /api/v1/dev/outbox
    # Public demo only: verification codes are returned in the API response and shown on screen, so a demo
    # can be tried without an email service. Refused in production.
    demo_show_codes: bool = False
    # Every feature free for every user (fair-use limits only). Paid plans remain in code for later.
    all_free: bool = True

    url_recheck_user_agent: str = "PrivacyGuardVerifier/1.0 (+https://privacyguard.example/bot)"

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @model_validator(mode="after")
    def _normalise(self) -> Settings:
        # Hosting platforms (Render, Heroku, Railway) hand out postgres:// URLs; SQLAlchemy needs the driver.
        for prefix in ("postgres://", "postgresql://"):
            if self.database_url.startswith(prefix):
                self.database_url = "postgresql+psycopg://" + self.database_url[len(prefix):]
        # A bare key (no "id:" prefix) is treated as key "k1", so platform-generated secrets can be used directly.
        if ":" not in self.data_encryption_keys:
            self.data_encryption_keys = "k1:" + _key_material(self.data_encryption_keys, strict=self.is_production)
        if not self.is_production:
            self.fingerprint_key = _key_material(self.fingerprint_key, strict=False)
        # "auto": use the real provider when its API key is set, otherwise the labelled demo provider
        # (which production refuses), so a test deployment goes live just by adding the key.
        # "free": only free, key-less official sources (GDELT news, XposedOrNot breaches), plus Brave or HIBP
        # if a key is ever added.
        if self.search_providers == ["free"]:
            self.search_providers = ["gdelt", "hackernews", "wikipedia"] + (["brave"] if self.brave_api_key else [])
            if not self.lookup_providers:
                self.lookup_providers = ["gravatar", "github", "gitlab", "bluesky", "mastodon", "stackexchange"]
        if self.breach_providers == ["free"]:
            self.breach_providers = ["hibp"] if self.hibp_api_key else ["xposedornot"]
        if self.search_providers == ["auto"]:
            self.search_providers = ["brave"] if self.brave_api_key else ["demo"]
        if self.breach_providers == ["auto"]:
            self.breach_providers = ["hibp"] if self.hibp_api_key else ["demo"]
        return self

    @model_validator(mode="after")
    def _refuse_dev_secrets_in_production(self) -> Settings:
        if self.environment != "production":
            return self
        problems = []
        if _DEV_DATA_KEY in self.data_encryption_keys:
            problems.append("DATA_ENCRYPTION_KEYS")
        if self.fingerprint_key == _DEV_FP_KEY:
            problems.append("FINGERPRINT_KEY")
        if self.secret_key == _DEV_SECRET:
            problems.append("SECRET_KEY")
        if "demo" in self.search_providers or "demo" in self.breach_providers:
            problems.append("demo providers (SEARCH_PROVIDERS / BREACH_PROVIDERS)")
        if not self.cookie_secure:
            problems.append("COOKIE_SECURE must be true")
        if self.dev_mailbox:
            problems.append("DEV_MAILBOX must be false")
        if self.email_backend != "smtp":
            problems.append("EMAIL_BACKEND must be smtp")
        if self.demo_show_codes:
            problems.append("DEMO_SHOW_CODES must be false")
        if problems:
            raise ValueError("Unsafe production configuration: " + ", ".join(problems))
        return self


def _key_material(value: str, strict: bool) -> str:
    """Return a base64 32-byte key. Outside production, a secret that is not already a base64 32-byte key
    (for example a platform-generated random string) is stretched with SHA-256; production requires a real key."""
    try:
        if len(base64.b64decode(value, validate=True)) >= 32:
            return value
    except (binascii.Error, ValueError):
        pass
    if strict:
        raise ValueError("Encryption keys must be base64-encoded 32-byte values in production")
    return base64.b64encode(hashlib.sha256(value.encode()).digest()).decode()


@lru_cache
def get_settings() -> Settings:
    return Settings()
