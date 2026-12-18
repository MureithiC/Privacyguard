"""Unit tests: crypto, logging redaction, config guards, discovery analysis, legal engine."""

from __future__ import annotations

import base64
import json
import logging
import os

import pytest

from app.core.config import Settings
from app.core.crypto import CryptoError, FieldCipher
from app.core.errors import Conflict
from app.core.logging import JsonFormatter, redact, redact_text
from app.db.models import ContentCategory, IdentifierType
from app.db.models import RequestStatus as S
from app.modules.discovery.analysis import (
    IdentifierValue,
    assess_eligibility,
    canonical_url,
    classify,
    registrable_domain,
    score,
)
from app.modules.legal.engine import LegalContext, assess
from app.modules.removal.state import check_transition

K1 = base64.b64encode(b"a" * 32).decode()
K2 = base64.b64encode(b"b" * 32).decode()
FP = base64.b64encode(b"f" * 32).decode()


# ───────── crypto (NFR-SEC-1, FR-ID-3) ─────────
def test_encrypt_roundtrip_and_context_binding():
    c = FieldCipher(f"k1:{K1}", FP)
    token = c.encrypt("ada@example.com", "ctx:user1")
    assert "ada" not in token and token.startswith("v1:k1:")
    assert c.decrypt(token, "ctx:user1") == "ada@example.com"
    with pytest.raises(CryptoError):
        c.decrypt(token, "ctx:user2")  # ciphertext moved to another owner fails


def test_tampered_ciphertext_rejected():
    c = FieldCipher(f"k1:{K1}", FP)
    token = c.encrypt("secret", "x")
    raw = bytearray(base64.b64decode(token.split(":", 2)[2]))
    raw[-1] ^= 1
    with pytest.raises(CryptoError):
        c.decrypt("v1:k1:" + base64.b64encode(bytes(raw)).decode(), "x")


def test_key_rotation_decrypts_old_and_encrypts_with_new():
    old = FieldCipher(f"k1:{K1}", FP).encrypt("value", "x")
    rotated = FieldCipher(f"k2:{K2},k1:{K1}", FP)
    assert rotated.decrypt(old, "x") == "value"
    assert rotated.needs_rotation(old)
    assert rotated.encrypt("value", "x").startswith("v1:k2:")


def test_fingerprint_is_normalised_and_keyed():
    c = FieldCipher(f"k1:{K1}", FP)
    assert c.fingerprint("email", " Ada@Example.COM ") == c.fingerprint("email", "ada@example.com")
    assert c.fingerprint("email", "ada@example.com") != c.fingerprint("username", "ada@example.com")
    other = FieldCipher(f"k1:{K1}", base64.b64encode(b"g" * 32).decode())
    assert other.fingerprint("email", "ada@example.com") != c.fingerprint("email", "ada@example.com")


def test_bad_key_length_rejected():
    with pytest.raises(CryptoError):
        FieldCipher("k1:" + base64.b64encode(b"short").decode(), FP)


# ───────── logging redaction (FR-ID-6, NFR-SEC-4) ─────────
def test_redaction_of_text_and_structures():
    t = redact_text("user ada@example.com called +44 20 7946 0958 with password=hunter2hunter2")
    assert "ada@example.com" not in t and "7946" not in t and "hunter2" not in t
    d = redact({"password": "p", "nested": {"api_key": "k", "note": "mail bob@x.io"}, "count": 3})
    assert d["password"] == "[REDACTED]" and d["nested"]["api_key"] == "[REDACTED]"
    assert "bob@x.io" not in d["nested"]["note"] and d["count"] == 3


def test_json_formatter_redacts_message_and_fields():
    rec = logging.LogRecord("t", logging.INFO, __file__, 1, "login for ada@example.com", None, None)
    rec.extra_fields = {"token": "abc", "email": "ada@example.com"}
    out = json.loads(JsonFormatter().format(rec))
    assert "ada@example.com" not in json.dumps(out)
    assert out["fields"]["token"] == "[REDACTED]"


# ───────── configuration guards ─────────
def test_production_refuses_dev_secrets_and_demo_providers():
    with pytest.raises(ValueError) as exc:
        Settings(environment="production")
    msg = str(exc.value)
    assert "DATA_ENCRYPTION_KEYS" in msg and "demo providers" in msg and "COOKIE_SECURE" in msg


def test_production_accepts_real_configuration():
    s = Settings(environment="production", data_encryption_keys=f"k1:{K1}", fingerprint_key=FP, secret_key="x" * 40,
                 search_providers=["brave"], breach_providers=["hibp"], cookie_secure=True, email_backend="smtp")
    assert s.is_production


