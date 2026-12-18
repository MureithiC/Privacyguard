"""Free, key-less sources: XposedOrNot (breaches), GDELT (news), California Data Broker Registry, user-reported pages.

XposedOrNot fixtures are trimmed copies of live responses captured in December 2026."""

from __future__ import annotations

import json
import pathlib

import httpx
import pytest

from app.core.config import Settings
from app.core.errors import ProviderError, RateLimited
from app.core.ratelimit import get_rate_limiter
from app.db.models import IdentifierType
from app.modules.discovery.analysis import IdentifierValue
from app.modules.discovery.service import plan_queries
from app.providers.breach.xposedornot import XposedOrNotProvider
from app.providers.search import gdelt
from app.providers.search.gdelt import GdeltNewsProvider, gdelt_query, parse_articles

FIX = pathlib.Path(__file__).parent / "fixtures"
ANALYTICS = json.loads((FIX / "xon_breach_analytics.json").read_text())
CATALOGUE = json.loads((FIX / "xon_breaches.json").read_text())


def xon(handler) -> tuple[XposedOrNotProvider, list[httpx.Request]]:
    calls: list[httpx.Request] = []

    def _h(req: httpx.Request):
        calls.append(req)
        return handler(req)

    return XposedOrNotProvider(daily_budget=50, client=httpx.Client(transport=httpx.MockTransport(_h))), calls


def live_like(req: httpx.Request) -> httpx.Response:
    if req.url.path == "/v1/breaches":
        return httpx.Response(200, json=CATALOGUE)
    if req.url.params.get("email") == "clean@example.org":
        return httpx.Response(200, json={"Error": "Not found", "email": None})
    return httpx.Response(200, json=ANALYTICS)


@pytest.fixture(autouse=True)
def _fresh_limits():
    get_rate_limiter().reset()


# ───────── XposedOrNot ─────────
def test_xposedornot_parses_live_response_and_flags_sensitive():
    p, calls = xon(live_like)
    recs = {r.provider_ref: r for r in p.breaches_for_email("someone@example.com")}
    assert set(recs) == {"Doordash-2026", "BreachForums-2026", "NetEase"}
    d = recs["Doordash-2026"]
    assert d.domain == "doordash.com" and d.pwn_count == 6898474 and "Phone numbers" in d.data_classes
    assert d.breach_date.year == 2026 and d.is_verified and not d.is_sensitive
    assert recs["NetEase"].is_sensitive  # sensitivity comes from the catalogue
    assert calls[0].url.params["email"] == "someone@example.com"


def test_xposedornot_not_found_is_empty_and_results_are_cached():
    p, calls = xon(live_like)
    assert p.breaches_for_email("clean@example.org") == []
    assert p.breaches_for_email("Clean@Example.org ") == []  # same address: served from cache
    assert len(calls) == 1


def test_xposedornot_unknown_sensitivity_is_treated_as_sensitive():
    def no_catalogue(req):
        return httpx.Response(503) if req.url.path == "/v1/breaches" else httpx.Response(200, json=ANALYTICS)

    p, _ = xon(no_catalogue)
    assert all(r.is_sensitive for r in p.breaches_for_email("x@example.com"))


def test_xposedornot_rate_limit_and_daily_budget():
    p, _ = xon(lambda req: httpx.Response(429, json={"retry_after": 60}))
    with pytest.raises(ProviderError) as e:
        p.breaches_for_email("a@example.com")
    assert e.value.code == "provider_rate_limited"
    get_rate_limiter().reset()  # the 429 above used one unit of today's budget
    p2, _ = xon(live_like)
    p2._budget = 2
    p2.breaches_for_email("1@example.com")
    p2.breaches_for_email("2@example.com")
    with pytest.raises(RateLimited):
        p2.breaches_for_email("3@example.com")


# ───────── GDELT ─────────
def test_gdelt_query_syntax():
    assert gdelt_query('"Amina Otieno"') == '"Amina Otieno"'
    assert gdelt_query('"Amina Otieno" "Acme Kenya Ltd"') == '"Amina Otieno" "Acme Kenya Ltd"'
    assert gdelt_query('"Al"') is None  # too short for GDELT
    assert gdelt_query('"ada@example.com"') is None


