# 07 · Data Protection Impact Assessment (DPIA) plan

PrivacyGuard processes personal data on a large scale, including data about people's online exposure and breach history. It profiles data subjects in order to match content to them and it monitors them continuously. Under GDPR Art. 35, the UK ICO's list of high-risk processing, and Kenya DPA s.31, **a DPIA is required before launch**. This document is the plan and the first-pass assessment that the full DPIA builds on. It is not legal advice; the DPO or external counsel must sign it off.

## 1. Plan and owners

| Step | Owner | Output | When |
|---|---|---|---|
| 1. Describe the processing (this doc, §2–3) | Product + Eng | Data inventory, flows | Done (draft) |
| 2. Consult: DPO, security, sample users, counsel in each launch market (EU, UK, KE first) | DPO | Consultation notes | Before beta |
| 3. Assess necessity and proportionality (§4) | DPO + counsel | Signed assessment | Before beta |
| 4. Identify and score risks to individuals (§5) | DPO + Security | Risk register | Draft below |
| 5. Decide mitigations; record residual risk | DPO, CTO | Sign-off | Before public launch |
| 6. Prior consultation with the supervisory authority if high residual risk remains | DPO | Letter / response | If needed |
| 7. Review: annually, and whenever a new data source, provider, market or AI feature is added | DPO | Updated DPIA | Ongoing |

## 2. Nature of the processing

| Category | Data | Source | Lawful basis (GDPR / UK GDPR) | Kenya DPA |
|---|---|---|---|---|
| Account | Email, password hash, country/region, display name | User | Contract (6(1)(b)) | s.30(1)(b)(i) contract |
| Identity profile | Names, aliases, emails, phones, usernames, addresses, URLs | User | Contract; explicit **consent** recorded for discovery and monitoring | s.30 consent and contract |
| Findings | URLs, titles, snippets, exposed data types about the user | Search/news providers (public web) | Contract (the service the user asked for) | Same |
| Breach data | Breach names, dates, data classes for the user's verified emails | HIBP | Contract | Same |
| Requests | Request text, recipient, responses | User + organisations | Contract; consent per request (approval record) | Same |
| Third parties named in results | Incidental data about other people with the same name | Providers | Legitimate interests (6(1)(f)). Minimised: name-only matches marked "possible"; rejected matches excluded | s.30(1)(b)(vi) |
| Special category (inferred) | Sensitive breaches (for example a dating site) could reveal sexual life | HIBP | Only shown to the verified owner; never in Quick Check; Art. 9(2)(a) explicit consent at monitoring opt-in (B-44) | s.44–46 sensitive data |
| Telemetry | Request IDs, HMAC'd IPs, audit events | System | Legitimate interests (security) | Same |

**Not collected:** government IDs, identity documents (deferred, see ADR-0003), third-party account passwords, plaintext breached passwords, payment card data (the payment provider holds it).

## 3. Data flows and transfers

```mermaid
flowchart LR
  U[User browser] -- TLS --> W[Web / API, primary region e.g. eu-west-1]
  W --> DB[(Postgres, AES-256-GCM fields, KMS-encrypted volume)]
  W --> R[(Redis: rate-limit counters, task queue; no identifiers in plain text)]
  W -- email hash queries --> HIBP[HIBP, Australia]
  W -- name/username queries --> SP[Search API, e.g. Brave, USA]
  W -- request emails --> SES[Email provider] --> ORG[Data controllers worldwide]
  W -. optional, off by default .-> LLM[LLM API]
```

International transfers: HIBP (Australia: no EU adequacy decision, so SCCs are needed) and the search API (USA: EU–US DPF certification or SCCs). Kenya: s.48–50 safeguards apply to transfers outside Kenya. Each transfer needs a transfer impact assessment and a DPA with the provider (B-45). Requests to organisations are user-initiated transfers made at the user's explicit instruction.

## 4. Necessity and proportionality

* **Data minimisation:** discovery uses only identifiers the user provides. Email and phone must be verified first, and at most 12 queries run per scan. Quick Check stores nothing.
* **Accuracy:** confidence scoring; a name alone is capped at "possible"; users confirm or reject matches; rejected matches are excluded from future results.
* **Storage limitation:** retention table in `04-data-model-erd.md`. Account deletion shreds identifiers immediately and purges everything after 30 days.
* **Rights of the user:** export (`/settings/export`), rectification (edit identifiers), erasure (account deletion), objection (monitoring can be switched off), restriction (pause schedules).
* **Transparency:** in-product explanations, demo labelling, and the legal disclaimer on every assessment.

## 5. Risk register (risks to individuals)

| # | Risk | Likelihood | Severity | Mitigations | Residual |
|---|---|---|---|---|---|
| D1 | The platform is used to profile or stalk another person | Medium | High | Verified identifiers only; counts-only anonymous check; authority basis for non-self profiles; audit; abuse heuristics (B-20) | Medium → needs B-20 before launch |
| D2 | Breach of our database exposes a "map" of each user's exposure | Low | High | Field encryption, KMS, least privilege, no plain identifiers in logs, pen test | Low |
| D3 | A request is sent to the wrong recipient, disclosing the user's data | Low | Medium | Verified contact registry only (ADR-0005); user sees the recipient before approving | Low |
| D4 | A wrong match leads the user to target an innocent publisher, or causes distress | Medium | Low | Confidence bands, user confirmation, legal disclaimer | Low |
| D5 | Sensitive breach (for example a dating site) revealed to someone other than the account owner | Low | High | Only shown for verified emails, never anonymously | Low |
| D6 | AI mis-classification or injected content leads to a harmful action | Low | Medium | AI assistive only, off by default; deterministic gates (ADR-0006) | Low |
| D7 | Journalistic content wrongly pressed for deletion (affects freedom of expression) | Medium | Medium | News assessments; public interest limits actions to correction or de-indexing; journalism exemptions flagged | Low |
| D8 | Data transfers to countries without adequacy | Certain | Low–Medium | SCCs / DPF, TIA, minimised payloads (HIBP sees only the email) | Low |

## 6. Sign-off

| Role | Name | Decision | Date |
|---|---|---|---|
| DPO | _pending_ | | |
| CTO | _pending_ | | |
| Counsel (EU/UK) | _pending_ | | |
| Counsel (Kenya) | _pending_ | | |

## Addendum (December 2026): free discovery sources
Scans send identifiers to these free public services, each only what it needs: Gravatar (SHA-256 hash of a verified email), GitHub, GitLab, Bluesky, Mastodon (the username or handle), Stack Exchange, Hacker News Search, Wikipedia (names and usernames as exact phrases), GDELT (names), XposedOrNot (verified email), Internet Archive (the finding's page URL only, never identifiers). Emails and phone numbers are never sent to public search engines. Request URLs are not logged. Each service's privacy terms should be reviewed and listed in the privacy notice before public launch.
