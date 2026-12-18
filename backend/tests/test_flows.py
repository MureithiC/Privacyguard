"""Quick Check, discovery, news, removal requests, breach monitoring, alerts, monitoring, account lifecycle."""

from __future__ import annotations

import uuid
from datetime import timedelta

from sqlalchemy import text, update

from app.db.base import Base
from app.db.models import ExposureFinding, FindingStatus, RemovalRequest
from app.modules.common import now
from app.modules.monitoring.service import UnsafeUrl, assert_public_url, sweep_deadlines
from app.providers import registry
from app.providers.breach.demo import DemoBreachProvider
from app.providers.search.base import RawResult
from tests.conftest import PASSWORD, add_identifier, findings, scan


def _row_counts(db) -> dict:
    return {t.name: db.execute(text(f'select count(*) from "{t.name}"')).scalar() for t in Base.metadata.sorted_tables}


# ───────── Quick Check (FR-QC) ─────────
def test_quick_check_works_without_account_and_stores_nothing(anon, db):
    before = _row_counts(db)
    r = anon.post("/api/v1/quick-check", json={"email": "someone@example.com", "full_name": "Ada Lovelace", "location": "London"})
    assert r.status_code == 200, r.text
    d = r.json()["data"]
    assert d["breaches"]["count"] >= 1 and d["demo_data"] is True
    assert d["footprint"]["total"] >= 1
    assert d["next_step"]["action"] == "register"
    db.expire_all()
    assert _row_counts(db) == before  # nothing persisted


def test_quick_check_hides_sensitive_breaches_and_details(anon):
    r = anon.post("/api/v1/quick-check", json={"email": "someone@example.com", "full_name": "Ada Lovelace"}).json()["data"]
    titles = [b["title"] for b in r["breaches"]["items"]]
    assert not any("Dating" in t for t in titles)  # demo sensitive breach never shown anonymously
    body = str(r["footprint"])
    assert "http" not in body and ".example" not in body and "PeopleFinder" not in body  # counts only


def test_quick_check_is_rate_limited(anon, monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "quick_check_per_hour", 2)
    for _ in range(2):
        assert anon.post("/api/v1/quick-check", json={"email": "a@example.com"}).status_code == 200
    r = anon.post("/api/v1/quick-check", json={"email": "a@example.com"})
    assert r.status_code == 429 and "account" in r.json()["error"]["message"]


def test_quick_check_requires_some_input(anon):
    assert anon.post("/api/v1/quick-check", json={}).status_code == 422


# ───────── discovery (FR-DISC) ─────────
def test_scan_creates_scored_findings(user):
    add_identifier(user, "location", "London")
    job = scan(user)
    assert job["status"] == "completed" and job["findings_new"] >= 4
    fs = findings(user)
    assert all(f["is_demo"] for f in fs)  # demo data is always labelled
    assert {f["category"] for f in fs} >= {"people_search", "news"}
    broker = next(f for f in fs if f["category"] == "data_broker")
    assert broker["confidence_band"] == "strong" and "email" in broker["exposed_types"]


def test_rescan_deduplicates_findings(user):
    scan(user)
    n = len(findings(user))
    job = scan_again(user)
    assert len(findings(user)) == n and job["findings_new"] == 0 and job["findings_updated"] >= 1


def scan_again(u):
    u.post("/api/v1/billing/plan", json={"plan_code": "personal"})
    return scan(u)


def test_unverified_email_is_not_used_for_discovery(make_user):
    u = make_user(verify=False)
    queries: list[str] = []

    class Spy:
        code, is_demo, supports = "spy", True, {"web", "news"}

        def search(self, q, kind, limit=20):
            queries.append(q)
            return []

    registry.set_override("search", [Spy()])
    scan(u)
    assert queries and not any("ada@example.com" in q for q in queries)
    assert any("Ada Lovelace" in q for q in queries)


def test_false_match_can_be_rejected_and_is_excluded(user):
    scan(user)
    f = findings(user)[0]
    assert user.post(f"/api/v1/findings/{f['id']}/reject").json()["data"]["status"] == "rejected"
    assert all(x["id"] != f["id"] for x in findings(user))
    r = user.post("/api/v1/removal-requests", json={"finding_id": f["id"], "request_type": "erasure"})
    assert r.json()["error"]["code"] == "finding_rejected"


