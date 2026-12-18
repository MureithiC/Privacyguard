# 02 — Software Requirements Specification (SRS)

Version 1.0 · 2026-12-18 · Follows the structure of IEEE 29148.

## 1. Introduction

### 1.1 Purpose
This document specifies the functional and non-functional requirements of PrivacyGuard. The requirement IDs are used in the code, the tests and the traceability matrix (doc 09).

### 1.2 Definitions
| Term | Meaning |
|---|---|
| Identity profile | A set of identifiers that belong to one person, owned by one account |
| Identifier | A name, alias, email, phone, username, handle, URL or address |
| Verified identifier | An identifier whose ownership has been proven (email or SMS code). Names and addresses are "self-declared" |
| Finding | A URL that may expose the profile's personal data |
| Confirmed finding | A finding the user has confirmed is about them |
| Removal request | A privacy request (erasure, correction, objection and so on) to an organisation about a finding |
| Quick Check | An anonymous check with no stored inputs |

### 1.3 User classes
* **Visitor**: anonymous; can use Quick Check and the password check only.
* **User**: a registered account holder; manages their own profiles.
* **Authorised representative** (Family): manages more profiles with recorded authority.
* **Admin / reviewer**: staff who verify privacy contacts and maintain the legal registry. Has no access to user identifiers.

## 2. User stories

| ID | Story | Acceptance criteria (summary) |
|---|---|---|
| US-01 | As a visitor, I want to check my email for breaches without signing up, so that I can see whether I'm at risk | Results within 5 s; sensitive breaches hidden; nothing stored |
| US-02 | As a visitor, I want to check whether a password has been leaked without sending it anywhere | Only the first 5 characters of the SHA-1 hash leave the browser |
| US-03 | As a visitor, I want a preview of how exposed my name is, so that I can decide whether to sign up | Only counts by category; no URLs |
| US-04 | As a visitor, when I click "Remove this", I'm asked to sign in and then taken back to continue | Return path kept through log-in |
| US-05 | As a user, I want to add and verify my emails and phone numbers | Codes expire after 15 min; at most 5 attempts |
| US-06 | As a user, I want to run a scan and see findings with confidence levels | Findings deduplicated; name-only matches marked "possible" |
| US-07 | As a user, I want to mark a finding as "not me" | It is hidden from the list and never offered for removal |
| US-08 | As a user, I want to see news and mentions with options that suit them | Public-interest content offers correction and de-indexing first |
| US-09 | As a user, I want to click Request Removal and get a ready-made request | The request names the law, its articles and the deadline, or says that no statutory right was found |
| US-10 | As a user, I want to edit, approve and then send the request | Sending is impossible without approval; editing after approval resets it |
| US-11 | As a user, I want to track each request and get reminders | Timeline of events; follow-up proposed when the deadline passes |
| US-12 | As a user, I want alerts when my email appears in a new breach | An alert with severity and a remediation checklist |
| US-13 | As a user, I want to be told if removed content comes back | A new finding linked to the original, and an alert |
| US-14 | As a user, I want to delete my account and all my data | Data erased per the retention policy; confirmation shown |
| US-15 | As a user, I want multifactor authentication | TOTP enrolment, verification and disable (password needed) |

## 3. Functional requirements

### 3.1 Quick Check, anonymous (FR-QC)
| ID | Requirement |
|---|---|
| FR-QC-1 | The system shall accept an email and/or a name, username or phone from an anonymous visitor and return a breach summary and an aggregate footprint preview |
| FR-QC-2 | The system shall not persist Quick Check inputs or results; it may store aggregate counters and an HMAC of the client IP for rate limiting |
| FR-QC-3 | Anonymous breach results shall exclude breaches flagged as sensitive, and anonymous footprint results shall contain counts by category only |
| FR-QC-4 | The system shall rate-limit Quick Check per IP (default 5 per hour) and globally |
| FR-QC-5 | The password check shall run in the browser using k-anonymity (SHA-1 prefix of 5 characters) |
| FR-QC-6 | Any action on a Quick Check result shall require authentication |

### 3.2 Authentication and account (FR-AUTH)
| ID | Requirement |
|---|---|
| FR-AUTH-1 | Register with email and password (minimum 12 characters; checked against a common-password list); password hashed with Argon2id |
| FR-AUTH-2 | Log in creates a server-side session (opaque token, hashed at rest) in an HttpOnly, Secure, SameSite=Lax cookie |
| FR-AUTH-3 | State-changing requests from a session must carry a CSRF token that matches the CSRF cookie (double-submit) |
| FR-AUTH-4 | Optional TOTP MFA; when enabled, log-in requires a valid code |
| FR-AUTH-5 | Log-in and registration are rate-limited; error messages do not reveal whether an account exists |
| FR-AUTH-6 | Account email verification; log out revokes the session; "log out everywhere" revokes all sessions |
| FR-AUTH-7 | Account deletion erases identity data immediately and the account after the retention period |