def test_gdelt_parses_articles_and_handles_empty_and_text_replies(monkeypatch):
    monkeypatch.setattr(gdelt, "_MIN_INTERVAL", 0)
    sample = {"articles": [
        {"url": "https://www.nation.africa/kenya/news/story-1", "title": "Amina Otieno named CEO", "seendate": "20261210T081500Z",
         "domain": "nation.africa", "language": "English", "sourcecountry": "Kenya"},
        {"url": "javascript:alert(1)", "title": "bad"}, "junk"]}  # fmt: skip
    res = parse_articles(sample)
    assert len(res) == 1 and res[0].kind == "news" and res[0].published_at.day == 10 and res[0].site_name == "nation.africa"

    replies = iter([httpx.Response(200, json=sample), httpx.Response(200, text=""),
                    httpx.Response(200, text="Please limit requests to one every 5 seconds")])  # fmt: skip
    seen = []
    client = httpx.Client(transport=httpx.MockTransport(lambda req: seen.append(req) or next(replies)))
    p = GdeltNewsProvider(client=client)
    assert len(p.search('"Amina Otieno"', "news")) == 1
    assert seen[0].url.params["mode"] == "ArtList" and seen[0].url.params["format"] == "JSON"
    assert p.search('"Amina Otieno"', "news") == []
    with pytest.raises(ProviderError):
        p.search('"Amina Otieno"', "news")
    assert p.search('"Amina Otieno"', "web") == []  # news only


def test_news_queries_are_not_crowded_out():
    ids = [IdentifierValue(str(i), IdentifierType.username, f"user{i}") for i in range(20)]
    ids += [IdentifierValue("n", IdentifierType.full_name, "Amina Otieno"), IdentifierValue("e", IdentifierType.employer, "Acme")]
    q = plan_queries(ids, ["web", "news"])
    assert len(q) <= 12 and [x.text for x in q if x.kind == "news"] == ['"Amina Otieno"', '"Amina Otieno" "Acme"']


def test_free_provider_setting():
    s = Settings(environment="staging", search_providers=["free"], breach_providers=["free"])
    assert s.search_providers == ["gdelt", "hackernews", "wikipedia"] and s.breach_providers == ["xposedornot"]
    s = Settings(environment="staging", search_providers=["free"], breach_providers=["free"], brave_api_key="k", hibp_api_key="h")
    assert s.search_providers[-1] == "brave" and s.breach_providers == ["hibp"]


# ───────── California Data Broker Registry ─────────
def test_registry_import_is_idempotent_and_uses_official_contacts(db):
    from sqlalchemy import select

    from app.db.models import Organisation, PrivacyContact
    from app.modules.legal.broker_registry import CA_REGISTRY_PAGE, import_california

    text = (FIX / "ca_registry_sample.csv").read_text()
    first = import_california(db, text)
    assert first["brokers"] == 2 and first["skipped"] == 2  # duplicate site and missing website
    assert import_california(db, text)["contacts_added"] == 0
    org = db.scalar(select(Organisation).where(Organisation.primary_domain == "01advertising.com"))
    contacts = {c.purpose: c for c in db.scalars(select(PrivacyContact).where(PrivacyContact.organisation_id == org.id))}
    assert contacts["privacy"].value == "privacy@01advertising.com"  # the first registration, not the duplicate
    assert contacts["privacy"].source_url == CA_REGISTRY_PAGE and contacts["privacy"].verified_at is not None
    assert contacts["rights_page"].value.startswith("https://www.01advertising.com/")


