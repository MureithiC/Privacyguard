"""Authentication, sessions, CSRF, MFA, identity management and tenant isolation."""

from __future__ import annotations

import logging

import pyotp
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.main import app
from tests.conftest import PASSWORD, UserClient, add_identifier, last_code


# ───────── registration & login (FR-AUTH-1..6) ─────────
def test_register_creates_session_profile_and_sends_code(anon, mailer, db):
    r = anon.post("/api/v1/auth/register", json={"email": "ada@example.com", "password": PASSWORD,
                                                 "full_name": "Ada Lovelace", "accept_terms": True})  # fmt: skip
    assert r.status_code == 201
    assert r.cookies.get("pg_session") and r.cookies.get("pg_csrf")
    assert len(mailer.outbox) == 1 and "verification code" in mailer.outbox[0].body
    me = anon.get("/api/v1/auth/me").json()["data"]["user"]
    assert me["email"] == "ada@example.com" and me["email_verified"] is False
    # Password hashed with Argon2id; email stored encrypted.
    row = db.execute(text("select password_hash, email_enc from users")).one()
    assert row.password_hash.startswith("$argon2id$") and "ada@" not in row.email_enc


def test_register_requires_terms_and_strong_password(anon):
    r = anon.post("/api/v1/auth/register", json={"email": "a@example.com", "password": PASSWORD, "accept_terms": False})
    assert r.json()["error"]["code"] == "terms_required"
    r = anon.post("/api/v1/auth/register", json={"email": "a@example.com", "password": "short", "accept_terms": True})
    assert r.json()["error"]["code"] == "weak_password"
    r = anon.post("/api/v1/auth/register", json={"email": "a@example.com", "password": "password123", "accept_terms": True})
    assert r.status_code == 400


def test_duplicate_registration_is_rejected(make_user, anon):
    make_user()
    r = anon.post("/api/v1/auth/register", json={"email": "ADA@example.com", "password": PASSWORD, "accept_terms": True})
    assert r.status_code == 409


def test_login_errors_are_generic(make_user, anon):
    make_user()
    bad_pw = anon.post("/api/v1/auth/login", json={"email": "ada@example.com", "password": "wrong password!!"})
    no_user = anon.post("/api/v1/auth/login", json={"email": "nobody@example.com", "password": "wrong password!!"})
    assert bad_pw.status_code == no_user.status_code == 401
    assert bad_pw.json()["error"] == no_user.json()["error"]


def test_login_logout_and_session_revocation(make_user):
    make_user()
    c = TestClient(app)
    r = c.post("/api/v1/auth/login", json={"email": "ada@example.com", "password": PASSWORD})
    assert r.status_code == 200
    token = r.cookies["pg_session"]
    u = UserClient(c, r.json()["data"])
    assert u.post("/api/v1/auth/logout").status_code == 200
    # Old token no longer works even if replayed.
    c2 = TestClient(app)
    assert c2.get("/api/v1/auth/me", headers={"authorization": f"Bearer {token}"}).status_code == 401


def test_account_lockout_after_repeated_failures(make_user, anon):
    make_user()
    for _ in range(10):
        anon.post("/api/v1/auth/login", json={"email": "ada@example.com", "password": "not the password"})
    r = anon.post("/api/v1/auth/login", json={"email": "ada@example.com", "password": PASSWORD})
    assert r.status_code in (401, 429)  # locked or rate-limited: either way, no session


def test_csrf_required_for_cookie_authenticated_writes(user):
    r = user.c.post("/api/v1/identifiers", json={"profile_id": user.primary_profile()["id"], "type": "username", "value": "ada"})
    assert r.status_code == 403 and r.json()["error"]["code"] == "csrf_failed"
    r = user.c.post("/api/v1/identifiers", json={"profile_id": user.primary_profile()["id"], "type": "username", "value": "ada"},
                    headers={"x-csrf-token": "forged"})  # fmt: skip
    assert r.status_code == 403