# ───────── discovery analysis (FR-DISC-3/4/5) ─────────
def test_canonical_url_strips_tracking_and_normalises():
    a = canonical_url("http://WWW.Example.com/path/?utm_source=x&b=2&a=1#frag")
    b = canonical_url("https://example.com/path?a=1&b=2")
    assert a == b == "https://example.com/path?a=1&b=2"


def test_registrable_domain_handles_multi_part_tlds():
    assert registrable_domain("https://news.bbc.co.uk/x") == "bbc.co.uk"
    assert registrable_domain("https://www.nation.africa/kenya") == "nation.africa"
    assert registrable_domain("https://a.b.standardmedia.co.ke") == "standardmedia.co.ke"


def test_classification():
    assert classify("spokeo.com", None, None, "web") == ContentCategory.people_search
    assert classify("unknown.org", "Background check and public records for John", None, "web") == ContentCategory.people_search
    assert classify("anything.com", None, None, "news") == ContentCategory.news
    assert classify("unknown.org", "Hello", "world", "web") == ContentCategory.search_result


IDS = [
    IdentifierValue("n", IdentifierType.full_name, "Ada Lovelace"),
    IdentifierValue("e", IdentifierType.email, "ada@example.com"),
    IdentifierValue("p", IdentifierType.phone, "+447700900123"),
    IdentifierValue("l", IdentifierType.location, "London"),
]


def test_name_only_match_is_capped_as_possible():
    m = score(IDS, "Ada Lovelace — profile", "Ada Lovelace lives somewhere", ContentCategory.people_search)
    assert m.confidence < 0.40 and m.band == "possible"
    assert any("only a name" in r for r in m.reasons)


def test_multi_attribute_match_is_strong():
    m = score(IDS, "Ada Lovelace", "Ada Lovelace, London. Phone 07700 900123, ada@example.com", ContentCategory.people_search)
    assert m.band == "strong" and set(m.matched_types) >= {"full_name", "phone", "email", "location"}
    assert "phone" in m.exposed_types and "email" in m.exposed_types


def test_unrelated_page_does_not_match():
    m = score(IDS, "Grace Hopper", "Compilers", ContentCategory.search_result)
    assert m.matched_ids == [] and m.confidence == 0


def test_eligibility_by_category():
    e, action = assess_eligibility(ContentCategory.news, "strong", "confirmed")
    assert "erasure" not in e["suggested_types"] and "rectification" in e["suggested_types"]
    e, _ = assess_eligibility(ContentCategory.data_broker, "strong", "confirmed")
    assert "data_broker_opt_out" in e["suggested_types"]
    e, action = assess_eligibility(ContentCategory.forum, "possible", "new")
    assert action.startswith("Confirm")
    e, _ = assess_eligibility(ContentCategory.forum, "strong", "rejected")
    assert e["eligible"] is False


# ───────── legal engine (FR-LEGAL-2/3) ─────────
def _codes(result):
    return {a["code"]: a for a in result["applicable"]}


def test_gdpr_applies_to_eu_user_and_eu_org():
    r = assess(LegalContext("erasure", "DE", org_country="FR"))
    assert _codes(r)["GDPR"]["status"] == "likely" and _codes(r)["GDPR"]["article"] == "Art. 17"
    assert r["response_deadline_days"] == 30 and "not legal advice" in r["disclaimer"]


def test_gdpr_for_non_eu_org_is_only_possible_unless_targeting():
    assert _codes(assess(LegalContext("erasure", "DE", org_country="US")))["GDPR"]["status"] == "possible"
    r = assess(LegalContext("erasure", "DE", org_country="US", org_targets_markets=["DE"]))
    assert _codes(r)["GDPR"]["status"] == "likely"


def test_ccpa_only_for_california_residents():
    assert "CCPA" not in _codes(assess(LegalContext("erasure", "US", user_region="US-NY")))
    assert _codes(assess(LegalContext("erasure", "US", user_region="US-CA")))["CCPA"]["status"] == "possible"
    assert "CCPA" not in _codes(assess(LegalContext("erasure", "US", user_region="US-CA", org_is_ccpa_business=False)))


def test_australia_has_no_general_erasure_right():
    r = assess(LegalContext("erasure", "AU", org_country="AU"))
    assert "AU_PRIVACY" not in _codes(r)
    assert _codes(assess(LegalContext("rectification", "AU", org_country="AU")))["AU_PRIVACY"]["article"] == "APP 13"


