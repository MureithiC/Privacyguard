"""DEMO search provider for development and demonstrations.

It returns *synthetic* results on reserved `.example` domains (RFC 2606), built from the query
itself so the end-to-end flow can be exercised without a paid API key. Every result is flagged
`is_demo=True` and shown as "Demo data" in the UI. The provider registry refuses to load it when
ENVIRONMENT=production. It never claims a real website holds anyone's data.
"""

from __future__ import annotations

import hashlib
import re
from datetime import UTC, datetime, timedelta

from app.providers.search.base import RawResult

_QUOTED = re.compile(r'"([^"]+)"')

_WEB_SITES = [
    ("peoplefinder-demo.example", "PeopleFinder (demo)", "people_search",
     "{name}, age 30s, lives in {loc}. Phone {phone}. Relatives and past addresses available."),
    ("databroker-demo.example", "DataBroker Hub (demo)", "data_broker",
     "Profile for {name}: email {email}, phone {phone}, {loc}. Updated monthly."),
    ("forum-demo.example", "Community Forum (demo)", "forum",
     "Thread: {name} ({user}) posted about moving to {loc}."),
    ("directory-demo.example", "Business Directory (demo)", "directory",
     "{name} — {employer}, {loc}. Contact details listed."),
]  # fmt: skip

_NEWS_SITES = [
    ("dailynews-demo.example", "The Daily Demo", "Staff reporter",
     "{name} of {employer} spoke at a community event in {loc}."),
    ("localgazette-demo.example", "Local Gazette (demo)", "J. Writer",
     "Residents including {name} attended a council meeting about road repairs."),
]  # fmt: skip


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:60]


class DemoSearchProvider:
    code = "demo"
    is_demo = True
    supports = {"web", "news"}

    def __init__(self, context: dict | None = None):
        # Optional context the engine passes (other identifiers), so demo snippets look realistic.
        self.context = context or {}

    def search(self, query, kind, limit=20):
        terms = _QUOTED.findall(query) or [query]
        primary = terms[0]
        ctx = {
            "name": self.context.get("name", primary),
            "loc": self.context.get("location", "Springfield"),
            "phone": self.context.get("phone", "[phone withheld in demo]"),
            "email": self.context.get("email", "[email withheld in demo]"),
            "user": self.context.get("username", "user"),
            "employer": self.context.get("employer", "Example Ltd"),
        }
        if "@" in primary or primary.startswith("+") or primary.replace(" ", "").isdigit():
            # Email/phone query: only the data broker "holds" it.
            sites = [_WEB_SITES[1]] if kind == "web" else []
        elif kind == "web":
            sites = _WEB_SITES
        else:
            sites = _NEWS_SITES
        seed = int(hashlib.sha256(primary.encode()).hexdigest(), 16)
        results = []
        for i, site in enumerate(sites[:limit]):
            domain, site_name = site[0], site[1]
            snippet = site[-1].format(**ctx)
            url = f"https://{domain}/{_slug(primary)}-{(seed >> (i * 8)) % 997}"
            results.append(
                RawResult(
                    url=url,
                    title=f"{ctx['name']} — {site_name}",
                    snippet=snippet,
                    kind=kind,
                    site_name=site_name,
                    published_at=datetime.now(UTC) - timedelta(days=30 + (seed >> i) % 900) if kind == "news" else None,
                    author=site[2] if kind == "news" else None,
                    provider_code=self.code,
                    is_demo=True,
                    extra={"category_hint": site[2]} if kind == "web" else {"category_hint": "news"},
                )
            )
        return results
