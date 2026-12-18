"""Free profile lookups (Gravatar, GitHub, GitLab, Bluesky, Mastodon, Stack Exchange) and mention search
(Hacker News, Wikipedia). All responses below are synthetic, shaped like the real APIs' answers."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass

import httpx
import pytest

from app.core.config import Settings
from app.core.errors import ProviderError
from app.core.ratelimit import get_rate_limiter
from app.db.models import ContentCategory, IdentifierType
from app.modules.discovery.analysis import IdentifierValue, score
from app.providers import registry
from app.providers.lookup.profiles import (
    BlueskyLookup,
    GitHubLookup,
    GitLabLookup,
    GravatarLookup,
    MastodonLookup,
    StackExchangeLookup,
)
from app.providers.search.community import HackerNewsSearch, WikipediaSearch, phrase_for
from tests.conftest import add_identifier, findings, scan


@dataclass
class I:  # noqa: E742  (an identifier value, as the providers receive it)
    id: str
    type: str
    value: str


def mock(routes: dict[str, tuple[int, object]]):
    """Client answering by path (+ query for list endpoints); records every request URL."""
    calls: list[str] = []

    def handler(req: httpx.Request):
        calls.append(str(req.url))
        for key, (status, body) in routes.items():
            if key in str(req.url):
                return httpx.Response(status, content=json.dumps(body).encode(), headers={"content-type": "application/json"})
        return httpx.Response(404, json={"error": "not found"})

    return httpx.Client(transport=httpx.MockTransport(handler)), calls


@pytest.fixture(autouse=True)
def _fresh_budgets():
    get_rate_limiter().reset()


# ───────── profile lookups ─────────
def test_gravatar_looks_up_by_email_hash_and_credits_the_exact_match():
    h = hashlib.sha256(b"amina@example.org").hexdigest()
    client, calls = mock({h: (200, {"hash": h, "display_name": "Amina Otieno", "profile_url": "https://gravatar.com/aminao",
                                    "location": "Nairobi", "description": "<p>Engineer</p>",
                                    "verified_accounts": [{"service_label": "GitHub"}]})})
    rs = GravatarLookup(client).lookup([I("e1", "email", " Amina@Example.org "), I("n", "full_name", "Amina Otieno")])
    assert len(calls) == 1 and "amina" not in calls[0].lower()  # only the hash leaves PrivacyGuard
    r = rs[0]
    assert r.url == "https://gravatar.com/aminao" and r.extra["matched_by_ids"] == ["e1"]
    assert "Nairobi" in r.snippet and "<p>" not in r.snippet and "GitHub" in r.snippet


def test_gravatar_not_found_and_cache():
    client, calls = mock({})
    p = GravatarLookup(client)
    assert p.lookup([I("e", "email", "x@example.org")]) == []
    assert p.lookup([I("e", "email", "x@example.org")]) == []
    assert len(calls) == 1  # the 404 is cached too


def test_github_lookup_and_invalid_usernames_are_never_sent():
    client, calls = mock({"/users/aminao": (200, {"login": "aminao", "name": "Amina Otieno", "location": "Nairobi",
                                                  "html_url": "https://github.com/aminao", "bio": "Hi"})})
    rs = GitHubLookup(client).lookup([I("u", "username", "@aminao"), I("u2", "username", "../etc/passwd"), I("u3", "social_handle", "a b")])
    assert [r.url for r in rs] == ["https://github.com/aminao"] and len(calls) == 1


def test_gitlab_bluesky_mastodon_and_stackexchange():
    client, _ = mock({"users?username=aminao": (200, [{"id": 7, "username": "aminao", "name": "Amina Otieno",
                                                       "web_url": "https://gitlab.com/aminao", "public_email": ""}])})
    assert GitLabLookup(client).lookup([I("u", "username", "aminao")])[0].title.startswith("Amina Otieno (@aminao)")

    client, calls = mock({"actor=aminao.bsky.social": (200, {"handle": "aminao.bsky.social", "displayName": "Amina"}),
                          "actor=ghost.bsky.social": (400, {"error": "InvalidRequest", "message": "Profile not found"})})
    rs = BlueskyLookup(client).lookup([I("u", "username", "aminao"), I("g", "username", "ghost")])
    assert [r.url for r in rs] == ["https://bsky.app/profile/aminao.bsky.social"]  # unknown handle is not an error

    client, calls = mock({"accounts/lookup?acct=aminao": (200, {"url": "https://mastodon.social/@aminao", "display_name": "Amina",
                                                                "note": "<p>Hello</p>", "fields": [{"name": "Site", "value": "<a>x.org</a>"}]})})
    r = MastodonLookup(client).lookup([I("u", "username", "@aminao")])[0]
    assert "mastodon.social" in calls[0] and "Hello" in r.snippet and "Site: x.org" in r.snippet

    client, _ = mock({"inname=Amina": (200, {"items": [
        {"display_name": "Amina Otieno", "link": "https://stackoverflow.com/users/1/amina-otieno", "location": "Nairobi"},
        {"display_name": "Amina Otieno-Smith", "link": "https://stackoverflow.com/users/2/x"}]})})
    rs = StackExchangeLookup(client).lookup([I("n", "full_name", "Amina Otieno")])
    assert [r.url for r in rs] == ["https://stackoverflow.com/users/1/amina-otieno"]  # exact display names only


def test_mastodon_custom_instance_goes_through_the_ssrf_guard(monkeypatch):
    import socket

    monkeypatch.setattr(socket, "getaddrinfo", lambda host, *a, **k: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.5", 0))])
    client, calls = mock({})
    assert MastodonLookup(client).lookup([I("u", "username", "amina@internal.example.net")]) == [] and calls == []


def test_budget_exhaustion_is_a_provider_error_not_a_crash():
    client, _ = mock({})
    p = GitHubLookup(client)
    p.budget = (1, 3600)
    p.lookup([I("u", "username", "one")])
    with pytest.raises(ProviderError) as e:
        p.lookup([I("u", "username", "two")])
    assert e.value.code == "provider_rate_limited"


# ───────── mention search ─────────
def test_mention_search_never_sends_emails_or_phones():
    assert phrase_for('"amina@example.org"') is None and phrase_for('"+254 712 345 678"') is None
    assert phrase_for('"Amina Otieno" "Nairobi"') == "Amina Otieno"
    client, calls = mock({})
    assert HackerNewsSearch(client).search('"amina@example.org"', "web") == [] and calls == []
    assert WikipediaSearch(client).search('"aminao"', "web") == [] and calls == []  # single words skipped on Wikipedia


def test_hacker_news_and_wikipedia_parsing():
    client, _ = mock({"hn.algolia.com": (200, {"hits": [
        {"objectID": "42", "author": "aminao", "comment_text": "<p>I&#x27;m Amina Otieno, living in Nairobi</p>", "story_title": "Ask HN"},
        {"objectID": "bad"}]})})
    r = HackerNewsSearch(client).search('"Amina Otieno"', "web")
    assert len(r) == 1 and r[0].url == "https://news.ycombinator.com/item?id=42"
    assert r[0].title == "Comment on: Ask HN" and "I'm Amina Otieno" in r[0].snippet and "by aminao" in r[0].snippet

    client, _ = mock({"wikipedia.org": (200, {"query": {"search": [
        {"ns": 0, "title": "Amina Otieno", "snippet": '<span class="searchmatch">Amina</span> Otieno is a runner'},
        {"ns": 2, "title": "User:Someone", "snippet": "x"}]}})})
    r = WikipediaSearch(client, lang="sw").search('"Amina Otieno"', "web")
    assert [x.url for x in r] == ["https://sw.wikipedia.org/wiki/Amina_Otieno"] and "<span" not in r[0].snippet


# ───────── scoring ─────────
def test_exact_lookups_count_but_a_username_alone_still_needs_confirmation():
    ids = [IdentifierValue("e", IdentifierType.email, "amina@example.org"), IdentifierValue("u", IdentifierType.username, "aminao"),
           IdentifierValue("n", IdentifierType.full_name, "Amina Otieno")]
    m = score(ids, "Amina Otieno on Gravatar", "Amina Otieno · Nairobi", ContentCategory.social_media, ["e"])
    assert m.band == "strong" and "found by an exact email lookup" in m.reasons and "email" in m.exposed_types
    m = score(ids, "Someone (@aminao) on GitHub", "aminao · Berlin", ContentCategory.social_media, ["u"])
    assert m.band == "possible"  # a username can belong to someone else
    m = score(ids, "Unrelated", "nothing here", ContentCategory.social_media, None)
    assert not m.matched_ids


# ───────── wiring ─────────
def test_free_setting_turns_on_every_free_source():
    s = Settings(environment="staging", search_providers=["free"], breach_providers=["free"])
    assert s.search_providers == ["gdelt", "hackernews", "wikipedia"]
    assert s.lookup_providers == ["gravatar", "github", "gitlab", "bluesky", "mastodon", "stackexchange"]
    s = Settings(environment="staging", search_providers=["free"], lookup_providers=["gravatar"])
    assert s.lookup_providers == ["gravatar"]


def test_scan_ingests_lookup_results_and_reports_failing_sources(user):
    add_identifier(user, "username", "adal")

    class FakeProfiles:
        code, name, is_demo = "fakeprofiles", "Fake", False

        def lookup(self, idents):
            from app.providers.search.base import RawResult

            uid = next(i.id for i in idents if i.type == IdentifierType.username)
            return [RawResult(url="https://profiles.example.net/adal", title="Ada Lovelace (@adal)", snippet="adal · London",
                              provider_code=self.code, extra={"matched_by_ids": [uid], "category_hint": "social_media"})]  # fmt: skip

    class Down:
        code, name, is_demo = "down", "Down", False

        def lookup(self, idents):
            raise ProviderError("Source unavailable")

    class NoSearch:
        code, is_demo, supports = "none", False, {"web", "news"}

        def search(self, q, kind, limit=20):
            return []

    registry.set_override("search", [NoSearch()])
    registry.set_override("lookup", [FakeProfiles(), Down()])
    job = scan(user)
    assert job["status"] == "partial" and job["provider_errors"] == [{"provider": "down", "error": "Source unavailable"}]
    f = next(x for x in findings(user) if x["domain"] == "example.net")
    assert f["category"] == "social_media" and f["provider"] == "fakeprofiles" and f["confidence_band"] == "likely"


def test_meta_credits_the_new_sources(anon, monkeypatch):
    from app.core.config import get_settings

    s = get_settings()
    monkeypatch.setattr(s, "lookup_providers", ["gravatar", "mastodon"])
    registry._public_source.cache_clear()
    meta = anon.get("/api/v1/meta").json()["data"]
    names = {a["name"] for a in meta["attributions"]}
    assert {"Gravatar", "Mastodon"} <= names and meta["lookup_providers"] == ["gravatar", "mastodon"]