def test_kenya_applies_to_kenyan_user():
    r = assess(LegalContext("erasure", "KE", org_country="US"))
    assert _codes(r)["KE_DPA"]["status"] == "likely"


def test_journalism_downgrades_erasure():
    r = assess(LegalContext("erasure", "GB", org_country="GB", content_category="news", is_journalism=True))
    a = _codes(r)["UK_GDPR"]
    assert a["status"] == "possible" and a["exemptions_flagged"]


def test_canada_deindexing_only_for_quebec():
    assert "CA_PIPEDA" not in _codes(assess(LegalContext("deindexing", "CA", user_region="CA-ON")))
    assert "CA_PIPEDA" in _codes(assess(LegalContext("deindexing", "CA", user_region="CA-QC")))


def test_no_applicable_law_falls_back_to_generic():
    r = assess(LegalContext("erasure", "JP", org_country="JP"))
    assert r["applicable"] == [] and r["template_framework"] == "GENERIC"


# ───────── state machine (FR-REM-9) ─────────
def test_state_machine_rejects_skipping_approval():
    with pytest.raises(Conflict):
        check_transition(S.draft, S.submitted)
    with pytest.raises(Conflict):
        check_transition(S.awaiting_approval, S.submitted)
    check_transition(S.ready_to_submit, S.submitted)
    with pytest.raises(Conflict):
        check_transition(S.closed, S.draft)


def test_production_refuses_dev_mailbox():
    with pytest.raises(ValueError) as exc:
        Settings(environment="production", data_encryption_keys=f"k1:{K1}", fingerprint_key=FP, secret_key="x" * 40,
                 search_providers=["brave"], breach_providers=["hibp"], cookie_secure=True, email_backend="smtp", dev_mailbox=True)
    assert "DEV_MAILBOX" in str(exc.value)


def test_reseeding_publishes_changed_template_wording(db):
    """Template wording changes reach existing databases as a new version (runbook §6)."""
    from sqlalchemy import select

    from app.db.models import LegalRequestTemplate
    from app.modules.legal import templates

    t = db.scalar(select(LegalRequestTemplate).where(LegalRequestTemplate.framework_code == "GDPR"))
    v = t.version
    t.body_template = "old wording"
    db.flush()
    templates.seed_templates(db)
    assert t.body_template == templates.BODY and t.version == v + 1
    templates.seed_templates(db)
    assert t.version == v + 1  # unchanged wording does not bump the version


def test_platform_database_urls_and_generated_secrets_are_accepted():
    s = Settings(environment="staging", database_url="postgres://u:p@h:5432/db",
                 data_encryption_keys="not-base64-platform-secret", fingerprint_key="another generated secret")
    assert s.database_url == "postgresql+psycopg://u:p@h:5432/db"
    assert s.data_encryption_keys.startswith("k1:")
    FieldCipher(s.data_encryption_keys, s.fingerprint_key)  # usable keys
    good = base64.b64encode(os.urandom(32)).decode()
    assert Settings(environment="staging", data_encryption_keys=good).data_encryption_keys == f"k1:{good}"


def test_production_refuses_demo_codes_and_weak_bare_keys():
    with pytest.raises(ValueError, match="DEMO_SHOW_CODES"):
        Settings(environment="production", data_encryption_keys=f"k1:{K1}", fingerprint_key=FP, secret_key="x" * 40,
                 search_providers=["brave"], breach_providers=["hibp"], cookie_secure=True, email_backend="smtp",
                 demo_show_codes=True)
    with pytest.raises(ValueError, match="32-byte"):
        Settings(environment="production", data_encryption_keys="short", fingerprint_key=FP, secret_key="x" * 40,
                 search_providers=["brave"], breach_providers=["hibp"], cookie_secure=True, email_backend="smtp")


def test_auto_providers_use_real_services_only_when_keys_are_set():
    s = Settings(environment="staging", search_providers=["auto"], breach_providers=["auto"])
    assert s.search_providers == ["demo"] and s.breach_providers == ["demo"]
    s = Settings(environment="staging", search_providers=["auto"], breach_providers=["auto"], brave_api_key="b", hibp_api_key="h")
    assert s.search_providers == ["brave"] and s.breach_providers == ["hibp"]
    with pytest.raises(ValueError, match="demo providers"):  # production never falls back to demo
        Settings(environment="production", data_encryption_keys=f"k1:{K1}", fingerprint_key=FP, secret_key="x" * 40,
                 search_providers=["auto"], breach_providers=["auto"], brave_api_key="b", cookie_secure=True, email_backend="smtp")
