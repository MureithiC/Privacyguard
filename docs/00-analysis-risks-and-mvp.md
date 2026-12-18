# 00 — Requirements Analysis, Risks and MVP Scope

| | |
|---|---|
| Product | PrivacyGuard |
| Document status | Draft for review |
| Date | 2026-12-18 |

## 1. Analysis summary

PrivacyGuard has a simple central loop, **FIND → REVIEW → REQUEST REMOVAL → TRACK → VERIFY → MONITOR**. Most of the difficulty sits in four places:

1. **Data sources.** Nobody can "search the internet" for a person without licensed search APIs, data-broker coverage and breach intelligence. The product is only as good as its providers, so every provider sits behind an adapter and is switched on by configuration.
2. **Being right about identity.** A shared name proves nothing. Showing a stranger's data to a user, or sending a removal request about the wrong person, harms someone. Confidence scoring has to be deterministic, use several attributes, and leave the user to confirm the match.
3. **Legal correctness across countries.** Rights differ by jurisdiction, by who the organisation is and what it does, and by exemptions such as journalism. The engine has to be deterministic, versioned, reviewable by lawyers, and never presented as legal advice.
4. **Acting on the user's behalf.** Sending a request to an organisation is an outward action that is hard to undo. It needs explicit approval of the exact text, an idempotent submission, evidence, and a clear line between *sent* and *fulfilled*.

## 2. Change requested by the product owner: check without registration

> "It should allow one to check without registration but once found and needs action, require login."

This is adopted as **FR-QC (Quick Check)**. It creates one significant risk: an anonymous lookup tool can be used to look up *other people*, which would turn PrivacyGuard into the kind of people-search service it exists to fight. The design therefore splits the anonymous and the signed-in experience:

| Capability | Anonymous (no account) | Signed in with verified identifiers |
|---|---|---|
| Password exposure check (k-anonymity, runs in the browser) | ✅ full result | ✅ |
| Email breach check | ✅ breach names, dates and data categories, **excluding sensitive breaches** (the same as Have I Been Pwned's public behaviour) | ✅ all breaches, incl. sensitive ones, once the email is verified |
| Footprint preview (name / username / phone) | ✅ **aggregate counts only**: "3 people-search sites, 1 news article". No URLs, no snippets, no source names | ✅ full findings with URLs, evidence and confidence |
| Request removal, track, monitor, alerts | ❌ "Sign in to take action" | ✅ |

Controls on the anonymous path:

* Per-IP and global rate limits (default 5 checks per hour per IP), with the IP stored only as a keyed HMAC.
* **Nothing the visitor types is stored.** Results are returned once and discarded. The only record kept is an aggregate counter.
* Sensitive breaches (HIBP `IsSensitive`) and any finding detail are only ever shown after ownership of the identifier has been verified.
* A clear call to action: "Create a free account to see where, and to request removal."

## 3. Risk register

| ID | Risk | Type | L | I | Mitigation |
|---|---|---|---|---|---|
| R1 | Platform used to look up other people (stalking, doxxing) | Legal / ethical | M | H | Anonymous results are aggregate-only; full detail needs **verified** identifiers; rate limits; abuse monitoring; Family plan needs proof of authority |
| R2 | False identity match leads to a removal request about someone else | Legal | M | H | Multi-attribute deterministic scoring; name-only matches are capped at "possible"; the user must confirm a finding before any request |
| R3 | Fabricated privacy contacts or legal claims | Legal | M | H | Contacts registry needs a `source_url` and `verified_at`; unverified contacts can never be sent to automatically; the legal registry is versioned and reviewed |
| R4 | Request sent without consent, or twice | Legal | L | H | Approval records a SHA-256 hash of the exact approved text; submit refuses if the text changed; idempotency key per request |
| R5 | Breach or leak of the identifiers we hold | Security | L | Critical | AES-256-GCM field encryption, HMAC fingerprints for lookups, tenant isolation tests, redacting logger, least privilege |
| R6 | Provider terms of service broken (scraping, CAPTCHA bypass) | Legal | M | M | Official APIs only; Playwright only on sites that permit it; never bypass CAPTCHAs or log-ins; manual workflow as the fallback |
| R7 | Journalism or public-interest content targeted for deletion | Legal / reputational | M | M | The news module classifies content; public-interest content defaults to correction or de-indexing options, never erasure as the default |
| R8 | Prompt injection through discovered web pages | Security | M | M | Page content treated as untrusted data; LLM output limited to schema-validated enums; the LLM never takes legal or submission decisions |
| R9 | "Removed" claimed when content is still live | Product / legal | M | M | Separate statuses for *submitted* and *removal verified*; verification re-fetches the URL; no guarantee of deletion in any copy |
| R10 | Provider cost or rate limits (HIBP, search APIs) | Operational | H | M | Per-provider rate limiter and quotas by plan; caching; scheduled monitoring rather than real-time |
| R11 | Legal rules go stale | Legal | H | M | `last_reviewed` on each rule; a CI warning when a rule is more than 180 days old; legal sign-off process (runbook) |
| R12 | Cross-border transfer of user data | Legal | M | M | Region-pinned hosting (EU by default); SCCs with processors; DPIA (doc 07) |
| R13 | Email deliverability: requests land in spam or bounce | Operational | M | M | SES or Postmark with SPF, DKIM and DMARC; bounces recorded as a failed delivery; manual fallback |

L = likelihood, I = impact.

## 4. Recommended MVP scope

**In the MVP (built in this repository):**

* Anonymous Quick Check (breach names, aggregate footprint preview) and an anonymous password check.
* Registration and log-in (Argon2id), server-side sessions, CSRF protection, TOTP multifactor authentication, rate limiting.
* Identity profiles with encrypted identifiers, email and phone verification codes.
* A discovery engine with a provider abstraction: a Brave Search adapter (web and news) and a **demo provider** for development, which is blocked in production.
* Confidence scoring, deduplication, categorisation and exposed-data detection; the user confirms or rejects each match.
* News and mentions with public-interest assessment and the right set of actions.
* The removal request engine: legal assessment, templates, review and edit, hash-bound approval, email submission (SMTP adapter), evidence, the 14-status state machine, follow-up deadlines.
* A legal registry covering 7 frameworks (GDPR, UK GDPR, Kenya DPA 2019, CCPA/CPRA, LGPD, Canada PIPEDA plus Québec Law 25, Australia Privacy Act).
* Breach monitoring through Have I Been Pwned (needs a key) with alerts, severities and a remediation checklist.
* Continuous monitoring: re-checking URLs, verifying removals and detecting reappearance (Celery beat).
* The dashboard and all of the pages listed in the brief.
* Subscription plans and entitlements (the plan catalogue and quota checks). **Payment capture is not built** (Stripe adapter interface only).

**Deferred to later phases:**

* Playwright form automation for specific data brokers (each broker needs a legal and terms-of-service review).
* Additional breach providers; push notifications; mobile app.
* Family and enterprise roles past the data model (the schema already supports several profiles per account).
* Stripe payment capture, invoices and tax.
* A full LLM integration in production. The interface, guards and a deterministic fallback are built; a live model is optional, enabled with `LLM_PROVIDER=anthropic`.
