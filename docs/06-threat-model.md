# 06 · Security threat model

Method: STRIDE per trust boundary, then the OWASP Top 10 (2021) and the OWASP API Top 10 (2023) as checklists. Scope: the MVP as built (web, API, worker, Postgres, Redis, external providers). Rating: **L**ikelihood × **I**mpact on a 1–3 scale.

## Assets
| Asset | Why it matters |
|---|---|
| A1 Identifier values (emails, phones, names, addresses, usernames) | The core of a doxxing kit if leaked; the product's reason to exist is protecting them. |
| A2 Findings and evidence (where a person is exposed) | A map of a person's exposure. |
| A3 Removal request bodies and correspondence | Contain identifiers and legal claims. |
| A4 Credentials: password hashes, session tokens, MFA secrets | Account takeover. |
| A5 Encryption and fingerprint keys, provider API keys, SMTP credentials | Compromise of everything above. |
| A6 The verified contact registry | Integrity: a tampered contact sends people's data to an attacker. |
| A7 Platform reputation: sending domain, HIBP and search API standing | Abuse could get us blocked or blacklisted. |

## Trust boundaries
1. Browser ↔ Web/API (internet). 2. API ↔ Postgres/Redis (private network). 3. API/worker ↔ third-party providers (HIBP, Brave, SMTP, optional LLM). 4. Worker ↔ **arbitrary public URLs** (page re-check). 5. Staff reviewer ↔ admin endpoints. 6. LLM ↔ untrusted page text.

## STRIDE analysis

