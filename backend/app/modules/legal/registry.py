"""Legal framework registry (FR-LEGAL-1).

IMPORTANT: this is engineering seed data written from the public text of each law. It MUST be reviewed
and signed off by qualified counsel in each jurisdiction before production use (see docs/11 runbook,
"Legal registry review"). Each entry carries `last_reviewed` and `review_status`.

Deadlines are in calendar days unless stated. `None` = no fixed statutory deadline.
"""

from __future__ import annotations

from datetime import date

REVIEW_STATUS = "engineering_draft_pending_legal_review"

EU_EEA = {
    "AT", "BE", "BG", "HR", "CY", "CZ", "DK", "EE", "FI", "FR", "DE", "GR", "HU", "IE", "IT", "LV", "LT", "LU",
    "MT", "NL", "PL", "PT", "RO", "SK", "SI", "ES", "SE", "IS", "LI", "NO",
}  # fmt: skip

FRAMEWORKS: list[dict] = [
    {
        "code": "GDPR",
        "jurisdiction": "European Union / EEA",
        "legislation": "Regulation (EU) 2016/679 (General Data Protection Regulation)",
        "scope": {"user_countries": sorted(EU_EEA), "rule": "eu_style"},
        "rights": {
            "access": {"article": "Art. 15"},
            "rectification": {"article": "Art. 16"},
            "erasure": {"article": "Art. 17", "conditions": "One of the Art. 17(1) grounds applies, e.g. data no longer necessary, consent withdrawn, objection under Art. 21, or unlawful processing."},
            "restriction": {"article": "Art. 18"},
            "objection": {"article": "Art. 21"},
            "deindexing": {"article": "Art. 17 and Art. 21 (as applied to search engines, CJEU C-131/12 Google Spain)"},
            "anonymisation": {"article": "Art. 17 / Art. 5(1)(c) data minimisation"},
            "remove_contact_info": {"article": "Art. 17"},
            "outdated_removal": {"article": "Art. 17(1)(a) and Art. 5(1)(d)"},
            "data_broker_opt_out": {"article": "Art. 21(2)-(3) (direct marketing) and Art. 17"},
        },
        "deadline_days": 30, "deadline_text": "Without undue delay and within one month of receipt (Art. 12(3)); extendable by two further months for complex requests.",
        "exemptions": [
            {"code": "journalism", "text": "Freedom of expression and information, including journalism (Art. 17(3)(a), Art. 85)."},
            {"code": "legal_obligation", "text": "Compliance with a legal obligation or a task in the public interest (Art. 17(3)(b))."},
            {"code": "legal_claims", "text": "Establishment, exercise or defence of legal claims (Art. 17(3)(e))."},
            {"code": "archiving", "text": "Archiving in the public interest, research or statistics (Art. 17(3)(d))."},
        ],
        "required_information": ["Name", "Contact email", "URL(s) concerned", "Data concerned", "Grounds for the request"],
        "authority": {"name": "Your national Data Protection Authority (list on the EDPB website)", "url": "https://www.edpb.europa.eu/about-edpb/about-edpb/members_en"},
        "links": ["https://eur-lex.europa.eu/eli/reg/2016/679/oj"],
        "last_reviewed": date(2026, 12, 1),
    },
    {
        "code": "UK_GDPR",
        "jurisdiction": "United Kingdom",
        "legislation": "UK GDPR and Data Protection Act 2018 (as amended by the Data (Use and Access) Act 2025)",
        "scope": {"user_countries": ["GB"], "rule": "eu_style"},
        "rights": {
            "access": {"article": "Art. 15"}, "rectification": {"article": "Art. 16"}, "erasure": {"article": "Art. 17"},
            "restriction": {"article": "Art. 18"}, "objection": {"article": "Art. 21"},
            "deindexing": {"article": "Art. 17 and Art. 21 (search engines)"}, "anonymisation": {"article": "Art. 17"},
            "remove_contact_info": {"article": "Art. 17"}, "outdated_removal": {"article": "Art. 17(1)(a)"},
            "data_broker_opt_out": {"article": "Art. 21(2)-(3) and Art. 17"},
        },
        "deadline_days": 30, "deadline_text": "Without undue delay and within one month; extendable by two further months where complex.",
        "exemptions": [
            {"code": "journalism", "text": "Special purposes exemption (DPA 2018 Sch. 2 Part 5 para 26: journalistic, academic, artistic, literary)."},
            {"code": "legal_claims", "text": "Legal claims and legal obligations."},
        ],
        "required_information": ["Name", "Contact email", "URL(s) concerned", "Data concerned", "Grounds"],
        "authority": {"name": "Information Commissioner's Office (ICO)", "url": "https://ico.org.uk/make-a-complaint/"},
        "links": ["https://www.legislation.gov.uk/ukpga/2018/12/contents"],
        "last_reviewed": date(2026, 12, 1),
    },
    {
        "code": "KE_DPA",
        "jurisdiction": "Kenya",
        "legislation": "Data Protection Act, 2019 (No. 24 of 2019) and Data Protection (General) Regulations, 2021",
        "scope": {"user_countries": ["KE"], "org_countries": ["KE"], "rule": "kenya"},
        "rights": {
            "access": {"article": "s.26(b)"}, "objection": {"article": "s.26(c)"},
            "rectification": {"article": "s.26(d) and s.40(1)(a)"},
            "erasure": {"article": "s.26(e) and s.40(1)(b)", "conditions": "Data is false or misleading, or the controller is no longer authorised to retain it."},
            "remove_contact_info": {"article": "s.40(1)(b)"}, "outdated_removal": {"article": "s.40(1)(a)-(b)"},
            "restriction": {"article": "s.34"}, "anonymisation": {"article": "s.40"},
            "data_broker_opt_out": {"article": "s.37 (commercial use) and s.26(c)"},
            "deindexing": {"article": "s.26(c) and s.40 (as applied to search operators; untested)"},
        },
        "deadline_days": 14, "deadline_text": "Regulations 2021 set short response periods for rectification and erasure requests; confirm the exact period with counsel.",
        "exemptions": [
            {"code": "journalism", "text": "Journalism, literature and art exemption (s.52)."},
            {"code": "legal_obligation", "text": "Processing required by law or for legal claims (s.51)."},
        ],
        "required_information": ["Name", "Contact", "Data concerned", "URL(s)", "Grounds"],
        "authority": {"name": "Office of the Data Protection Commissioner (ODPC)", "url": "https://www.odpc.go.ke/"},
        "links": ["https://kenyalaw.org/kl/fileadmin/pdfdownloads/Acts/2019/TheDataProtectionAct__No24of2019.pdf"],
        "last_reviewed": date(2026, 12, 1),
    },
    {
        "code": "CCPA",
        "jurisdiction": "California, United States",
        "legislation": "California Consumer Privacy Act as amended by the CPRA (Cal. Civ. Code §1798.100 et seq.) and the Delete Act (SB 362)",
        "scope": {"user_regions": ["US-CA"], "rule": "ccpa"},
        "rights": {
            "access": {"article": "§1798.110"},
            "erasure": {"article": "§1798.105", "conditions": "Applies to personal information the business collected from the consumer; data brokers must also honour Delete Act requests."},
            "remove_contact_info": {"article": "§1798.105"},
            "rectification": {"article": "§1798.106"},
            "data_broker_opt_out": {"article": "§1798.120 (opt-out of sale/sharing) and §1798.99.86 (Delete Act)"},
            "objection": {"article": "§1798.120 (opt-out of sale/sharing)"},
            "restriction": {"article": "§1798.121 (limit use of sensitive personal information)"},
        },
        "deadline_days": 45, "deadline_text": "Respond within 45 calendar days (extendable once by 45 days with notice); confirm receipt within 10 business days.",
        "exemptions": [
            {"code": "free_speech", "text": "Exercise of free speech (§1798.105(d)(4)); publicly available information is excluded from 'personal information'."},
            {"code": "legal_obligation", "text": "Compliance with a legal obligation (§1798.105(d))."},
        ],
        "required_information": ["Name", "Email", "California residency", "Data concerned"],
        "authority": {"name": "California Privacy Protection Agency (CPPA) / California Attorney General", "url": "https://cppa.ca.gov/"},
        "links": ["https://leginfo.legislature.ca.gov/faces/codes_displayText.xhtml?division=3.&part=4.&lawCode=CIV&title=1.81.5"],
        "notes": "Applies only to 'businesses' meeting the statutory thresholds. California residents can also use the state's Delete Request and Opt-out Platform (DROP) for registered data brokers.",
        "last_reviewed": date(2026, 12, 1),
    },
    {
        "code": "LGPD",
        "jurisdiction": "Brazil",
        "legislation": "Lei Geral de Proteção de Dados Pessoais (Lei nº 13.709/2018)",
        "scope": {"user_countries": ["BR"], "org_countries": ["BR"], "rule": "lgpd"},
        "rights": {
            "access": {"article": "Art. 18, II"}, "rectification": {"article": "Art. 18, III"},
            "anonymisation": {"article": "Art. 18, IV"}, "restriction": {"article": "Art. 18, IV (blocking)"},
            "erasure": {"article": "Art. 18, IV and VI", "conditions": "Unnecessary, excessive or unlawfully processed data, or data processed on consent."},
            "remove_contact_info": {"article": "Art. 18, IV"}, "outdated_removal": {"article": "Art. 18, IV"},
            "objection": {"article": "Art. 18, §2"}, "data_broker_opt_out": {"article": "Art. 18, IX and §2"},
            "deindexing": {"article": "Art. 18 (application to search engines is unsettled)"},
        },
        "deadline_days": 15, "deadline_text": "Full access responses within 15 days (Art. 19, II); other requests 'immediately' or per ANPD regulation.",
        "exemptions": [
            {"code": "journalism", "text": "Processing exclusively for journalistic, artistic or academic purposes (Art. 4, II)."},
        ],
        "required_information": ["Name", "Contact", "Data concerned", "Request"],
        "authority": {"name": "Autoridade Nacional de Proteção de Dados (ANPD)", "url": "https://www.gov.br/anpd/"},
        "links": ["https://www.planalto.gov.br/ccivil_03/_ato2015-2018/2018/lei/l13709.htm"],
        "last_reviewed": date(2026, 12, 1),
    },
    {
        "code": "CA_PIPEDA",
        "jurisdiction": "Canada (federal; Québec Law 25 for Québec residents)",
        "legislation": "Personal Information Protection and Electronic Documents Act (PIPEDA); Québec Act respecting the protection of personal information in the private sector (as amended by Law 25)",
        "scope": {"user_countries": ["CA"], "rule": "canada"},
        "rights": {
            "access": {"article": "PIPEDA Sch. 1, Principle 4.9"},
            "rectification": {"article": "PIPEDA Principle 4.9.5"},
            "objection": {"article": "PIPEDA Principle 4.3.8 (withdraw consent)"},
            "erasure": {"article": "PIPEDA Principle 4.5.3; Québec Act s.28", "conditions": "Information no longer needed, inaccurate, or collected/used without consent; Québec residents have stronger erasure and de-indexing rights."},
            "remove_contact_info": {"article": "PIPEDA Principle 4.3.8"},
            "deindexing": {"article": "Québec Act s.28.1 (Québec residents only)"},
            "data_broker_opt_out": {"article": "PIPEDA Principle 4.3.8"},
        },
        "deadline_days": 30, "deadline_text": "30 days, extendable in limited cases (PIPEDA s.8(3)); Québec: 30 days.",
        "exemptions": [{"code": "journalism", "text": "Journalistic, artistic or literary purposes (PIPEDA s.4(2)(c))."}],
        "required_information": ["Name", "Contact", "Data concerned"],
        "authority": {"name": "Office of the Privacy Commissioner of Canada (OPC); Commission d'accès à l'information du Québec", "url": "https://www.priv.gc.ca/"},
        "links": ["https://laws-lois.justice.gc.ca/eng/acts/p-8.6/"],
        "last_reviewed": date(2026, 12, 1),
    },
    {
        "code": "AU_PRIVACY",
        "jurisdiction": "Australia",
        "legislation": "Privacy Act 1988 (Cth) and Australian Privacy Principles (APPs)",
        "scope": {"user_countries": ["AU"], "rule": "australia"},
        "rights": {
            "access": {"article": "APP 12"},
            "rectification": {"article": "APP 13"},
            "data_broker_opt_out": {"article": "APP 7 (direct marketing opt-out)"},
            "objection": {"article": "APP 7.6"},
        },
        "deadline_days": 30, "deadline_text": "Respond within a reasonable period, usually 30 days (APP 12.4, APP 13.5).",
        "exemptions": [
            {"code": "journalism", "text": "Media organisations acting in the course of journalism (s.7B(4))."},
            {"code": "small_business", "text": "Most businesses with annual turnover of A$3m or less are not covered."},
        ],
        "required_information": ["Name", "Contact", "Information concerned"],
        "authority": {"name": "Office of the Australian Information Commissioner (OAIC)", "url": "https://www.oaic.gov.au/privacy/privacy-complaints"},
        "links": ["https://www.legislation.gov.au/C2004A03712/latest/text"],
        "notes": "There is no general statutory right to erasure. Requests are framed as correction (APP 13) or as asking the entity to destroy information it no longer needs (APP 11.2).",
        "last_reviewed": date(2026, 12, 1),
    },
]

BY_CODE = {f["code"]: f for f in FRAMEWORKS}

DISCLAIMER = (
    "This assessment is automated guidance, not legal advice. Whether a right applies depends on facts we "
    "may not know. For important matters, consult a qualified lawyer in your jurisdiction."
)
