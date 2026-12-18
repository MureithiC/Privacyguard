"""Exact-identifier lookups on public profile services (free, official APIs, no key).

Unlike text search, these ask a service directly "is there a public profile for this exact email / username?".
A hit is evidence that the identifier is linked to a public page; it does not prove the profile is the user's
(someone else may own the same username), so matches still go through scoring and user confirmation.

Each result's `extra["matched_by_ids"]` names the identifier that was looked up, so scoring can credit the exact
match even when the page itself doesn't display that identifier (Gravatar never shows the email it is keyed by).

Sources (unauthenticated limits as published or observed, December 2026; budgets stay below them):
  Gravatar      GET api.gravatar.com/v3/profiles/{sha256(email)}     ~100/hour/IP
  GitHub        GET api.github.com/users/{username}                    60/hour/IP
  GitLab        GET gitlab.com/api/v4/users?username=   (name, public email; /users/{id} now needs sign-in)
  Bluesky       GET public.api.bsky.app/xrpc/app.bsky.actor.getProfile
  Mastodon      GET {instance}/api/v1/accounts/lookup?acct=            (mastodon.social unless user@instance)
  Stack Exchange GET api.stackexchange.com/2.3/users?inname=&site=stackoverflow   300/day/IP
"""

from __future__ import annotations

import hashlib
import re
from html import unescape
from typing import Any, Protocol
from urllib.parse import quote

from app.providers.http import PublicApi, strip_html
from app.providers.search.base import RawResult


class Ident(Protocol):
    id: str
    type: Any  # IdentifierType (str enum)
    value: str


def _type(i: Ident) -> str:
    return getattr(i.type, "value", i.type)


def _usernames(idents: list[Ident]) -> list[Ident]:
    return [i for i in idents if _type(i) in ("username", "social_handle")]


def _clean_username(value: str) -> str:
    return value.strip().lstrip("@").strip()


def _snippet(*parts: str | None) -> str:
    return " · ".join(p for p in (" ".join((x or "").split()) for x in parts) if p)[:1500]


def _result(code: str, site: str, url: str, title: str, snippet: str, ident: Ident, hint: str) -> RawResult:
    return RawResult(url=url, title=title[:300], snippet=snippet, kind="web", site_name=site, provider_code=code,
                     extra={"matched_by_ids": [ident.id], "category_hint": hint, "lookup": True})  # fmt: skip


class ProfileLookup(Protocol):
    code: str
    name: str
    is_demo: bool

    def lookup(self, idents: list[Ident]) -> list[RawResult]: ...


class GravatarLookup(PublicApi):
    code, name, is_demo = "gravatar", "Gravatar", False
    budget = (90, 3600)

    def lookup(self, idents):
        out = []
        for i in [i for i in idents if _type(i) == "email"]:
            h = hashlib.sha256(i.value.strip().lower().encode()).hexdigest()
            p = self.get_json(f"https://api.gravatar.com/v3/profiles/{h}")
            if not isinstance(p, dict) or not p.get("profile_url"):
                continue
            accounts = ", ".join(a.get("service_label", "") for a in p.get("verified_accounts") or [] if isinstance(a, dict))
            out.append(_result(
                self.code, "Gravatar", p["profile_url"], f"{p.get('display_name') or 'Profile'} on Gravatar",
                _snippet(p.get("display_name"), p.get("location"), p.get("job_title"), p.get("company"),
                         strip_html(p.get("description")), f"Linked accounts: {accounts}" if accounts else None,
                         "Public profile linked to your email address (your avatar appears wherever you use this email)."),
                i, "social_media"))  # fmt: skip
        return out


class GitHubLookup(PublicApi):
    code, name, is_demo = "github", "GitHub", False
    budget = (50, 3600)
    _VALID = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})$")

    def lookup(self, idents):
        out = []
        for i in _usernames(idents):
            u = _clean_username(i.value)
            if not self._VALID.match(u):
                continue
            p = self.get_json(f"https://api.github.com/users/{u}")
            if not isinstance(p, dict) or not p.get("html_url"):
                continue
            out.append(_result(
                self.code, "GitHub", p["html_url"], f"{p.get('name') or p.get('login')} (@{p.get('login')}) on GitHub",
                _snippet(p.get("login"), p.get("name"), p.get("location"), p.get("company"), p.get("email"),
                         p.get("blog"), p.get("bio"), f"twitter: {p['twitter_username']}" if p.get("twitter_username") else None),
                i, "social_media"))  # fmt: skip
        return out


class GitLabLookup(PublicApi):
    code, name, is_demo = "gitlab", "GitLab", False
    budget = (200, 3600)
    _VALID = re.compile(r"^[A-Za-z0-9_.-]{1,255}$")

    def lookup(self, idents):
        out = []
        for i in _usernames(idents):
            u = _clean_username(i.value)
            if not self._VALID.match(u):
                continue
            users = self.get_json("https://gitlab.com/api/v4/users", {"username": u})
            if not isinstance(users, list) or not users or not isinstance(users[0], dict) or not users[0].get("web_url"):
                continue
            d = users[0]  # the per-user detail endpoint now requires sign-in; the list gives name and public email
            out.append(_result(
                self.code, "GitLab", d["web_url"], f"{d.get('name') or u} (@{u}) on GitLab",
                _snippet(u, d.get("name"), d.get("location"), d.get("public_email"), d.get("organization"),
                         d.get("job_title"), d.get("website_url"), d.get("bio")),
                i, "social_media"))  # fmt: skip
        return out