def test_findings_filtering_sorting_and_pagination(user):
    scan(user)
    news = findings(user, kind="news")
    assert news and all(f["kind"] == "news" for f in news)
    r = user.get("/api/v1/findings", params={"page_size": 2, "page": 1}).json()
    assert len(r["data"]) == 2 and r["meta"]["total"] >= 4
    conf = [f["confidence"] for f in findings(user, sort="confidence")]
    assert conf == sorted(conf, reverse=True)
    assert all("peoplefinder" in f["domain"] for f in findings(user, q="peoplefinder"))


def test_provider_failure_marks_scan_partial_or_failed(user):
    from app.core.errors import ProviderError

    class Broken:
        code, is_demo, supports = "broken", False, {"web", "news"}

        def search(self, q, kind, limit=20):
            raise ProviderError("Search provider unavailable")

    registry.set_override("search", [Broken()])
    job = scan(user)
    assert job["status"] == "failed" and job["provider_errors"][0]["provider"] == "broken"


# ───────── news & mentions (FR-NEWS) ─────────
def test_news_mentions_offer_appropriate_actions(user):
    scan(user)
    m = user.get("/api/v1/mentions").json()
    assert m["data"] and m["data"][0]["news"]["publisher"]
    fid = m["data"][0]["id"]
    user.post(f"/api/v1/findings/{fid}/confirm")
    r = user.post(f"/api/v1/mentions/{fid}/assessment", json={"assessment": "public_interest"}).json()["data"]
    assert "erasure" not in r["news"]["available_actions"] and "rectification" in r["news"]["available_actions"]
    bad = user.post("/api/v1/removal-requests", json={"finding_id": fid, "request_type": "erasure"})
    assert bad.json()["error"]["code"] == "type_not_suitable"
    ok = user.post("/api/v1/removal-requests", json={"finding_id": fid, "request_type": "rectification"})
    assert ok.status_code == 201
    legal = ok.json()["data"]["legal_basis"]
    assert legal["applicable"] and "not legal advice" in legal["disclaimer"]


# ───────── removal requests (FR-REM) ─────────
def _broker_finding(u) -> dict:
    scan(u)
    f = next(f for f in findings(u) if f["category"] == "data_broker")
    u.post(f"/api/v1/findings/{f['id']}/confirm")
    return f


def test_full_removal_flow_find_request_approve_submit_verify(user, mailer):
    f = _broker_finding(user)
    r = user.post("/api/v1/removal-requests", json={"finding_id": f["id"], "request_type": "data_broker_opt_out"})
    assert r.status_code == 201, r.text
    req = r.json()["data"]
    assert req["status"] == "awaiting_approval" and req["channel"] == "email"
    assert req["recipient"] == "dpo@databroker-demo.example"  # only the verified registry contact
    assert "UK GDPR" in req["subject"] and "Ada Lovelace" in req["body"] and f["source_url"] in req["body"]
    # The letter must not carry internal guidance meant for the user (e.g. "confirm with counsel").
    assert "counsel" not in req["body"].lower() and "Please confirm receipt and respond within the time limit" in req["body"]

    sent_before = len(mailer.outbox)
    r = user.post(f"/api/v1/removal-requests/{req['id']}/submit")
    assert r.json()["error"]["code"] == "approval_required" and len(mailer.outbox) == sent_before

    assert user.post(f"/api/v1/removal-requests/{req['id']}/approve", json={"confirm": True}).json()["data"]["status"] == "ready_to_submit"
    r = user.post(f"/api/v1/removal-requests/{req['id']}/submit", headers={"Idempotency-Key": "k-1"})
    d = r.json()["data"]
    assert d["status"] == "submitted" and d["submission_evidence"]["message_id"] and d["due_at"]
    msg = mailer.outbox[-1]
    assert msg.to == "dpo@databroker-demo.example" and msg.reply_to == "ada@example.com"

    # Sent ≠ fulfilled: the finding is "removal_requested", not "removed".
    assert user.get(f"/api/v1/findings/{f['id']}").json()["data"]["status"] == "removal_requested"
    # Verification by re-check (simulated for demo domain) → removal_verified.
    profile_id = user.primary_profile()["id"]
    user.post("/api/v1/monitoring/run", json={"profile_id": profile_id, "kind": "url_recheck"})
    d = user.get(f"/api/v1/removal-requests/{req['id']}").json()["data"]
    assert d["status"] == "removal_verified"
    assert any("simulated" in (e["note"] or "") for e in d["events"])
    assert user.get(f"/api/v1/findings/{f['id']}").json()["data"]["status"] == "removed"