def test_broker_directory_and_one_tap_opt_out(user, db):
    from app.modules.legal.broker_registry import import_california

    import_california(db, (FIX / "ca_registry_sample.csv").read_text())
    r = user.get("/api/v1/brokers", params={"q": "01adv"})
    assert r.status_code == 200
    b = r.json()["data"][0]
    assert b["privacy_email"] == "privacy@01advertising.com" and b["source"] == "California Data Broker Registry"
    assert r.json()["meta"]["drop"]["url"].startswith("https://privacy.ca.gov/")
    r = user.post(f"/api/v1/brokers/{b['id']}/opt-out", json={"profile_id": user.primary_profile()["id"]})
    assert r.status_code == 201, r.text
    req = r.json()["data"]
    assert req["status"] == "awaiting_approval" and req["channel"] == "email" and req["recipient"] == "privacy@01advertising.com"
    # Still needs the user's explicit approval before anything is sent.
    assert user.post(f"/api/v1/removal-requests/{req['id']}/submit", headers={"Idempotency-Key": "k1"}).status_code == 409


def test_without_real_email_service_real_brokers_become_manual(user, db, monkeypatch):
    """With only the console email backend (test site), never claim a request was emailed to a real company."""
    from app.core.config import get_settings
    from app.modules.legal.broker_registry import import_california

    import_california(db, (FIX / "ca_registry_sample.csv").read_text())
    monkeypatch.setattr(get_settings(), "email_backend", "console")
    b = user.get("/api/v1/brokers", params={"q": "01adv"}).json()["data"][0]
    assert b["can_email"] is False
    req = user.post(f"/api/v1/brokers/{b['id']}/opt-out", json={"profile_id": user.primary_profile()["id"]}).json()["data"]
    assert req["channel"] == "manual" and req["recipient"] == "privacy@01advertising.com"
    assert any("privacy@01advertising.com" in g for g in req["manual_guidance"])


def test_user_can_add_a_page_they_found(user, monkeypatch):
    import socket

    real = socket.getaddrinfo

    def fake(host, *a, **k):  # the sandbox has no public DNS; pretend the test host is a public address
        if host == "people-site.example.net":
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.215.14", 0))]
        return real(host, *a, **k)

    monkeypatch.setattr(socket, "getaddrinfo", fake)
    pid = user.primary_profile()["id"]
    r = user.post("/api/v1/findings/manual", json={"profile_id": pid, "url": "https://people-site.example.net/amina?utm_source=x",
                                                   "title": "Amina's profile", "exposed_types": ["phone", "address", "bogus"]})  # fmt: skip
    assert r.status_code == 201, r.text
    f = r.json()["data"]
    assert f["status"] == "confirmed" and f["confidence_band"] == "strong" and "bogus" not in f["exposed_types"]
    again = user.post("/api/v1/findings/manual", json={"profile_id": pid, "url": "https://people-site.example.net/amina"})
    assert again.json()["data"]["id"] == f["id"]  # same page, no duplicate
    for bad in ("http://127.0.0.1/admin", "http://169.254.169.254/latest", "ftp://example.com/file"):
        assert user.post("/api/v1/findings/manual", json={"profile_id": pid, "url": bad}).status_code in (400, 422)


def test_all_free_gives_everyone_full_features(user, monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "all_free", True)
    for i in range(3):
        r = user.post("/api/v1/profiles", json={"label": f"Child {i}", "relationship": "child", "authority_basis": "Parent and legal guardian"})
        assert r.status_code == 201, r.text
    assert user.get("/api/v1/meta").json()["data"]["all_free"] is True


def test_unknown_website_gets_a_clear_message(user, monkeypatch):
    import socket

    def nope(*a, **k):
        raise socket.gaierror(-2, "Name or service not known")

    monkeypatch.setattr(socket, "getaddrinfo", nope)
    r = user.post("/api/v1/findings/manual", json={"profile_id": user.primary_profile()["id"], "url": "https://no-such-site.example.net/x"})
    assert r.status_code == 400 and r.json()["error"]["code"] == "unknown_host"


def test_outbound_request_urls_never_log_identifiers():
    import logging

    from app.core.logging import configure_logging, redact_text

    assert "jane%40example.com" not in redact_text("GET https://api.xposedornot.com/v1/breach-analytics?email=jane%40example.com")
    configure_logging("INFO")
    assert logging.getLogger("httpx").getEffectiveLevel() >= logging.WARNING
    assert logging.getLogger("httpcore").getEffectiveLevel() >= logging.WARNING
