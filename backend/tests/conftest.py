from __future__ import annotations

import os
import re

os.environ.update({
    "ENVIRONMENT": "test",
    "DATABASE_URL": os.environ.get("TEST_DATABASE_URL", "postgresql+psycopg://privacyguard:privacyguard@localhost:5432/privacyguard_test"),
    "EMAIL_BACKEND": "memory",
    "SMS_BACKEND": "memory",
    "SEARCH_PROVIDERS": '["demo"]',
    "BREACH_PROVIDERS": '["demo"]',
    "ARCHIVE_CHECK": "false",
    "TASKS_EAGER": "true",
    "ALL_FREE": "false",  # paid-plan limits stay under test; all-free mode has its own test
    "QUICK_CHECK_PER_HOUR": "1000",
    "REDIS_URL": "",
})  # fmt: skip
os.environ.pop("REDIS_URL")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.core.ratelimit import get_rate_limiter  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.session import get_engine, get_sessionmaker  # noqa: E402
from app.main import app  # noqa: E402
from app.providers import registry  # noqa: E402
from app.providers.email.backends import MemoryEmailBackend  # noqa: E402
from app.providers.sms.backends import MemorySmsBackend  # noqa: E402
from app.seed import seed  # noqa: E402

PASSWORD = "correct horse battery staple"


@pytest.fixture(scope="session", autouse=True)
def _schema():
    engine = get_engine()
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield
    engine.dispose()


@pytest.fixture(autouse=True)
def _clean(_schema):
    engine = get_engine()
    tables = ", ".join(f'"{t.name}"' for t in Base.metadata.sorted_tables)
    with engine.begin() as c:
        c.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
    seed(demo=True)
    get_rate_limiter().reset()
    mailer, sms = MemoryEmailBackend(), MemorySmsBackend()
    registry.set_override("mailer", mailer)
    registry.set_override("sms", sms)
    yield
    for name in ("mailer", "sms", "search", "breach", "llm", "lookup", "archive"):
        registry.set_override(name, None)


@pytest.fixture
def mailer() -> MemoryEmailBackend:
    return registry.get_mailer()  # type: ignore[return-value]


@pytest.fixture
def sms() -> MemorySmsBackend:
    return registry.get_sms()


@pytest.fixture
def db():
    s = get_sessionmaker()()
    yield s
    s.close()


@pytest.fixture
def anon() -> TestClient:
    return TestClient(app)


def last_code(outbox) -> str:
    for msg in reversed(outbox):
        text_ = msg.body if hasattr(msg, "body") else msg[1]
        m = re.search(r"\b(\d{6})\b", text_)
        if m:
            return m.group(1)
    raise AssertionError("no code sent")


class UserClient:
    """A logged-in browser: cookies + CSRF header."""

    def __init__(self, client: TestClient, data: dict):
        self.c = client
        self.user = data["user"]
        self.csrf = data["csrf_token"]

    def _h(self, extra=None):
        return {"x-csrf-token": self.csrf, **(extra or {})}

    def get(self, url, **kw):
        return self.c.get(url, **kw)

    def post(self, url, json=None, headers=None, **kw):
        return self.c.post(url, json=json if json is not None else {}, headers=self._h(headers), **kw)

    def patch(self, url, json=None, **kw):
        return self.c.patch(url, json=json or {}, headers=self._h(), **kw)

    def delete(self, url, json=None, **kw):
        return self.c.request("DELETE", url, json=json, headers=self._h(), **kw)

    def primary_profile(self) -> dict:
        return self.get("/api/v1/profiles").json()["data"][0]


@pytest.fixture
def make_user(mailer):
    def _make(email="ada@example.com", full_name="Ada Lovelace", country="GB", verify=True) -> UserClient:
        c = TestClient(app)
        r = c.post("/api/v1/auth/register", json={"email": email, "password": PASSWORD, "full_name": full_name,
                                                   "country": country, "accept_terms": True})  # fmt: skip
        assert r.status_code == 201, r.text
        u = UserClient(c, r.json()["data"])
        if verify:
            r = u.post("/api/v1/auth/verify-email", json={"code": last_code(mailer.outbox)})
            assert r.status_code == 200, r.text
        return u

    return _make


@pytest.fixture
def user(make_user) -> UserClient:
    return make_user()


def add_identifier(u: UserClient, type_: str, value: str) -> dict:
    r = u.post("/api/v1/identifiers", json={"profile_id": u.primary_profile()["id"], "type": type_, "value": value})
    assert r.status_code == 201, r.text
    return r.json()["data"]


def scan(u: UserClient) -> dict:
    r = u.post("/api/v1/scans", json={"profile_id": u.primary_profile()["id"]})
    assert r.status_code == 202, r.text
    return r.json()["data"]


def findings(u: UserClient, **params) -> list[dict]:
    r = u.get("/api/v1/findings", params={"page_size": 100, **params})
    assert r.status_code == 200, r.text
    return r.json()["data"]