| # | Threat | Boundary | L×I | Mitigation (implemented unless marked) | Test / evidence |
|---|---|---|---|---|---|
| S1 | Credential stuffing or brute force against login | 1 | 3×3 | Argon2id; generic errors; lockout plus rate limit per account and IP; optional TOTP MFA. *Planned:* breached-password check at signup (B-12) | `test_account_lockout_after_repeated_failures`, `test_login_errors_are_generic` |
| S2 | Session theft via XSS | 1 | 2×3 | HttpOnly, Secure, SameSite cookie; strict CSP; React escaping; no `dangerouslySetInnerHTML` | headers test; CSP in `next.config.mjs` |
| S3 | CSRF on state-changing calls | 1 | 2×3 | Double-submit token for cookie auth; SameSite=Lax | `test_csrf_required_for_cookie_authenticated_writes` |
| S4 | **Using the platform to profile someone else** (stalker adds a victim's email, scans, requests their data) | 1 | 3×3 | Quick Check returns counts only and stores nothing; account discovery and monitoring use only **verified** email and phone; non-self profiles require a declared authority basis and are audited; requests carry the user's identity and go only to verified contacts. *Planned:* abuse heuristics (B-20) | `test_unverified_email_is_not_used_for_discovery`, `test_unverified_email_is_not_monitored`, `test_quick_check_*` |
| T1 | Contact registry tampering, so requests go to an attacker | 5 | 2×3 | Reviewer role only; `source_url` required by a DB check constraint; changes audited. *Planned:* two-person verification (B-22) | `test_contacts_require_reviewer_role_and_source` |
| T2 | Request text altered after the user approved it | 1 | 2×3 | Approval hash over the exact content; any edit forces re-approval; submit re-verifies | `test_editing_after_approval_requires_reapproval` |
| T3 | Ciphertext swapped between rows or tenants | 2 | 1×3 | AES-GCM associated data binds table, column and owner | `test_encrypt_roundtrip_and_context_binding`, `test_tampered_ciphertext_rejected` |
| R1 | User disputes having authorised a request | 1 | 2×2 | Consent record with the approval hash, timestamp and HMAC(IP); request events; audit log | full-flow test checks events and consent |
| I1 | Database dump or snapshot leak | 2 | 2×3 | Field-level AES-256-GCM, HMAC fingerprints, RDS encryption with KMS; keys held outside the DB | `test_identifiers_are_encrypted_at_rest` |
| I2 | Secrets or identifiers in logs | 2 | 3×2 | JSON logger with redaction of emails, phones, tokens and passwords; validation errors never echo input | `test_secrets_never_appear_in_logs`, `test_redaction_*` |
| I3 | IDOR: reading another user's finding or request | 1 | 3×3 | Every query scoped by the owner; returns 404 | `test_user_cannot_access_another_users_data` |
| I4 | Account enumeration | 1 | 2×1 | Generic login errors; Argon2 burn on unknown accounts to equalise timing. *Known gap:* registration returns `email_taken` (B-13: switch to "check your email") | auth tests |
| I5 | **SSRF** through page re-check of attacker-supplied URLs | 4 | 2×3 | Public IPs only after DNS resolution; ports 80 and 443; each redirect re-validated; size and time limits | `test_ssrf_guard_blocks_internal_addresses` |
| I6 | Plaintext breached passwords | 3 | 1×3 | Never collected. Pwned Passwords k-anonymity runs in the browser (SHA-1 prefix only, with padding) | `/password-check` page; CSP allows only that host |
| D1 | Quick Check abuse exhausting HIBP or Brave quota | 1,3 | 3×2 | Per-IP HMAC limit plus a global limit; provider rate limiters; 429 back-off. *Planned:* CAPTCHA or Turnstile on Quick Check (B-14), WAF | `test_quick_check_is_rate_limited` |
| D2 | Using our mail sender to spam organisations | 3 | 2×2 | Requests only to verified contacts, only after approval, idempotent, monthly plan quotas, follow-ups capped at 2 | quota, idempotency and follow-up tests |
| E1 | Privilege escalation to reviewer | 5 | 1×3 | Role column changed only by a DB operation (no API); `require_role` dependency | reviewer test |
| E2 | **Prompt injection** from page content steering the AI | 6 | 2×2 | LLM off by default; page text wrapped as untrusted data; output never chooses recipients, legal basis or approval (ADR-0006) | design and code review; tests to be added with the LLM features (B-40) |
| E3 | Template injection in legal templates | 2 | 1×3 | Jinja `SandboxedEnvironment`; templates editable only via seed or migration | — |
| X1 | Supply chain: vulnerable dependency | — | 2×3 | `pip-audit` and `npm audit` in CI; pinned lockfile; Dependabot (B-26) | CI |
| X2 | Demo or test configuration reaching production | — | 2×3 | Config validator refuses dev keys, demo providers, insecure cookies, the dev mailbox and non-SMTP mail | `test_production_refuses_*` |

## OWASP API Top 10 (2023) coverage

| Risk | Status |
|---|---|
| API1 Broken object-level authorisation | Owner scoping everywhere; isolation test |
| API2 Broken authentication | Argon2id, lockout, MFA, opaque sessions |
| API3 Broken object-property authorisation | Pydantic input models whitelist fields; output serialisers are explicit |
| API4 Unrestricted resource consumption | Rate limits, page_size ≤ 100, query cap of 12 per scan, plan quotas, fetch size limits |
| API5 Broken function-level authorisation | `require_role("reviewer")` on admin endpoints |
| API6 Unrestricted access to sensitive business flows | Quick Check limits; approval plus quotas on sending |
| API7 SSRF | Guard on re-check |
| API8 Security misconfiguration | Production config validator; security headers; interactive docs and OpenAPI not served in production (`test_production_app_does_not_serve_interactive_docs`) |
| API9 Improper inventory management | Versioned `/api/v1`; OpenAPI exported |
| API10 Unsafe consumption of APIs | Provider adapters validate responses, handle 4xx and 5xx, and time out |

## Security testing status (honest)

| Activity | Status |
|---|---|
| Unit, integration and authorisation tests | ✅ 89 backend tests and 4 browser E2E tests run and passing |
| SAST (bandit `-ll`) | ✅ run, no medium or high findings |
| Dependency scanning | ✅ pip-audit: no known vulns. npm audit is in CI |
| DAST (OWASP ZAP baseline against staging) | ❌ not yet run (B-28) |
| External penetration test | ❌ required before public launch (B-32) |

## Incident response (summary; full procedure in the runbook)
Detect (alerts, user report) → triage (severity S1–S4) → contain (revoke sessions, rotate keys, disable the provider or sending) → eradicate → recover → notify. The GDPR and UK GDPR supervisory authority is notified within 72 h when there is risk to individuals. The Kenya ODPC is notified within 72 h. Affected users are notified without undue delay → post-mortem.