class BlueskyLookup(PublicApi):
    code, name, is_demo = "bluesky", "Bluesky", False
    budget = (300, 3600)
    _VALID = re.compile(r"^[A-Za-z0-9.-]{3,253}$")

    def lookup(self, idents):
        out = []
        for i in _usernames(idents):
            u = _clean_username(i.value).lower()
            if "@" in u:
                continue  # Mastodon-style handle
            handle = u if "." in u else f"{u}.bsky.social"
            if not self._VALID.match(handle):
                continue
            p = self.get_json("https://public.api.bsky.app/xrpc/app.bsky.actor.getProfile", {"actor": handle}, not_found_ok=True)
            if not isinstance(p, dict) or not p.get("handle"):
                continue
            out.append(_result(
                self.code, "Bluesky", f"https://bsky.app/profile/{quote(p['handle'])}",
                f"{p.get('displayName') or p['handle']} (@{p['handle']}) on Bluesky",
                _snippet(p["handle"], u, p.get("displayName"), p.get("description")), i, "social_media"))  # fmt: skip
        return out

    def get_json(self, url, params=None, *, not_found_ok=True):
        # Bluesky answers an unknown handle with 400 {"error":"InvalidRequest"}: treat it as "not found".
        from app.core.errors import ProviderError

        try:
            return super().get_json(url, params, not_found_ok=not_found_ok)
        except ProviderError as exc:
            if "(400)" in exc.message:
                return None
            raise


class MastodonLookup(PublicApi):
    code, name, is_demo = "mastodon", "Mastodon", False
    budget = (200, 3600)
    _ACCT = re.compile(r"^@?([A-Za-z0-9_]{1,30})(?:@([A-Za-z0-9.-]+\.[A-Za-z]{2,}))?$")

    def lookup(self, idents):
        from app.modules.monitoring.service import UnsafeUrl, assert_public_url

        out = []
        for i in _usernames(idents):
            m = self._ACCT.match(i.value.strip())
            if not m:
                continue
            user, host = m.group(1), (m.group(2) or "mastodon.social").lower()
            if host != "mastodon.social":
                try:
                    assert_public_url(f"https://{host}/")  # a user-supplied instance: SSRF guard
                except UnsafeUrl:
                    continue
            p = self.get_json(f"https://{host}/api/v1/accounts/lookup", {"acct": user})
            if not isinstance(p, dict) or not str(p.get("url", "")).startswith("https://"):
                continue
            fields = "; ".join(f"{strip_html(f.get('name'))}: {strip_html(f.get('value'))}" for f in p.get("fields") or [] if isinstance(f, dict))
            out.append(_result(
                self.code, f"Mastodon ({host})", p["url"], f"{p.get('display_name') or user} (@{user}@{host}) on Mastodon",
                _snippet(user, p.get("display_name"), strip_html(p.get("note")), fields or None), i, "social_media"))  # fmt: skip
        return out


class StackExchangeLookup(PublicApi):
    code, name, is_demo = "stackexchange", "Stack Overflow", False
    budget = (250, 86400)

    def lookup(self, idents):
        out, seen = [], set()
        candidates = [i for i in idents if _type(i) in ("username", "social_handle", "full_name", "professional_name")]
        for i in candidates[:4]:
            name = _clean_username(i.value)
            if len(name) < 3 or name.casefold() in seen:
                continue
            seen.add(name.casefold())
            data = self.get_json("https://api.stackexchange.com/2.3/users",
                                 {"inname": name, "site": "stackoverflow", "pagesize": 10, "order": "desc", "sort": "reputation"})  # fmt: skip
            for u in (data or {}).get("items", []) if isinstance(data, dict) else []:
                shown = unescape(u.get("display_name") or "")
                if shown.casefold() != name.casefold() or not str(u.get("link", "")).startswith("https://"):
                    continue  # exact display-name matches only; "inname" is a substring search
                out.append(_result(
                    self.code, "Stack Overflow", u["link"], f"{shown} on Stack Overflow",
                    _snippet(shown, unescape(u.get("location") or ""), u.get("website_url")), i, "forum"))  # fmt: skip
        return out


ALL = {"gravatar": GravatarLookup, "github": GitHubLookup, "gitlab": GitLabLookup, "bluesky": BlueskyLookup,
       "mastodon": MastodonLookup, "stackexchange": StackExchangeLookup}  # fmt: skip
CREDITS = {
    "gravatar": {"name": "Gravatar", "url": "https://gravatar.com", "for": "public profiles"},
    "github": {"name": "GitHub", "url": "https://github.com", "for": "public profiles"},
    "gitlab": {"name": "GitLab", "url": "https://gitlab.com", "for": "public profiles"},
    "bluesky": {"name": "Bluesky", "url": "https://bsky.app", "for": "public profiles"},
    "mastodon": {"name": "Mastodon", "url": "https://joinmastodon.org", "for": "public profiles"},
    "stackexchange": {"name": "Stack Exchange", "url": "https://stackexchange.com", "for": "public profiles"},
}
