"""Internet Archive (Wayback Machine) check: archived copies of a finding's page, and a warning after removal."""

from __future__ import annotations

import socket
import uuid

import httpx
import pytest

from app.core.errors import ProviderError
from app.db.models import ExposureFinding, SecurityAlert
from app.providers import registry
from app.providers.archive import HELP_URL, WaybackArchive, parse_available
from tests.conftest import findings, scan

SNAP = {"archived_snapshots": {"closest": {"available": True, "status": "200", "timestamp": "20240102030405",
                                          "url": "http://web.archive.org/web/20240102030405/https://people.example.net/ada"}}}


class FakeArchive:
    def __init__(self, result=None, error=None):
        self.result, self.error, self.calls = result, error, []

    def closest(self, url):
        self.calls.append(url)
        if self.error:
            raise ProviderError(self.error, code="provider_rate_limited")
        return self.result


@pytest.fixture
def public_dns(monkeypatch):
    real = socket.getaddrinfo

    def fake(host, *a, **k):
        if host.endswith("example.net"):
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.215.14", 0))]
        return real(host, *a, **k)

    monkeypatch.setattr(socket, "getaddrinfo", fake)


def add_page(user) -> dict:
    r = user.post("/api/v1/findings/manual", json={"profile_id": user.primary_profile()["id"],
                                                   "url": "https://people.example.net/ada", "exposed_types": ["address"]})
    assert r.status_code == 201, r.text
    return r.json()["data"]


def test_parse_available():
    assert parse_available(SNAP) == {"snapshot_url": "https://web.archive.org/web/20240102030405/https://people.example.net/ada",
                                     "captured_at": "2024-01-02T03:04:05+00:00"}
    assert parse_available({"archived_snapshots": {}}) is None
    assert parse_available({"archived_snapshots": {"closest": {"available": True, "url": "https://evil.example/x"}}}) is None
    assert parse_available("nonsense") is None


def test_adapter_asks_only_whether_a_copy_exists():
    seen = []

    def handler(req):
        seen.append(req.url)
        return httpx.Response(200, json=SNAP)

    w = WaybackArchive(httpx.Client(transport=httpx.MockTransport(handler)))
    assert w.closest("https://people.example.net/ada")["snapshot_url"].startswith("https://web.archive.org/")
    assert seen[0].host == "archive.org" and seen[0].path == "/wayback/available"


def test_finding_archive_endpoint(user, make_user, public_dns):
    f = add_page(user)
    fake = FakeArchive(parse_available(SNAP))
    registry.set_override("archive", fake)
    d = user.get(f"/api/v1/findings/{f['id']}/archive").json()["data"]
    assert d["archived"] is True and d["snapshot_url"].startswith("https://web.archive.org/") and d["help_url"] == HELP_URL
    assert fake.calls == ["https://people.example.net/ada"] and d["guidance"]
    assert d["draft"]["to"] == "info@archive.org" and d["snapshot_url"] in d["draft"]["body"]
    assert "https://people.example.net/ada" in d["draft"]["body"] and "Time period" in d["draft"]["body"]

    registry.set_override("archive", FakeArchive(None))
    assert user.get(f"/api/v1/findings/{f['id']}/archive").json()["data"]["archived"] is False
    registry.set_override("archive", FakeArchive(error="This free source is busy right now."))
    d = user.get(f"/api/v1/findings/{f['id']}/archive").json()["data"]
    assert d["archived"] is None and "busy" in d["error"]

    other = make_user(email="eve@example.com", full_name="Eve Other")
    assert other.get(f"/api/v1/findings/{f['id']}/archive").status_code == 404  # tenant isolation


def test_demo_findings_are_not_sent_to_the_archive(user):
    scan(user)
    fake = FakeArchive(parse_available(SNAP))
    registry.set_override("archive", fake)
    d = user.get(f"/api/v1/findings/{findings(user)[0]['id']}/archive").json()["data"]
    assert d["archived"] is None and "Demo" in d["note"] and fake.calls == []


def test_verified_removal_warns_when_an_archived_copy_remains(user, db, public_dns, monkeypatch):
    from app.modules.monitoring import service as mon

    f = add_page(user)
    r = user.post("/api/v1/removal-requests", json={"finding_id": f["id"], "request_type": "erasure"})
    assert r.status_code == 201, r.text
    req = r.json()["data"]
    user.post(f"/api/v1/removal-requests/{req['id']}/approve", json={"confirm": True})
    r = user.post(f"/api/v1/removal-requests/{req['id']}/submit", json={"manual_confirmation": True}, headers={"Idempotency-Key": "a1"})
    assert r.status_code == 200, r.text
    registry.set_override("archive", FakeArchive(parse_available(SNAP)))
    monkeypatch.setattr(mon, "fetch_url", lambda url: mon.FetchResult(status=404, text=""))
    row = db.get(ExposureFinding, uuid.UUID(f["id"]))
    assert mon.recheck_finding(db, row).get("gone")
    db.commit()
    assert user.get(f"/api/v1/removal-requests/{req['id']}").json()["data"]["status"] == "removal_verified"
    alerts = db.query(SecurityAlert).filter(SecurityAlert.dedupe_key == f"archive:{f['id']}").all()
    assert len(alerts) == 1 and "archived copy" in alerts[0].title