### 3.3 Identity management (FR-ID)
| ID | Requirement |
|---|---|
| FR-ID-1 | Users create identity profiles (Free and Personal: 1; Family: up to 5, with recorded authority) |
| FR-ID-2 | Identifiers of types full_name, alias, previous_name, email, phone, username, social_handle, website, address, employer, location can be added, edited and removed |
| FR-ID-3 | Identifier values are encrypted with AES-256-GCM; a keyed HMAC-SHA256 fingerprint over the normalised value supports lookups and uniqueness |
| FR-ID-4 | Emails and phones are verified with a 6-digit code (15 min expiry, 5 attempts); phones are normalised to E.164 |
| FR-ID-5 | Only verified email and phone identifiers are used in discovery queries and breach monitoring |
| FR-ID-6 | Identifier values never appear in logs |

### 3.4 Discovery (FR-DISC)
| ID | Requirement |
|---|---|
| FR-DISC-1 | A scan builds queries from the profile's names (with aliases) combined with verified emails, usernames, phones, location and employer |
| FR-DISC-2 | Providers are pluggable adapters selected by configuration; the demo provider is refused in production |
| FR-DISC-3 | Results are normalised: canonical URL, domain, title, description, category, exposed data types |
| FR-DISC-4 | Confidence is calculated from several attributes; a name-only match is capped at 0.40 ("possible") |
| FR-DISC-5 | Duplicates (the same canonical URL within a profile) update the existing finding instead of creating a new one |
| FR-DISC-6 | Users can confirm or reject a finding; rejected findings are excluded from removal |
| FR-DISC-7 | Findings support pagination, filtering (category, status, confidence, kind), sorting and text search |
| FR-DISC-8 | Each finding carries a removal-eligibility assessment and a recommended action |

### 3.5 News and mentions (FR-NEWS)
| ID | Requirement |
|---|---|
| FR-NEWS-1 | News search uses names, professional names, employer and usernames |
| FR-NEWS-2 | Each mention shows title, publisher, author, publication date, URL, context and confidence |
| FR-NEWS-3 | Mentions are assessed as personal exposure, inaccurate, outdated, potentially unlawful, public-interest journalism or historical reporting (with user input) |
| FR-NEWS-4 | Available actions are restricted to suit the assessment (for example, public-interest journalism: correction, de-indexing, or no action, not erasure by default) |

### 3.6 Removal requests (FR-REM)
| ID | Requirement |
|---|---|
| FR-REM-1 | A Request Removal action exists on every eligible, non-rejected finding |
| FR-REM-2 | Creating a request requires a confirmed finding and at least one verified email on the profile |
| FR-REM-3 | The organisation is resolved from the domain; only **verified** privacy contacts (with source URL and verification date) are used; otherwise the request becomes a manual submission with guidance |
| FR-REM-4 | The legal engine determines the applicable frameworks and rights; the template is chosen by jurisdiction and request type |
| FR-REM-5 | The user can edit the subject and body while the request is a draft |
| FR-REM-6 | Approval needs an explicit confirmation and records a SHA-256 hash of subject + body + recipient; editing after approval returns the request to draft |
| FR-REM-7 | Submission is refused unless approved and the hash matches; submission is idempotent (no duplicate sends) |
| FR-REM-8 | Submission evidence (time, channel, recipient, message ID, content hash) is stored; failures are recorded as events and leave the request resubmittable |
| FR-REM-9 | Statuses: draft, awaiting_approval, ready_to_submit, submitted, delivered, acknowledged, verification_required, under_review, approved, rejected, partially_fulfilled, removal_verified, no_response, escalation_required, closed; only allowed transitions are accepted |
| FR-REM-10 | A response deadline is calculated from the law; overdue requests move to no_response, and a follow-up or escalation (supervisory authority) is proposed |
| FR-REM-11 | Every change is recorded as a removal_request_event (complete history) |

### 3.7 Legal engine (FR-LEGAL)
| ID | Requirement |
|---|---|
| FR-LEGAL-1 | A registry of frameworks holds jurisdiction, legislation, rights (with article references), conditions, deadlines, exemptions, required information, supervisory authority, official links and last-reviewed date |
| FR-LEGAL-2 | Applicability is assessed from user location, organisation location, whether the organisation targets the user's market, content type and exemptions |
| FR-LEGAL-3 | Rights are never asserted where conditions are not met; the result says "possible", "likely" or "not applicable", with reasons |
| FR-LEGAL-4 | All assessments carry a not-legal-advice disclaimer |
| FR-LEGAL-5 | Templates are versioned per framework and request type; new frameworks are added as data |

