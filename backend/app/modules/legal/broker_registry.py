"""Import official government data-broker registries into the organisation/contact registry.

Source: California Privacy Protection Agency, Data Broker Registry (https://cppa.ca.gov/data_broker_registry/),
which publishes each registered broker's name, website, primary contact email and the page where consumers can
exercise their privacy rights. These are contacts the brokers themselves filed with a regulator, so they meet the
"official source" rule for automated sending (ADR-0005). Each contact records the registry as its source_url.

Usage: python -m app.modules.legal.broker_registry            (downloads the current file)
       python -m app.modules.legal.broker_registry path.csv   (imports a local copy)
"""

from __future__ import annotations

import csv
import io
import logging
import re
import sys
from dataclasses import dataclass

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import ContentCategory, Organisation, PrivacyContact, SubmissionChannel
from app.modules.common import now
from app.modules.discovery.analysis import registrable_domain

logger = logging.getLogger("privacyguard.broker_registry")

CA_REGISTRY_PAGE = "https://cppa.ca.gov/data_broker_registry/"
CA_REGISTRY_CSV = "https://cppa.ca.gov/data_broker_registry/registry.csv"
CA_DROP_URL = "https://privacy.ca.gov/drop/"
_EMAIL = re.compile(r"^[A-Za-z0-9._%+'-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")


@dataclass
class BrokerRow:
    broker_id: str
    name: str
    dba: str
    website: str
    email: str
    rights_url: str
    country: str


def _col(headers: list[str], prefix: str) -> int | None:
    p = prefix.lower()
    for i, h in enumerate(headers):
        if h.strip().lower().startswith(p):
            return i
    return None


def parse_ca_registry(text: str) -> list[BrokerRow]:
    rows = list(csv.reader(io.StringIO(text)))
    if not rows:
        return []
    h = [x.lstrip("\ufeff") for x in rows[0]]
    idx = {k: _col(h, p) for k, p in {
        "id": "Broker ID", "name": "Data broker name", "dba": "Doing Business As", "website": "Data broker primary website",
        "email": "Data broker primary contact email", "country": "Data broker country",
        "rights": "Data broker's primary website that contains details on how consumers can exercise",
    }.items()}  # fmt: skip
    if idx["name"] is None or idx["website"] is None or idx["email"] is None:
        raise ValueError("Unrecognised registry format: expected name, website and contact email columns")

    def get(r: list[str], key: str) -> str:
        i = idx[key]
        return r[i].strip() if i is not None and i < len(r) else ""

    return [BrokerRow(get(r, "id"), get(r, "name"), get(r, "dba"), get(r, "website"), get(r, "email"), get(r, "rights"),
                      get(r, "country")) for r in rows[1:] if any(c.strip() for c in r)]  # fmt: skip


def _url(value: str) -> str | None:
    v = value.strip().split()[0] if value.strip() else ""
    if not v:
        return None
    if not v.lower().startswith(("http://", "https://")):
        v = "https://" + v
    return v if "." in v else None


def _country(value: str) -> str | None:
    v = value.strip().lower().replace(".", "")
    if v in ("us", "usa", "united states", "united states of america") or "united states" in v:
        return "US"
    return None


def import_rows(db: Session, rows: list[BrokerRow], source_url: str = CA_REGISTRY_PAGE) -> dict:
    stats = {"brokers": 0, "contacts_added": 0, "contacts_updated": 0, "skipped": 0}
    ts = now()
    seen_domains: set[str] = set()
    for r in rows:
        site = _url(r.website)
        domain = registrable_domain(site) if site else None
        email = r.email.strip().strip("<>").replace("mailto:", "")
        if not domain or not r.name or domain in seen_domains:
            # Several registered entities can share one website; the first registration for a domain is used.
            stats["skipped"] += 1
            continue
        seen_domains.add(domain)
        display = r.dba if r.dba and ";" not in r.dba and len(r.dba) <= 80 else r.name
        org = db.scalar(select(Organisation).where(Organisation.primary_domain == domain))
        if org is None:
            org = Organisation(name=display[:200], primary_domain=domain, category=ContentCategory.data_broker)
            db.add(org)
        elif org.is_demo:
            stats["skipped"] += 1
            continue
        org.category = ContentCategory.data_broker
        org.is_ccpa_business = True
        org.country = org.country or _country(r.country)
        org.targets_markets = sorted(set(org.targets_markets or []) | {"US"})
        org.notes = f"California Data Broker Registry, broker ID {r.broker_id}; legal name {r.name}"[:1000]
        db.flush()
        stats["brokers"] += 1
        wanted = []
        if _EMAIL.match(email):
            wanted.append((SubmissionChannel.email, email.lower(), "privacy"))
        rights = _url(r.rights_url)
        if rights:
            wanted.append((SubmissionChannel.portal, rights[:500], "rights_page"))
        for channel, value, purpose in wanted:
            c = db.scalar(select(PrivacyContact).where(PrivacyContact.organisation_id == org.id,
                                                       PrivacyContact.purpose == purpose,
                                                       PrivacyContact.source_url == source_url))  # fmt: skip
            note = f"Published by the broker in the California Data Broker Registry (broker ID {r.broker_id})."
            if c is None:
                db.add(PrivacyContact(organisation_id=org.id, channel=channel, value=value, purpose=purpose,
                                      source_url=source_url, verified_at=ts, instructions=note, active=True))  # fmt: skip
                stats["contacts_added"] += 1
            elif c.value != value or not c.active:
                c.value, c.channel, c.active, c.verified_at, c.instructions = value, channel, True, ts, note
                stats["contacts_updated"] += 1
            else:
                c.verified_at = ts
    db.commit()
    return stats


def import_california(db: Session, csv_text: str | None = None, client: httpx.Client | None = None) -> dict:
    if csv_text is None:
        with client or httpx.Client(timeout=60, headers={"User-Agent": "PrivacyGuard registry import"}) as c:
            resp = c.get(CA_REGISTRY_CSV)
            resp.raise_for_status()
            csv_text = resp.content.decode("utf-8-sig", errors="replace")
    return import_rows(db, parse_ca_registry(csv_text))


if __name__ == "__main__":
    from app.db.session import get_sessionmaker

    text = open(sys.argv[1], encoding="utf-8-sig", errors="replace").read() if len(sys.argv) > 1 else None  # noqa: SIM115
    with get_sessionmaker()() as session:
        try:
            print("California registry import:", import_california(session, text))
        except Exception as exc:  # startup must not fail because a government site is down
            print(f"California registry import skipped: {exc}", file=sys.stderr)