def test_submission_is_idempotent(user, mailer):
    f = _broker_finding(user)
    req = user.post("/api/v1/removal-requests", json={"finding_id": f["id"], "request_type": "erasure"}).json()["data"]
    user.post(f"/api/v1/removal-requests/{req['id']}/approve", json={"confirm": True})
    first = user.post(f"/api/v1/removal-requests/{req['id']}/submit", headers={"Idempotency-Key": "abc"})
    n = len(mailer.outbox)
    again = user.post(f"/api/v1/removal-requests/{req['id']}/submit", headers={"Idempotency-Key": "abc"})
    assert again.status_code == 200 and again.json()["meta"]["replayed"] is True and len(mailer.outbox) == n
    no_key = user.post(f"/api/v1/removal-requests/{req['id']}/submit")
    assert no_key.status_code == 409 and len(mailer.outbox) == n
    assert first.json()["data"]["status"] == "submitted"


def test_duplicate_open_request_prevented(user):
    f = _broker_finding(user)
    user.post("/api/v1/removal-requests", json={"finding_id": f["id"], "request_type": "erasure"})
    r = user.post("/api/v1/removal-requests", json={"finding_id": f["id"], "request_type": "erasure"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "duplicate_request"


def test_editing_after_approval_requires_reapproval(user, mailer):
    f = _broker_finding(user)
    req = user.post("/api/v1/removal-requests", json={"finding_id": f["id"], "request_type": "erasure"}).json()["data"]
    user.post(f"/api/v1/removal-requests/{req['id']}/approve", json={"confirm": True})
    d = user.patch(f"/api/v1/removal-requests/{req['id']}", json={"body": req["body"] + "\nAlso delete my old address."}).json()["data"]
    assert d["status"] == "awaiting_approval" and d["approved_at"] is None
    n = len(mailer.outbox)
    assert user.post(f"/api/v1/removal-requests/{req['id']}/submit").status_code == 409 and len(mailer.outbox) == n


def test_approval_needs_explicit_confirmation(user):
    f = _broker_finding(user)
    req = user.post("/api/v1/removal-requests", json={"finding_id": f["id"], "request_type": "erasure"}).json()["data"]
    assert user.post(f"/api/v1/removal-requests/{req['id']}/approve", json={}).status_code == 422
    assert user.post(f"/api/v1/removal-requests/{req['id']}/approve", json={"confirm": False}).status_code == 422


def test_unconfirmed_finding_and_unverified_email_block_requests(make_user):
    u = make_user(verify=False)
    scan(u)
    f = next(f for f in findings(u) if f["category"] == "people_search")
    r = u.post("/api/v1/removal-requests", json={"finding_id": f["id"], "request_type": "erasure"})
    assert r.json()["error"]["code"] == "confirm_first"
    u.post(f"/api/v1/findings/{f['id']}/confirm")
    r = u.post("/api/v1/removal-requests", json={"finding_id": f["id"], "request_type": "erasure"})
    assert r.json()["error"]["code"] == "verify_email_first"


def test_failed_email_submission_is_recorded_and_retryable(user, mailer):
    f = _broker_finding(user)
    req = user.post("/api/v1/removal-requests", json={"finding_id": f["id"], "request_type": "erasure"}).json()["data"]
    user.post(f"/api/v1/removal-requests/{req['id']}/approve", json={"confirm": True})
    mailer.fail_next = True
    r = user.post(f"/api/v1/removal-requests/{req['id']}/submit")
    assert r.status_code == 502 and r.json()["error"]["code"] == "email_send_failed"
    d = user.get(f"/api/v1/removal-requests/{req['id']}").json()["data"]
    assert d["status"] == "ready_to_submit" and any(e["event_type"] == "submission_failed" for e in d["events"])
    assert user.post(f"/api/v1/removal-requests/{req['id']}/submit").json()["data"]["status"] == "submitted"


def test_no_verified_contact_means_manual_submission(user, mailer):
    scan(user)
    f = next(f for f in findings(user) if f["category"] == "forum")  # forum-demo.example has no contact
    user.post(f"/api/v1/findings/{f['id']}/confirm")
    req = user.post("/api/v1/removal-requests", json={"finding_id": f["id"], "request_type": "erasure"}).json()["data"]
    assert req["channel"] == "manual" and req["recipient"] is None
    assert any("never guess" in g for g in req["manual_guidance"])
    user.post(f"/api/v1/removal-requests/{req['id']}/approve", json={"confirm": True})
    n = len(mailer.outbox)
    r = user.post(f"/api/v1/removal-requests/{req['id']}/submit")
    assert r.json()["error"]["code"] == "manual_confirmation_required"
    r = user.post(f"/api/v1/removal-requests/{req['id']}/submit", json={"manual_confirmation": True})
    assert r.json()["data"]["status"] == "submitted" and len(mailer.outbox) == n  # nothing emailed


def test_invalid_status_transition_rejected(user):
    f = _broker_finding(user)
    req = user.post("/api/v1/removal-requests", json={"finding_id": f["id"], "request_type": "erasure"}).json()["data"]
    r = user.post(f"/api/v1/removal-requests/{req['id']}/status", json={"status": "approved"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "invalid_transition"


def test_deadline_sweep_and_follow_up(user, db, mailer):
    f = _broker_finding(user)
    req = user.post("/api/v1/removal-requests", json={"finding_id": f["id"], "request_type": "erasure"}).json()["data"]
    user.post(f"/api/v1/removal-requests/{req['id']}/approve", json={"confirm": True})
    user.post(f"/api/v1/removal-requests/{req['id']}/submit")
    assert user.post(f"/api/v1/removal-requests/{req['id']}/follow-up", json={"confirm": True}).json()["error"]["code"] == "follow_up_not_due"
    db.execute(update(RemovalRequest).values(due_at=now() - timedelta(days=1)))
    db.commit()
    assert sweep_deadlines(db) == 1
    d = user.get(f"/api/v1/removal-requests/{req['id']}").json()["data"]
    assert d["status"] == "no_response"
    assert any(a["type"] == "deadline" for a in user.get("/api/v1/alerts").json()["data"])
    n = len(mailer.outbox)
    r = user.post(f"/api/v1/removal-requests/{req['id']}/follow-up", json={"confirm": True})
    assert r.status_code == 200 and len(mailer.outbox) == n + 1 and mailer.outbox[-1].subject.startswith("Follow-up")


def test_free_plan_request_quota(user):
    scan(user)
    fs = [f for f in findings(user) if "erasure" in (f["eligibility"].get("suggested_types") or [])]
    for f in fs:
        user.post(f"/api/v1/findings/{f['id']}/confirm")
    codes = [user.post("/api/v1/removal-requests", json={"finding_id": f["id"], "request_type": "erasure"}).status_code for f in fs]
    assert codes.count(201) == 3 and 402 in codes


# ───────── breach monitoring & alerts (FR-BR, FR-AL) ─────────
def test_breach_check_creates_findings_and_alerts_once(user):
    pid = user.primary_profile()["id"]
    r = user.post("/api/v1/breaches/check", json={"profile_id": pid}).json()["data"]
    assert r["emails_checked"] == 1 and r["new_findings"] >= 1
    again = user.post("/api/v1/breaches/check", json={"profile_id": pid}).json()["data"]
    assert again["new_findings"] == 0
    breaches = user.get("/api/v1/breaches").json()["data"]
    alerts = user.get("/api/v1/alerts").json()["data"]
    assert len(alerts) == len(breaches)
    shop = next(b for b in breaches if b["breach"]["name"] == "DemoShop2021")
    assert shop["severity"] == "high"
    alert = next(a for a in alerts if "DemoShop" in a["title"])
    assert "change your password" in alert["message"].lower()
    assert [a["code"] for a in alert["actions"]][:2] == ["change_password", "rotate_reused"]
    assert "password" not in str(shop).lower().replace("passwords", "")  # only the data class name, never a password


def test_unverified_email_is_not_monitored(make_user):
    u = make_user(verify=False)
    r = u.post("/api/v1/breaches/check", json={"profile_id": u.primary_profile()["id"]}).json()["data"]
    assert r["emails_checked"] == 0


def test_alert_acknowledge_and_remediation(user):
    user.post("/api/v1/breaches/check", json={"profile_id": user.primary_profile()["id"]})
    alert = user.get("/api/v1/alerts").json()["data"][0]
    assert user.post(f"/api/v1/alerts/{alert['id']}/acknowledge").json()["data"]["status"] == "acknowledged"
    for act in alert["actions"]:
        last = user.post(f"/api/v1/alerts/{alert['id']}/actions/{act['id']}").json()["data"]
    assert last["status"] == "resolved"


def test_breach_alerts_emailed_when_enabled(user, mailer):
    n = len(mailer.outbox)
    user.post("/api/v1/breaches/check", json={"profile_id": user.primary_profile()["id"]})
    assert any(m.subject.startswith("PrivacyGuard: Your email was found") for m in mailer.outbox[n:])


def test_clean_email_has_no_breaches(make_user):
    u = make_user("clean.person@example.com", "Clean Person")
    r = u.post("/api/v1/breaches/check", json={"profile_id": u.primary_profile()["id"]}).json()["data"]
    assert r["new_findings"] == 0
    assert DemoBreachProvider().breaches_for_email("clean@example.com") == []


# ───────── continuous monitoring (FR-MON) ─────────
def test_reappearance_creates_new_linked_finding_and_alert(user, db):
    f = _broker_finding(user)
    db.execute(update(ExposureFinding).where(ExposureFinding.id == f["id"]).values(status=FindingStatus.removed))
    db.commit()
    snippet = next(e["snippet"] for e in user.get(f"/api/v1/findings/{f['id']}").json()["data"]["evidence"] if e["snippet"])

    class CopyCat:
        code, is_demo, supports = "copycat", True, {"web"}

        def search(self, q, kind, limit=20):
            return [RawResult(url="https://mirror-broker.example/ada", title="Ada Lovelace — Mirror", snippet=snippet,
                              kind="web", site_name="Mirror (demo)", provider_code="copycat", is_demo=True,
                              extra={"category_hint": "data_broker"})]  # fmt: skip

    registry.set_override("search", [CopyCat()])
    scan_again(user)
    new = next(x for x in findings(user) if x["domain"] == "mirror-broker.example")
    assert new["status"] == "reappeared" and new["reappearance_of_id"] == f["id"]
    alerts = user.get("/api/v1/alerts").json()["data"]
    assert any(a["type"] == "reappearance" and a["severity"] == "high" for a in alerts)


def test_ssrf_guard_blocks_internal_addresses():
    import pytest

    for url in ("http://127.0.0.1/", "http://10.0.0.5/", "http://169.254.169.254/latest/meta-data",
                "file:///etc/passwd", "http://localhost:8080/", "gopher://example.com"):  # fmt: skip
        with pytest.raises(UnsafeUrl):
            assert_public_url(url)


def test_monitoring_schedule_respects_plan_minimum(user):
    s = next(x for x in user.get("/api/v1/monitoring").json()["data"] if x["kind"] == "rescan")
    r = user.post("/api/v1/monitoring", json={"schedule_id": s["id"], "interval_hours": 24})
    assert r.json()["error"]["code"] == "plan_limit"
    user.post("/api/v1/billing/plan", json={"plan_code": "premium"})
    assert user.post("/api/v1/monitoring", json={"schedule_id": s["id"], "interval_hours": 24}).status_code == 200


def test_scheduled_run_is_recorded(user, db):
    from app.db.models import MonitoringSchedule
    from app.modules.monitoring.service import due_schedules, run_schedule

    db.execute(update(MonitoringSchedule).values(next_run_at=now() - timedelta(minutes=1)))
    db.commit()
    due = due_schedules(db)
    assert len(due) == 3
    for s in due:
        run_schedule(db, s)
    assert due_schedules(db) == []
    assert any(a["type"] == "breach" for a in user.get("/api/v1/alerts").json()["data"])
    assert any(a["type"] == "new_exposure" for a in user.get("/api/v1/alerts").json()["data"])


# ───────── dashboard, export, deletion ─────────
def test_dashboard_overview(user):
    scan(user)
    d = user.get("/api/v1/dashboard/overview").json()["data"]
    assert d["total_exposures"] >= 4 and d["to_review"] >= 4 and d["recommendations"]


def test_export_contains_decrypted_user_data(user):
    scan(user)
    d = user.get("/api/v1/settings/export").json()["data"]
    assert d["account"]["email"] == "ada@example.com"
    assert any(i["value"] == "Ada Lovelace" for i in d["profiles"][0]["identifiers"])
    assert d["findings"] and d["consents"]


def test_account_deletion_shreds_data_and_purges_after_retention(user, db, anon):
    scan(user)
    r = user.delete("/api/v1/account", json={"password": PASSWORD, "confirm": "DELETE"})
    assert r.status_code == 200
    assert db.execute(text("select count(*) from personal_identifiers where value_enc <> ''")).scalar() == 0
    assert anon.post("/api/v1/auth/login", json={"email": "ada@example.com", "password": PASSWORD}).status_code == 401
    from app.modules.settings.router import purge_deleted_accounts

    assert purge_deleted_accounts(db) == 0  # still inside retention window
    db.execute(text("update users set purge_after = now() - interval '1 day'"))
    db.commit()
    assert purge_deleted_accounts(db) == 1
    for t in ("users", "identity_profiles", "personal_identifiers", "exposure_findings", "exposure_evidence"):
        assert db.execute(text(f"select count(*) from {t}")).scalar() == 0
    assert db.execute(text("select count(*) from audit_logs")).scalar() > 0  # pseudonymous audit trail kept


def test_contacts_require_reviewer_role_and_source(user, db):
    r = user.post("/api/v1/admin/organisations", json={"name": "Example X", "domain": "x.example"})
    assert r.status_code == 403
    db.execute(text("update users set role='reviewer'"))
    db.commit()
    org = user.post("/api/v1/admin/organisations", json={"name": "Example X", "domain": "x.example"}).json()["data"]
    r = user.post(f"/api/v1/admin/organisations/{org['id']}/contacts", json={"channel": "email", "value": "privacy@x.example"})
    assert r.status_code == 422  # source_url is mandatory
    c = user.post(f"/api/v1/admin/organisations/{org['id']}/contacts",
                  json={"channel": "email", "value": "privacy@x.example", "source_url": "https://x.example/privacy"}).json()["data"]  # fmt: skip
    assert c["verified_at"] is None
    assert user.post(f"/api/v1/admin/contacts/{c['id']}/verify").json()["data"]["verified_at"]


def test_demo_provider_refused_in_production(monkeypatch):
    import pytest

    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "environment", "production")
    with pytest.raises(registry.DemoProviderInProduction):
        registry.get_search_providers()


def test_api_error_envelope_and_security_headers(anon):
    r = anon.get("/api/v1/findings")
    assert r.json()["error"]["code"] == "unauthorized"
    assert r.headers["x-content-type-options"] == "nosniff" and r.headers["x-frame-options"] == "DENY"
    assert r.headers["x-request-id"]
    assert anon.get("/api/v1/openapi.json").status_code == 200
    assert anon.get("/readyz").json()["status"] == "ready"



def test_production_app_does_not_serve_interactive_docs(monkeypatch):
    from fastapi.testclient import TestClient

    from app.core.config import get_settings
    from app.main import create_app

    monkeypatch.setattr(get_settings(), "environment", "production")
    client = TestClient(create_app())
    assert client.get("/api/v1/openapi.json").status_code == 404
    assert client.get("/api/v1/docs").status_code == 404


def test_recheck_marks_changed_content_as_modified(user, db):
    """FR-MON-2: a re-check that finds different page content marks the finding as modified."""
    from app.modules.monitoring.service import recheck_finding

    f = _broker_finding(user)
    user.post(f"/api/v1/findings/{f['id']}/confirm", json={})
    db.execute(update(ExposureFinding).where(ExposureFinding.id == f["id"]).values(content_hash="0" * 64))
    db.commit()
    row = db.get(ExposureFinding, uuid.UUID(f["id"]))
    result = recheck_finding(db, row)
    db.commit()
    assert result["status"] == 200 and result.get("modified") is True
    assert user.get(f"/api/v1/findings/{f['id']}").json()["data"]["status"] == "modified"
    # A second re-check with unchanged content does not flag it again.
    assert "modified" not in recheck_finding(db, db.get(ExposureFinding, uuid.UUID(f["id"])))