### 3.8 Breach monitoring and alerts (FR-BR, FR-AL)
| ID | Requirement |
|---|---|
| FR-BR-1 | Verified emails are checked against Have I Been Pwned (v3) through a provider adapter with its own rate limiter |
| FR-BR-2 | Breach events (catalogue) and breach findings (per identifier) are stored with data classes, dates, severity and provider reference |
| FR-BR-3 | Plaintext passwords are never stored or displayed |
| FR-BR-4 | Monitoring runs on a schedule; new breaches create findings and alerts exactly once |
| FR-AL-1 | Alerts have severity: informational, low, medium, high, critical |
| FR-AL-2 | Breach alerts include remediation actions (change password, rotate reused passwords, enable MFA and so on) |
| FR-AL-3 | Users acknowledge alerts and mark remediation actions as done |
| FR-AL-4 | Alerts are delivered in the app and by email (respecting notification preferences) |

### 3.9 Continuous monitoring (FR-MON)
| ID | Requirement |
|---|---|
| FR-MON-1 | Monitoring schedules (rescan, breach check, URL re-check) per profile, with a frequency allowed by the plan |
| FR-MON-2 | URL re-check records availability, HTTP status and a content hash; a changed hash marks the finding "modified" |
| FR-MON-3 | Requests whose URL is gone (404 or 410, or identifiers no longer present) move to verification; the user confirms removal_verified |
| FR-MON-4 | Reappearance: a new finding exposing the same data (same exposure fingerprint) as a removed finding is linked to it, and a high-severity alert is raised |

### 3.10 Dashboard, settings and billing (FR-DASH, FR-SET, FR-BILL)
| ID | Requirement |
|---|---|
| FR-DASH-1 | The overview shows total exposures, confirmed, pending requests, removed, rejected, active alerts, recommendations, recent activity and protection progress |
| FR-DASH-2 | Pages: Overview, My Identity, Digital Footprint, News & Mentions, Removal Requests, Breach Monitoring, Security Alerts, Monitoring Settings, Privacy Settings, Account Security, Subscription & Billing |
| FR-SET-1 | Settings for language, time zone, country, notification channels |
| FR-SET-2 | Data export (JSON) of all of the user's data |
| FR-BILL-1 | Plans with entitlements (profiles, scans per month, requests per month, monitoring frequency) are enforced in the API |
| FR-BILL-2 | Billing stores only provider references; never card data |

## 4. Non-functional requirements

| ID | Category | Requirement |
|---|---|---|
| NFR-SEC-1 | Encryption | AES-256-GCM for identifier values, MFA secrets and request bodies; versioned keys; TLS 1.2+ in transit |
| NFR-SEC-2 | Isolation | Every query on user data is scoped by owner; automated tests prove cross-tenant access returns 404 |
| NFR-SEC-3 | AppSec | OWASP ASVS L2 targets: input validation (Pydantic), ORM-parameterised SQL, CSP and security headers, rate limiting |
| NFR-SEC-4 | Logging | Structured JSON logs with redaction of emails, phones, passwords, tokens; audit log for security events |
| NFR-SEC-5 | Supply chain | Dependency scanning (pip-audit, npm audit), SAST (Bandit, Ruff-S), CI on every push |
| NFR-PRIV-1 | Minimisation | No government ID required; Quick Check persists nothing personal |
| NFR-PRIV-2 | Retention | Sessions 14 days; verification codes 15 min; deleted accounts purged after 30 days; audit logs kept 1 year (pseudonymised) |
| NFR-PERF-1 | Performance | API p95 under 300 ms for reads; scans run asynchronously |
| NFR-AV-1 | Availability | 99.9% monthly for the web and API; workers can degrade without losing data (idempotent tasks) |
| NFR-I18N-1 | International | UTF-8 everywhere; E.164 phones; ISO 3166 countries; IANA time zones; ISO 4217 currency; UI strings externalised |
| NFR-ACC-1 | Accessibility | WCAG 2.2 AA: keyboard navigation, focus states, labels, contrast |
| NFR-OBS-1 | Observability | OpenTelemetry-compatible request IDs; health and readiness endpoints; metrics |
| NFR-MAINT-1 | Maintainability | Modular monolith; one package per domain; adapters for every external system |

## 5. External interfaces

| Interface | Purpose | Auth |
|---|---|---|
| Have I Been Pwned API v3 | Breached accounts, breach catalogue | `hibp-api-key` header |
| Pwned Passwords range API | k-anonymity password check (from the browser) | none |
| Brave Search API (web and news) | Discovery | `X-Subscription-Token` |
| SMTP / Amazon SES | Sending requests and notifications | SMTP credentials |
| SMS provider (Twilio or similar) | Phone verification | API key (adapter) |
| LLM API (Anthropic) | Classification and drafting assistance (optional) | API key |
| Stripe (later) | Payments | API key |
