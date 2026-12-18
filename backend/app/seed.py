"""Seed reference data: plans, legal rules, request templates, providers.

    python -m app.seed            # reference data only (safe in production)
    python -m app.seed --demo     # + demo organisations with contacts on reserved .example domains
"""

from __future__ import annotations

import sys

from sqlalchemy import select

from app.db.models import (
    ContentCategory,
    DiscoveryProvider,
    JurisdictionRule,
    Organisation,
    PrivacyContact,
    SubmissionChannel,
)
from app.db.session import get_sessionmaker
from app.modules.billing.service import seed_plans
from app.modules.common import now
from app.modules.legal.registry import FRAMEWORKS
from app.modules.legal.templates import seed_templates

PROVIDERS = [
    {"code": "brave", "name": "Brave Search API", "kind": "search", "terms_url": "https://api-dashboard.search.brave.com/terms-of-service", "rate_limit_per_minute": 60},
    {"code": "hibp", "name": "Have I Been Pwned", "kind": "breach", "terms_url": "https://haveibeenpwned.com/API/v3#AcceptableUse", "rate_limit_per_minute": 10},
    {"code": "demo", "name": "Demo provider (synthetic data)", "kind": "search", "is_demo": True},
]  # fmt: skip

# Demo organisations use RFC 2606 reserved domains: these are fictional, so a "verified" contact on them
# cannot mislead anyone and mail to them is undeliverable. Never seed real-world contacts without review.
DEMO_ORGS = [
    ("PeopleFinder (demo)", "peoplefinder-demo.example", "US", ContentCategory.people_search,
     SubmissionChannel.email, "privacy@peoplefinder-demo.example", "opt_out"),
    ("DataBroker Hub (demo)", "databroker-demo.example", "GB", ContentCategory.data_broker,
     SubmissionChannel.email, "dpo@databroker-demo.example", "privacy"),
    ("Business Directory (demo)", "directory-demo.example", "KE", ContentCategory.directory,
     SubmissionChannel.portal, "https://directory-demo.example/privacy/request", "privacy"),
]  # fmt: skip


def seed(demo: bool = False) -> None:
    db = get_sessionmaker()()
    try:
        seed_plans(db)
        for fw in FRAMEWORKS:
            if not db.scalar(select(JurisdictionRule).where(JurisdictionRule.framework_code == fw["code"], JurisdictionRule.version == 1)):
                definition = {k: v for k, v in fw.items() if k not in ("last_reviewed",)}
                db.add(JurisdictionRule(framework_code=fw["code"], version=1, jurisdiction=fw["jurisdiction"],
                                        legislation=fw["legislation"], definition=definition, last_reviewed=fw["last_reviewed"]))  # fmt: skip
        seed_templates(db)
        for p in PROVIDERS:
            if not db.scalar(select(DiscoveryProvider).where(DiscoveryProvider.code == p["code"])):
                db.add(DiscoveryProvider(**p))
        if demo:
            for name, domain, country, cat, channel, value, purpose in DEMO_ORGS:
                org = db.scalar(select(Organisation).where(Organisation.primary_domain == domain))
                if not org:
                    org = Organisation(name=name, primary_domain=domain)
                    db.add(org)
                org.name, org.country, org.category, org.is_demo = name, country, cat, True
                org.targets_markets = ["US", "GB", "KE", "DE", "FR", "BR", "CA", "AU"]
                db.flush()
                if not org.contacts:
                    db.add(PrivacyContact(organisation_id=org.id, channel=channel, value=value, purpose=purpose,
                                          source_url=f"https://{domain}/privacy", verified_at=now(),
                                          instructions="Demo contact on a reserved .example domain."))  # fmt: skip
        db.commit()
    finally:
        db.close()


if __name__ == "__main__":
    seed(demo="--demo" in sys.argv)
    print("Seed complete" + (" (with demo organisations)" if "--demo" in sys.argv else ""))
