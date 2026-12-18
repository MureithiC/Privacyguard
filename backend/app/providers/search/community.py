"""Free, key-less mention search on public community sites.

  Hacker News  hn.algolia.com/api/v1/search?query=&tags=(story,comment)   official HN search API (Algolia)
  Wikipedia    {lang}.wikipedia.org/w/api.php?action=query&list=search     MediaWiki API; needs a descriptive UA

Only names and usernames are sent. Emails and phone numbers are never sent to these public search engines, and
the queries are exact phrases, so a shared name still needs the user's confirmation (scoring caps name-only matches).
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from urllib.parse import quote

from app.providers.http import PublicApi, strip_html
from app.providers.search.base import RawResult

_PHONEISH = re.compile(r"\+?\d[\d\s().-]{6,}")


def phrase_for(query: str) -> str | None:
    """The first exact phrase of a planned query, if it is a name or username (never an email or phone)."""
    found = re.findall(r'"([^"]+)"', query)
    p = " ".join((found[0] if found else query).split())
    if len(p) < 4 or "@" in p or _PHONEISH.fullmatch(p):
        return None
    return p


class HackerNewsSearch(PublicApi):
    code, is_demo, supports = "hackernews", False, {"web"}
    budget = (500, 3600)

    def search(self, query, kind, limit=20):
        p = phrase_for(query)
        if kind != "web" or not p:
            return []
        data = self.get_json("https://hn.algolia.com/api/v1/search",
                             {"query": f'"{p}"', "tags": "(story,comment)", "hitsPerPage": min(max(limit, 1), 30)})  # fmt: skip
        out = []
        for h in (data or {}).get("hits", []) if isinstance(data, dict) else []:
            oid = str(h.get("objectID") or "")
            if not oid.isdigit():
                continue
            is_comment = bool(h.get("comment_text"))
            title = h.get("title") or (f"Comment on: {h.get('story_title')}" if h.get("story_title") else "Hacker News comment")
            body = strip_html(h.get("comment_text") or h.get("story_text"))[:800]
            author = h.get("author")
            published = None
            if isinstance(h.get("created_at_i"), int):
                published = datetime.fromtimestamp(h["created_at_i"], UTC)
            out.append(RawResult(
                url=f"https://news.ycombinator.com/item?id={oid}", title=strip_html(title)[:300],
                snippet=" · ".join(x for x in (f"by {author}" if author else None, body or h.get("url")) if x),
                kind="web", site_name="Hacker News", author=author, published_at=published, provider_code=self.code,
                extra={"category_hint": "forum", "comment": is_comment},
            ))  # fmt: skip
        return out


class WikipediaSearch(PublicApi):
    code, is_demo, supports = "wikipedia", False, {"web"}
    budget = (300, 3600)

    def __init__(self, client=None, lang: str = "en"):
        super().__init__(client)
        self.lang = lang if re.fullmatch(r"[a-z]{2,3}", lang) else "en"

    def search(self, query, kind, limit=20):
        p = phrase_for(query)
        if kind != "web" or not p or " " not in p:
            return []  # people's names only; single tokens (usernames) give noise on an encyclopedia
        data = self.get_json(f"https://{self.lang}.wikipedia.org/w/api.php",
                             {"action": "query", "list": "search", "srsearch": f'"{p}"', "format": "json",
                              "srlimit": min(max(limit, 1), 20), "srprop": "snippet|timestamp"})  # fmt: skip
        out = []
        for r in ((data or {}).get("query") or {}).get("search", []) if isinstance(data, dict) else []:
            title = r.get("title")
            if not title or r.get("ns", 0) != 0:
                continue
            out.append(RawResult(
                url=f"https://{self.lang}.wikipedia.org/wiki/{quote(title.replace(' ', '_'))}", title=f"{title} – Wikipedia",
                snippet=strip_html(r.get("snippet")), kind="web", site_name="Wikipedia", provider_code=self.code,
                extra={"category_hint": "other", "encyclopedia": True},
            ))  # fmt: skip
        return out


CREDITS = {
    "hackernews": {"name": "Hacker News Search (Algolia)", "url": "https://hn.algolia.com", "for": "forum mentions"},
    "wikipedia": {"name": "Wikipedia", "url": "https://www.wikipedia.org", "for": "encyclopedia mentions"},
}