def test_mfa_enrol_login_and_disable(user):
    setup = user.post("/api/v1/auth/mfa/setup").json()["data"]
    totp = pyotp.TOTP(setup["secret"])
    assert user.post("/api/v1/auth/mfa/enable", json={"code": "000000" if totp.now() != "000000" else "111111"}).status_code == 400
    assert user.post("/api/v1/auth/mfa/enable", json={"code": totp.now()}).status_code == 200
    c = TestClient(app)
    r = c.post("/api/v1/auth/login", json={"email": "ada@example.com", "password": PASSWORD})
    assert r.status_code == 401 and r.json()["error"]["code"] == "mfa_required"
    r = c.post("/api/v1/auth/login", json={"email": "ada@example.com", "password": PASSWORD, "otp": totp.now()})
    assert r.status_code == 200
    assert user.post("/api/v1/auth/mfa/disable", json={"password": PASSWORD, "code": totp.now()}).json()["data"]["mfa_enabled"] is False


def test_password_change_revokes_other_sessions(user):
    other = TestClient(app)
    other.post("/api/v1/auth/login", json={"email": "ada@example.com", "password": PASSWORD})
    assert other.get("/api/v1/auth/me").status_code == 200
    r = user.post("/api/v1/auth/password", json={"current_password": PASSWORD, "new_password": "a brand new passphrase"})
    assert r.status_code == 200
    assert other.get("/api/v1/auth/me").status_code == 401
    assert user.get("/api/v1/auth/me").status_code == 200


def test_secrets_never_appear_in_logs(anon, caplog, mailer):
    caplog.set_level(logging.DEBUG)
    anon.post("/api/v1/auth/register", json={"email": "leaky@example.com", "password": PASSWORD, "accept_terms": True})
    anon.post("/api/v1/auth/login", json={"email": "leaky@example.com", "password": "wrong password here"})
    from app.core.logging import JsonFormatter

    fmt = JsonFormatter()
    rendered = "\n".join(fmt.format(r) for r in caplog.records)
    assert PASSWORD not in rendered and "wrong password here" not in rendered
    assert "leaky@example.com" not in rendered
    code = last_code(mailer.outbox)
    assert code not in rendered


# ───────── identity (FR-ID-1..5) ─────────
def test_identifiers_are_encrypted_at_rest(user, db):
    add_identifier(user, "phone", "+44 7911 123456")
    rows = db.execute(text("select value_enc, display_hint from personal_identifiers")).all()
    blob = " ".join(r.value_enc for r in rows)
    assert "7911123456" not in blob and "Ada" not in blob and "ada@example.com" not in blob
    assert any(r.display_hint.startswith("+447") and "•" in r.display_hint for r in rows)


def test_phone_normalised_to_e164_and_invalid_rejected(user):
    d = add_identifier(user, "phone", "07911 123456")  # GB national format, user country GB
    assert d["value"] == "+447911123456" and d["verification_status"] == "unverified"
    r = user.post("/api/v1/identifiers", json={"profile_id": user.primary_profile()["id"], "type": "phone", "value": "12"})
    assert r.json()["error"]["code"] == "invalid_phone"


def test_duplicate_identifier_rejected(user):
    add_identifier(user, "username", "ada_l")
    r = user.post("/api/v1/identifiers", json={"profile_id": user.primary_profile()["id"], "type": "username", "value": "@ada_l"})
    assert r.status_code == 409


def test_phone_verification_flow_with_attempt_limit(user, sms):
    d = add_identifier(user, "phone", "+447911123456")
    assert user.post(f"/api/v1/identifiers/{d['id']}/send-code").json()["data"]["channel"] == "sms"
    code = last_code(sms.outbox)
    wrong = "000000" if code != "000000" else "111111"
    r = user.post(f"/api/v1/identifiers/{d['id']}/verify", json={"code": wrong})
    assert r.json()["error"]["code"] == "code_invalid"
    r = user.post(f"/api/v1/identifiers/{d['id']}/verify", json={"code": code})
    assert r.status_code == 200 and r.json()["data"]["verification_status"] == "verified"


