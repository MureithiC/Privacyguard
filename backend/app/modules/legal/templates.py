"""Versioned request templates (FR-LEGAL-5), rendered in a sandboxed Jinja environment so a template
(or a value inside it) can never execute code. Templates are seeded into `legal_request_templates`."""

from __future__ import annotations

from datetime import date

from jinja2 import StrictUndefined
from jinja2.sandbox import SandboxedEnvironment
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import LegalRequestTemplate, RequestType
from app.modules.legal.registry import FRAMEWORKS

_env = SandboxedEnvironment(undefined=StrictUndefined, autoescape=False, keep_trailing_newline=True)

TYPE_LABELS = {
    "erasure": "Request for erasure of personal data",
    "remove_contact_info": "Request to remove my contact information",
    "rectification": "Request for correction of inaccurate personal data",
    "anonymisation": "Request to anonymise my personal data",
    "restriction": "Request to restrict processing of my personal data",
    "objection": "Objection to processing of my personal data",
    "deindexing": "Request to de-list search results about me",
    "outdated_removal": "Request to remove outdated personal information",
    "data_broker_opt_out": "Request to delete my profile and opt out of sale or sharing",
    "access": "Request for access to my personal data",
}

ASKS = {
    "erasure": "Please erase all personal data you hold about me, including the page listed below, and confirm once this is done.",
    "remove_contact_info": "Please remove my contact details (such as my phone number, email address and home address) from the page listed below and from any other page you publish.",
    "rectification": "The page listed below contains inaccurate information about me. Please correct it as follows:\n\n[Describe the correction]",
    "anonymisation": "Please anonymise the page listed below by removing my name and any details that identify me.",
    "restriction": "Please restrict the processing of my personal data shown on the page listed below while this request is considered.",
    "objection": "I object to the processing of my personal data shown on the page listed below. Please stop processing it and remove it from publication.",
    "deindexing": "Please stop showing the URL listed below in search results for searches on my name.",
    "outdated_removal": "The page listed below contains information about me that is out of date and no longer relevant. Please remove it or update it.",
    "data_broker_opt_out": "Please delete the profile about me listed below, delete any other records you hold about me, and do not sell or share my personal information in future.",
    "access": "Please provide a copy of the personal data you hold about me, the purposes of processing, the sources and the recipients.",
}

BODY = """Dear Privacy / Data Protection Team at {{ organisation }},

{{ ask }}

Page concerned: {{ url }}
Information concerned: {{ data_types }}

{% if legal_basis %}I make this request under {{ legal_basis }}. Please confirm receipt and respond within the time limit that this law sets.
{% else %}I am asking you to honour this request in line with your privacy policy and good practice.
{% endif %}
To help you find my records, my details are:
Name: {{ full_name }}
Contact email: {{ contact_email }}

Please do not use the information in this request for any purpose other than responding to it. If you need more information to verify my identity, please tell me what you need and why.

{% if agent_note %}{{ agent_note }}
{% endif %}Kind regards,
{{ full_name }}
{{ today }}
"""

SUBJECT = "{{ type_label }}{% if framework_short %} ({{ framework_short }}){% endif %}"

AGENT_NOTE = (
    "This request was prepared and sent with the help of PrivacyGuard on my instruction. Please reply directly to me "
    "at the contact email above."
)

SHORT = {"GDPR": "GDPR", "UK_GDPR": "UK GDPR", "KE_DPA": "Kenya Data Protection Act 2019", "CCPA": "CCPA/CPRA",
         "LGPD": "LGPD", "CA_PIPEDA": "PIPEDA", "AU_PRIVACY": "Privacy Act 1988"}  # fmt: skip


def seed_templates(db: Session) -> None:
    codes = [f["code"] for f in FRAMEWORKS] + ["GENERIC"]
    existing = {(t.framework_code, t.request_type.value, t.locale): t for t in db.scalars(select(LegalRequestTemplate))}
    for code in codes:
        for rt in RequestType:
            current = existing.get((code, rt.value, "en"))
            if current is not None:
                # Re-seeding publishes reviewed wording changes as a new version.
                if (current.subject_template, current.body_template) != (SUBJECT, BODY):
                    current.subject_template, current.body_template = SUBJECT, BODY
                    current.version += 1
                continue
            db.add(LegalRequestTemplate(
                framework_code=code, request_type=rt, locale="en", version=1,
                subject_template=SUBJECT, body_template=BODY, last_reviewed=date(2026, 12, 1),
            ))  # fmt: skip
    db.flush()


def find_template(db: Session, framework_code: str, request_type: str, locale: str = "en") -> LegalRequestTemplate | None:
    for code in (framework_code, "GENERIC"):
        t = db.scalar(
            select(LegalRequestTemplate)
            .where(
                LegalRequestTemplate.framework_code == code,
                LegalRequestTemplate.request_type == RequestType(request_type),
                LegalRequestTemplate.locale == locale,
                LegalRequestTemplate.active.is_(True),
            )
            .order_by(LegalRequestTemplate.version.desc())
        )
        if t:
            return t
    return None


def render(template: LegalRequestTemplate | None, variables: dict) -> tuple[str, str]:
    subject_src = template.subject_template if template else SUBJECT
    body_src = template.body_template if template else BODY
    rt = variables["request_type"]
    vars_ = {
        "type_label": TYPE_LABELS[rt], "ask": ASKS[rt], "agent_note": AGENT_NOTE,
        "framework_short": SHORT.get(variables.get("framework_code") or "", ""), **variables,
    }  # fmt: skip
    return _env.from_string(subject_src).render(**vars_).strip(), _env.from_string(body_src).render(**vars_).strip() + "\n"


def today_str() -> str:
    return date.today().strftime("%d %B %Y")
