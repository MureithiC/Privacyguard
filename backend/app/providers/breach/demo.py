"""DEMO breach provider: a fixed catalogue of fictional breaches on `.example` domains.

Used in development so alerts and remediation can be exercised without an HIBP key.
Every record is flagged is_demo and the registry refuses this provider in production.
"""

from __future__ import annotations

import hashlib
from datetime import UTC, date, datetime

from app.providers.breach.base import BreachRecord

CATALOGUE = [
    BreachRecord("demo", "DemoShop2021", "DemoShop (demo)", "demoshop.example", date(2021, 3, 14),
                 datetime(2021, 6, 1, tzinfo=UTC), 1_200_000,
                 ["Email addresses", "Passwords", "Names", "Phone numbers"],
                 "Fictional breach used for demonstrations.", is_demo=True),
    BreachRecord("demo", "DemoForum2019", "DemoForum (demo)", "demoforum.example", date(2019, 8, 2),
                 datetime(2019, 10, 9, tzinfo=UTC), 340_000,
                 ["Email addresses", "Usernames", "IP addresses"],
                 "Fictional breach used for demonstrations.", is_demo=True),
    BreachRecord("demo", "DemoDating2020", "DemoDating (demo)", "demodating.example", date(2020, 1, 20),
                 datetime(2020, 2, 1, tzinfo=UTC), 90_000,
                 ["Email addresses", "Passwords", "Sexual orientations"],
                 "Fictional sensitive breach used for demonstrations.", is_sensitive=True, is_demo=True),
]  # fmt: skip


class DemoBreachProvider:
    code = "demo"
    is_demo = True

    def breaches_for_email(self, email: str) -> list[BreachRecord]:
        local = email.split("@")[0].lower()
        if local.startswith(("clean", "safe", "none")):
            return []
        h = int(hashlib.sha256(email.strip().lower().encode()).hexdigest(), 16)
        # Deterministic: every demo email is in 1–3 demo breaches.
        return [b for i, b in enumerate(CATALOGUE) if i == 0 or (h >> i) & 1]