def test_code_locks_after_five_wrong_attempts(user, sms):
    d = add_identifier(user, "phone", "+447911123456")
    user.post(f"/api/v1/identifiers/{d['id']}/send-code")
    code = last_code(sms.outbox)
    wrong = "000000" if code != "000000" else "111111"
    for _ in range(5):
        user.post(f"/api/v1/identifiers/{d['id']}/verify", json={"code": wrong})
    r = user.post(f"/api/v1/identifiers/{d['id']}/verify", json={"code": code})
    assert r.json()["error"]["code"] in ("code_locked", "code_expired")


def test_changing_verified_email_requires_reverification(user):
    email_ident = next(i for i in user.primary_profile()["identifiers"] if i["type"] == "email")
    assert email_ident["verification_status"] == "verified"
    r = user.patch(f"/api/v1/identifiers/{email_ident['id']}", json={"value": "new@example.com"})
    assert r.json()["data"]["verification_status"] == "unverified"


def test_free_plan_allows_one_profile(user):
    r = user.post("/api/v1/profiles", json={"label": "Second"})
    assert r.status_code == 402 and r.json()["error"]["code"] == "plan_limit"


def test_family_profile_requires_authority(user):
    user.post("/api/v1/billing/plan", json={"plan_code": "family"})
    r = user.post("/api/v1/profiles", json={"label": "My son", "relationship_to_owner": "child"})
    assert r.json()["error"]["code"] == "authority_required"
    r = user.post("/api/v1/profiles", json={"label": "My son", "relationship_to_owner": "child", "authority_basis": "Parent of a minor"})
    assert r.status_code == 201


# ───────── tenant isolation (NFR-SEC-2) ─────────
def test_user_cannot_access_another_users_data(make_user):
    a = make_user("ada@example.com", "Ada Lovelace")
    b = make_user("bob@example.com", "Bob Builder")
    a_profile = a.primary_profile()
    a_ident = a_profile["identifiers"][0]
    a.post("/api/v1/scans", json={"profile_id": a_profile["id"]})
    a_finding = a.get("/api/v1/findings").json()["data"][0]

    assert b.get(f"/api/v1/profiles/{a_profile['id']}").status_code == 404
    assert b.patch(f"/api/v1/profiles/{a_profile['id']}", json={"label": "pwned"}).status_code == 404
    assert b.delete(f"/api/v1/profiles/{a_profile['id']}").status_code == 404
    assert b.patch(f"/api/v1/identifiers/{a_ident['id']}", json={"label": "x"}).status_code == 404
    assert b.post(f"/api/v1/identifiers/{a_ident['id']}/send-code").status_code == 404
    assert b.post("/api/v1/identifiers", json={"profile_id": a_profile["id"], "type": "username", "value": "x"}).status_code == 404
    assert b.post("/api/v1/scans", json={"profile_id": a_profile["id"]}).status_code == 404
    assert b.get(f"/api/v1/findings/{a_finding['id']}").status_code == 404
    assert b.post(f"/api/v1/findings/{a_finding['id']}/confirm").status_code == 404
    assert b.post("/api/v1/removal-requests", json={"finding_id": a_finding["id"], "request_type": "erasure"}).status_code == 404
    assert b.get("/api/v1/findings").json()["data"] == []
    assert all(p["id"] != a_profile["id"] for p in b.get("/api/v1/profiles").json()["data"])


def test_unauthenticated_requests_are_rejected(anon):
    for path in ("/api/v1/profiles", "/api/v1/findings", "/api/v1/removal-requests", "/api/v1/alerts", "/api/v1/breaches"):
        assert anon.get(path).status_code == 401


def test_demo_codes_only_returned_when_enabled(anon, monkeypatch):
    from app.core.config import get_settings

    body = {"email": "demo-codes@example.com", "password": "a long enough passphrase 42", "accept_terms": True}
    r = anon.post("/api/v1/auth/register", json=body)
    assert "demo_code" not in r.json()["data"]
    monkeypatch.setattr(get_settings(), "demo_show_codes", True)
    csrf = r.json()["data"]["csrf_token"]
    code = anon.post("/api/v1/auth/verify-email/request", json={}, headers={"X-CSRF-Token": csrf}).json()["data"]["demo_code"]
    assert len(code) == 6
    assert anon.post("/api/v1/auth/verify-email", json={"code": code}, headers={"X-CSRF-Token": csrf}).status_code == 200
