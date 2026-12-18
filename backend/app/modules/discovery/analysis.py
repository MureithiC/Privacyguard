"""Deterministic discovery analysis: URL canonicalisation, classification, exposure detection and
confidence scoring (FR-DISC-3, FR-DISC-4). Pure functions, so they are easy to unit-test."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from app.db.models import ContentCategory, IdentifierType

# ───────── URLs ─────────
_TRACKING = re.compile(r"^(utm_.*|fbclid|gclid|mc_[a-z]+|ref|ref_src|igshid|si)$", re.I)
_MULTI_PART_TLDS = {
    "co.uk", "org.uk", "ac.uk", "gov.uk", "com.au", "net.au", "org.au", "co.ke", "or.ke", "go.ke", "ac.ke",
    "com.br", "org.br", "co.za", "co.nz", "co.jp", "com.ng", "com.mx", "co.in", "gc.ca", "qc.ca",
}  # fmt: skip


def canonical_url(url: str) -> str:
    parts = urlsplit(url.strip())
    host = (parts.hostname or "").lower().removeprefix("www.")
    port = f":{parts.port}" if parts.port and parts.port not in (80, 443) else ""
    query = urlencode(sorted((k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if not _TRACKING.match(k)))
    path = re.sub(r"/{2,}", "/", parts.path or "/")
    if len(path) > 1:
        path = path.rstrip("/")
    return urlunsplit(("https" if parts.scheme in ("http", "https") else parts.scheme, host + port, path, query, ""))


def registrable_domain(url_or_host: str) -> str:
    host = urlsplit(url_or_host).hostname if "://" in url_or_host else url_or_host
    labels = (host or "").lower().removeprefix("www.").split(".")
    if len(labels) >= 3 and ".".join(labels[-2:]) in _MULTI_PART_TLDS:
        return ".".join(labels[-3:])
    return ".".join(labels[-2:])


# ───────── classification ─────────
# Well-known sites by category (classification only; contacts live in the verified registry).
KNOWN_DOMAINS: dict[str, ContentCategory] = {
    **dict.fromkeys(["spokeo.com", "whitepages.com", "beenverified.com", "truepeoplesearch.com", "fastpeoplesearch.com",
                     "radaris.com", "mylife.com", "intelius.com", "peekyou.com", "instantcheckmate.com",
                     "truthfinder.com", "peoplefinders.com", "192.com", "thatsthem.com", "clustrmaps.com",
                     "peoplefinder-demo.example"], ContentCategory.people_search),
    **dict.fromkeys(["acxiom.com", "epsilon.com", "oracle.com", "lexisnexis.com", "zoominfo.com", "rocketreach.co",
                     "apollo.io", "databroker-demo.example"], ContentCategory.data_broker),
    **dict.fromkeys(["facebook.com", "instagram.com", "linkedin.com", "x.com", "twitter.com", "tiktok.com",
                     "youtube.com", "pinterest.com", "threads.net", "bsky.app", "snapchat.com", "gravatar.com", "github.com",
                     "gitlab.com", "mastodon.social"], ContentCategory.social_media),
    **dict.fromkeys(["reddit.com", "quora.com", "stackexchange.com", "stackoverflow.com", "ycombinator.com", "forum-demo.example"],
                    ContentCategory.forum),
    **dict.fromkeys(["medium.com", "substack.com", "wordpress.com", "blogspot.com", "tumblr.com"], ContentCategory.blog),
    **dict.fromkeys(["yelp.com", "yellowpages.com", "crunchbase.com", "directory-demo.example"], ContentCategory.directory),
    **dict.fromkeys(["bbc.co.uk", "bbc.com", "nytimes.com", "theguardian.com", "reuters.com", "apnews.com",
                     "nation.africa", "standardmedia.co.ke", "cnn.com", "washingtonpost.com", "abc.net.au",
                     "cbc.ca", "globo.com", "lemonde.fr", "spiegel.de", "dailynews-demo.example",
                     "localgazette-demo.example"], ContentCategory.news),
}  # fmt: skip

_KEYWORDS: list[tuple[re.Pattern, ContentCategory]] = [
    (re.compile(r"people search|background check|public records|phone lookup|reverse (phone|address)|relatives", re.I),
     ContentCategory.people_search),
    (re.compile(r"court|registry|gazette notice|land records|voter", re.I), ContentCategory.public_record),
    (re.compile(r"\bforum\b|thread|discussion|replies", re.I), ContentCategory.forum),
    (re.compile(r"directory|yellow pages|listing", re.I), ContentCategory.directory),
    (re.compile(r"\bblog\b|posted by", re.I), ContentCategory.blog),
]


def classify(domain: str, title: str | None, snippet: str | None, kind: str, hint: str | None = None) -> ContentCategory:
    if kind == "news":
        return ContentCategory.news
    if domain in KNOWN_DOMAINS:
        return KNOWN_DOMAINS[domain]
    if hint:
        try:
            return ContentCategory(hint)
        except ValueError:
            pass
    text = f"{title or ''} {snippet or ''}"
    for pattern, cat in _KEYWORDS:
        if pattern.search(text):
            return cat
    return ContentCategory.search_result


# ───────── exposure detection & scoring ─────────
WEIGHTS = {
    IdentifierType.full_name: 0.30, IdentifierType.alias: 0.20, IdentifierType.previous_name: 0.20,
    IdentifierType.professional_name: 0.20, IdentifierType.email: 0.45, IdentifierType.phone: 0.45,
    IdentifierType.username: 0.30, IdentifierType.social_handle: 0.30, IdentifierType.website: 0.35,
    IdentifierType.address: 0.40, IdentifierType.location: 0.10, IdentifierType.employer: 0.15,
}  # fmt: skip
NAME_TYPES = {IdentifierType.full_name, IdentifierType.alias, IdentifierType.previous_name, IdentifierType.professional_name}
NAME_ONLY_CAP = 0.40

_GENERIC = [
    ("street_address", re.compile(r"\b\d{1,5}\s+\w+(\s\w+)?\s(street|st|road|rd|avenue|ave|lane|ln|drive|dr|close|way)\b", re.I)),
    ("phone", re.compile(r"(?<!\d)(\+?\d[\d\s().-]{8,}\d)(?!\d)")),
    ("email", re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")),
    ("age_or_birth_date", re.compile(r"\b(age[sd]?\s?\d{2}|born\s+(in\s+)?\d{4}|date of birth|dob)\b", re.I)),
    ("relatives", re.compile(r"\brelatives?\b|\bfamily members\b", re.I)),
    ("past_addresses", re.compile(r"\b(past|previous) addresses\b", re.I)),
]


def _norm(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def _digits(text: str) -> str:
    return re.sub(r"\D", "", text)


@dataclass
class IdentifierValue:
    id: str
    type: IdentifierType
    value: str


@dataclass
class MatchResult:
    confidence: float
    band: str
    matched_ids: list[str] = field(default_factory=list)
    matched_types: list[str] = field(default_factory=list)
    exposed_types: list[str] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)


def _present(ident: IdentifierValue, text: str, digits: str) -> bool:
    if ident.type == IdentifierType.phone:
        d = _digits(ident.value)
        return len(d) >= 9 and d[-9:] in digits
    val = _norm(ident.value)
    if not val:
        return False
    if ident.type in (IdentifierType.username, IdentifierType.social_handle):
        return re.search(rf"(?<![\w]){re.escape(val)}(?![\w])", text) is not None
    if ident.type == IdentifierType.website:
        return _norm(ident.value.split("://")[-1].rstrip("/")) in text
    return val in text


def band_for(confidence: float) -> str:
    return "strong" if confidence > 0.70 else "likely" if confidence >= NAME_ONLY_CAP else "possible"


def score(identifiers: list[IdentifierValue], title: str | None, snippet: str | None, category: ContentCategory,
          keyed_ids: list[str] | None = None) -> MatchResult:
    """keyed_ids: identifiers a source looked up exactly (e.g. Gravatar by email), credited even if not displayed."""
    raw = f"{title or ''} {snippet or ''}"
    text, digits = _norm(raw), _digits(raw)
    total = 0.0
    matched_ids, matched_types, reasons = [], [], []
    best_name = 0.0
    keyed = set(keyed_ids or [])
    for ident in identifiers:
        exact = ident.id in keyed
        if not exact and not _present(ident, text, digits):
            continue
        matched_ids.append(ident.id)
        if ident.type.value not in matched_types:
            matched_types.append(ident.type.value)
        w = WEIGHTS.get(ident.type, 0.1)
        if ident.type in NAME_TYPES:
            best_name = max(best_name, w)  # several names count once
        else:
            total += w
        label = ident.type.value.replace("_", " ")
        reasons.append(f"found by an exact {label} lookup" if exact and not _present(ident, text, digits) else f"{label} matches")
    total += best_name
    non_name = [t for t in matched_types if IdentifierType(t) not in NAME_TYPES]
    if matched_types and category in (ContentCategory.people_search, ContentCategory.data_broker):
        total += 0.05
    if matched_types and not non_name:
        total = min(total, NAME_ONLY_CAP - 0.01)
        reasons.append("only a name matches: shared names are common, so please confirm")
    confidence = round(min(total, 0.99), 2)

    exposed = [t for t in matched_types]
    for label, pattern in _GENERIC:
        if pattern.search(raw) and label not in exposed:
            if label == "phone" and "phone" in exposed:
                continue
            if label == "email" and "email" in exposed:
                continue
            exposed.append(label)
    return MatchResult(confidence, band_for(confidence), matched_ids, matched_types, exposed, reasons)


# ───────── eligibility (FR-DISC-8) ─────────
def assess_eligibility(category: ContentCategory, band: str, status: str) -> tuple[dict, str]:
    if status == "rejected":
        return {"eligible": False, "reason": "You marked this as not about you.", "suggested_types": []}, "No action needed"
    base: dict = {"eligible": True, "needs_confirmation": status not in ("confirmed", "removal_requested", "removed")}
    if category in (ContentCategory.people_search, ContentCategory.data_broker):
        base |= {"suggested_types": ["data_broker_opt_out", "erasure", "remove_contact_info"],
                 "reason": "People-search sites and data brokers generally must honour deletion or opt-out requests."}
        action = "Request removal from this people-search / data broker site"
    elif category == ContentCategory.news:
        base |= {"suggested_types": ["rectification", "deindexing", "anonymisation", "outdated_removal"],
                 "reason": "News content may be protected as journalism; correction or de-indexing is often more appropriate."}
        action = "Review the article and choose correction, anonymisation or de-indexing"
    elif category == ContentCategory.social_media:
        base |= {"suggested_types": ["erasure", "remove_contact_info"],
                 "reason": "If this is your own account, use the platform's settings. If it's impersonation or someone else's post, request removal."}
        action = "Check whether it's your own account; otherwise request removal"
    elif category == ContentCategory.search_result:
        base |= {"suggested_types": ["deindexing"], "reason": "A search result can be de-indexed where the law allows."}
        action = "Request de-indexing"
    elif category == ContentCategory.public_record:
        base |= {"suggested_types": ["rectification", "restriction"],
                 "reason": "Public records often have legal exemptions; correction of errors is usually possible."}
        action = "Request correction if inaccurate"
    else:
        base |= {"suggested_types": ["erasure", "remove_contact_info", "deindexing"],
                 "reason": "The site owner can be asked to remove personal data."}
        action = "Request removal of your personal information"
    if band == "possible" and base["needs_confirmation"]:
        action = "Confirm this is you before requesting removal"
    return base, action
