"""Deterministic legal applicability engine (FR-LEGAL-2..4). No AI in this path."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

from app.modules.legal.registry import BY_CODE, DISCLAIMER, EU_EEA, FRAMEWORKS, REVIEW_STATUS


@dataclass
class LegalContext:
    request_type: str
    user_country: str | None
    user_region: str | None = None  # ISO 3166-2, e.g. US-CA, CA-QC
    org_country: str | None = None
    org_targets_markets: list[str] = field(default_factory=list)
    org_is_ccpa_business: bool | None = None
    content_category: str | None = None
    is_journalism: bool = False


@dataclass
class FrameworkAssessment:
    code: str
    legislation: str
    status: str  # likely | possible | not_applicable
    scope_reasons: list[str]
    right_available: bool
    article: str | None
    conditions: str | None
    exemptions_flagged: list[str]
    deadline_days: int | None
    deadline_text: str
    authority: dict
    links: list[str]
    last_reviewed: str


def _scope(fw: dict, ctx: LegalContext) -> tuple[str, list[str]]:
    """Return (status, reasons) for territorial / personal scope."""
    rule = fw["scope"]["rule"]
    uc, oc = (ctx.user_country or "").upper(), (ctx.org_country or "").upper()
    targets = {t.upper() for t in ctx.org_targets_markets}
    if rule == "eu_style":
        users = set(fw["scope"]["user_countries"])
        if uc not in users:
            return "not_applicable", ["You are not located in this jurisdiction."]
        if oc in users:
            return "likely", ["You are located here and the organisation is established here."]
        if targets & users:
            return "likely", ["The organisation offers services to, or monitors, people in your jurisdiction (Art. 3(2))."]
        if not oc:
            return "possible", ["The organisation's location is unknown; the law applies if it targets or monitors people where you live."]
        return "possible", ["The organisation is established elsewhere; the law applies only if it targets or monitors people where you live."]
    if rule == "kenya":
        if uc == "KE" or oc == "KE":
            return "likely", ["The Act covers processing of personal data of data subjects in Kenya and by controllers established in Kenya (s.4)."]
        return "not_applicable", ["Neither you nor the organisation is in Kenya."]
    if rule == "lgpd":
        if oc == "BR" or "BR" in targets:
            return "likely", ["Processing in Brazil or offering goods/services to people in Brazil (Art. 3)."]
        if uc == "BR":
            return "possible", ["You are in Brazil; LGPD applies if the data was collected in Brazil or the service is offered there (Art. 3)."]
        return "not_applicable", ["No connection to Brazil."]
    if rule == "ccpa":
        if (ctx.user_region or "").upper() != "US-CA":
            return "not_applicable", ["Only California residents have CCPA rights."]
        if ctx.org_is_ccpa_business is False:
            return "not_applicable", ["The organisation does not meet the CCPA 'business' thresholds."]
        if ctx.org_is_ccpa_business:
            return "likely", ["You are a California resident and the organisation is a covered business."]
        return "possible", ["You are a California resident; CCPA applies if the organisation meets the 'business' thresholds."]
    if rule == "canada":
        if uc != "CA":
            return "not_applicable", ["Only applies to personal information handled in Canada or about people in Canada."]
        return ("likely" if oc == "CA" else "possible"), ["Private-sector organisations handling personal information in commercial activity."]
    if rule == "australia":
        if uc != "AU" and oc != "AU":
            return "not_applicable", ["No connection to Australia."]
        return "possible", ["Applies to APP entities (generally businesses with turnover over A$3m, and all data traders)."]
    return "not_applicable", ["Unknown scope rule."]


def assess(ctx: LegalContext) -> dict:
    results: list[FrameworkAssessment] = []
    for fw in FRAMEWORKS:
        status, reasons = _scope(fw, ctx)
        right = fw["rights"].get(ctx.request_type)
        if fw["code"] == "CA_PIPEDA" and ctx.request_type == "deindexing" and (ctx.user_region or "").upper() != "CA-QC":
            right = None  # de-indexing right is Québec-only
        flagged = []
        if ctx.is_journalism or ctx.content_category == "news":
            flagged = [e["text"] for e in fw["exemptions"] if e["code"] in ("journalism", "free_speech")]
            if flagged and ctx.request_type in ("erasure", "remove_contact_info") and status != "not_applicable":
                status = "possible"
                reasons = reasons + ["Journalism exemptions may apply, so erasure is uncertain; consider correction or de-indexing."]
        if right is None and status != "not_applicable":
            reasons = reasons + [f"This law does not give a specific '{ctx.request_type.replace('_', ' ')}' right."]
            status = "not_applicable"
        results.append(
            FrameworkAssessment(
                code=fw["code"], legislation=fw["legislation"], status=status, scope_reasons=reasons,
                right_available=right is not None, article=(right or {}).get("article"),
                conditions=(right or {}).get("conditions"), exemptions_flagged=flagged,
                deadline_days=fw["deadline_days"], deadline_text=fw["deadline_text"], authority=fw["authority"],
                links=fw["links"], last_reviewed=fw["last_reviewed"].isoformat(),
            )  # fmt: skip
        )
    order = {"likely": 0, "possible": 1, "not_applicable": 2}
    results.sort(key=lambda r: order[r.status])
    applicable = [r for r in results if r.status != "not_applicable"]
    primary = applicable[0] if applicable else None
    deadlines = [r.deadline_days for r in applicable if r.deadline_days]
    return {
        "request_type": ctx.request_type,
        "primary_framework": primary.code if primary else None,
        "applicable": [asdict(r) for r in applicable],
        "not_applicable": [{"code": r.code, "reasons": r.scope_reasons} for r in results if r.status == "not_applicable"],
        "response_deadline_days": min(deadlines) if deadlines else 30,
        "template_framework": primary.code if primary and primary.status == "likely" else (primary.code if primary else "GENERIC"),
        "disclaimer": DISCLAIMER,
        "review_status": REVIEW_STATUS,
    }


def list_frameworks() -> list[dict]:
    out = []
    for fw in FRAMEWORKS:
        out.append({**{k: v for k, v in fw.items() if k != "last_reviewed"},
                    "last_reviewed": fw["last_reviewed"].isoformat(), "review_status": REVIEW_STATUS})  # fmt: skip
    return out


def framework(code: str) -> dict | None:
    return BY_CODE.get(code)


def country_in_eu(country: str | None) -> bool:
    return (country or "").upper() in EU_EEA
