"""Anonymous Quick Check (FR-QC-1..4, FR-QC-6).

Design rules, so this cannot be used as a people-search tool:
  * nothing the visitor submits is persisted (no DB writes except none at all);
  * breach results exclude sensitive breaches;
  * footprint results are aggregate counts by category only: no URLs, titles, snippets or site names;
  * rate limited per IP (HMAC'd) and globally;
  * every action requires an account and verified identifiers.
"""

from __future__ import annotations

from collections import Counter

from email_validator import EmailNotValidError, validate_email
from fastapi import APIRouter, Request
from pydantic import BaseModel, Field, model_validator

from app.core.config import get_settings
from app.core.deps import client_ip
from app.core.errors import AppError, ProviderError
from app.core.ratelimit import get_rate_limiter
from app.core.security import ip_hmac
from app.db.models import IdentifierType
from app.modules.discovery.analysis import IdentifierValue, canonical_url, classify, registrable_domain, score
from app.providers.registry import get_breach_provider, get_search_providers

router = APIRouter(prefix="/quick-check", tags=["quick-check"])

CATEGORY_LABELS = {
    "people_search": "People-search sites", "data_broker": "Data brokers", "news": "News articles",
    "social_media": "Social media", "forum": "Forums", "blog": "Blogs", "directory": "Directories",
    "public_record": "Public records", "search_result": "Other web pages", "other": "Other",
}  # fmt: skip


class QuickCheckIn(BaseModel):
    email: str | None = Field(default=None, max_length=254)
    full_name: str | None = Field(default=None, min_length=3, max_length=120)
    username: str | None = Field(default=None, min_length=3, max_length=60)
    location: str | None = Field(default=None, max_length=80)

    @model_validator(mode="after")
    def _one_required(self):
        if not (self.email or self.full_name or self.username):
            raise ValueError("Enter an email, a name or a username.")
        return self


@router.post("")
def quick_check(body: QuickCheckIn, request: Request):
    s = get_settings()
    rl = get_rate_limiter()
    rl.check(f"qc-ip:{ip_hmac(client_ip(request))}", s.quick_check_per_hour, 3600,
             "You've used your free checks for this hour. Create a free account to keep going.")  # fmt: skip
    rl.check("qc-global", 5000, 3600, "Quick Check is busy. Please try again shortly.")

    result: dict = {"breaches": None, "footprint": None, "demo_data": False, "errors": []}

    if body.email:
        try:
            email = validate_email(body.email, check_deliverability=False).normalized
        except EmailNotValidError as exc:
            raise AppError("Enter a valid email address.", code="invalid_email") from exc
        provider = get_breach_provider()
        if provider is None:
            result["errors"].append("Breach checking is not configured.")
        else:
            try:
                records = provider.breaches_for_email(email)
                visible = [r for r in records if not r.is_sensitive]
                result["breaches"] = {
                    "count": len(visible),
                    "hidden_sensitive": len(records) - len(visible) > 0,
                    "items": [{"title": r.title, "domain": r.domain,
                               "breach_date": r.breach_date.isoformat() if r.breach_date else None,
                               "data_classes": r.data_classes, "passwords_exposed": "Passwords" in r.data_classes}
                              for r in sorted(visible, key=lambda r: r.breach_date or r.added_date, reverse=True)],
                }  # fmt: skip
                result["demo_data"] |= getattr(provider, "is_demo", False)
            except ProviderError as exc:
                result["errors"].append(exc.message)

    if body.full_name or body.username:
        idents: list[IdentifierValue] = []
        if body.full_name:
            idents.append(IdentifierValue("n", IdentifierType.full_name, " ".join(body.full_name.split())))
        if body.username:
            idents.append(IdentifierValue("u", IdentifierType.username, body.username.lstrip("@")))
        if body.location:
            idents.append(IdentifierValue("l", IdentifierType.location, body.location))
        queries = []
        if body.full_name:
            queries.append(f'"{body.full_name}"' + (f' "{body.location}"' if body.location else ""))
        if body.username:
            queries.append(f'"{body.username.lstrip("@")}"')
        ctx = {"name": body.full_name or body.username, "location": body.location or "your area",
               "username": body.username or "user"}  # fmt: skip
        cats: Counter[str] = Counter()
        bands: Counter[str] = Counter()
        seen: set[str] = set()
        for provider in get_search_providers(ctx):
            result["demo_data"] |= provider.is_demo
            for q in queries[:2]:
                try:
                    hits = provider.search(q, "web", limit=20)
                    if "news" in provider.supports and body.full_name:
                        hits += provider.search(f'"{body.full_name}"', "news", limit=10)
                except ProviderError as exc:
                    result["errors"].append(exc.message)
                    break
                for h in hits:
                    key = canonical_url(h.url)
                    if key in seen:
                        continue
                    seen.add(key)
                    domain = registrable_domain(key)
                    cat = classify(domain, h.title, h.snippet, h.kind, h.extra.get("category_hint"))
                    m = score(idents, h.title, h.snippet, cat)
                    if m.matched_ids:
                        cats[cat.value] += 1
                        bands[m.band] += 1
        result["footprint"] = {
            "total": sum(cats.values()),
            "by_category": [{"category": k, "label": CATEGORY_LABELS.get(k, k), "count": v} for k, v in cats.most_common()],
            "by_confidence": dict(bands),
            "note": "Counts only. Sign in and verify your details to see where, and to request removal. "
                    "Results for a name alone may include other people with the same name.",
        }  # fmt: skip

    result["next_step"] = {"action": "register", "url": "/register?next=/app/footprint",
                           "message": "Create a free account to see details, request removal and get alerts."}  # fmt: skip
    return {"data": result}
