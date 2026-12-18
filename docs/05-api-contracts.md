# 05 · API contracts

Base URL: `/api/v1`. The machine-readable contract is **`docs/openapi.json`** (OpenAPI 3.1, exported from the running code). When the API runs, interactive docs are at `/api/v1/docs`.

## Conventions

| Topic | Contract |
|---|---|
| Versioning | URL prefix `/api/v1`. Breaking changes go to `/api/v2`, and v1 is kept for at least 6 months after v2 ships. Additive fields are not breaking. |
| Success | `{"data": …}`; lists add `"meta": {"page", "page_size", "total", "pages"}` |
| Error | `{"error": {"code": "snake_case", "message": "human readable", "details": … }}` with the HTTP status below. Validation errors (422) list field paths and never echo submitted values. |
| Auth (browser) | `pg_session` HttpOnly cookie set by `/auth/register` and `/auth/login`. Unsafe methods must send `X-CSRF-Token` equal to the `pg_csrf` cookie, otherwise `403 csrf_failed`. |
| Auth (API clients) | `Authorization: Bearer <session token>`, returned once by login as `data.token`. CSRF does not apply. |
| Tenant isolation | Another user's resource returns `404 not_found`, never 403. |
| Pagination | `page` (1-based) and `page_size` (≤ 100). |
| Idempotency | `POST /removal-requests/{id}/submit` requires the header `Idempotency-Key`. Same key → same response. Same key on a different request → `409 idempotency_conflict`. |
| Rate limits | Login 10 per 15 min per account and IP; Quick Check 5 per hour per IP (configurable) plus a global cap; breach check 6 per hour per user; verification codes 5 attempts. Limited calls return `429 rate_limited` with `Retry-After`. |
| Plan limits | `402 plan_limit` with `details.limit` and `details.plan`. |
| Request ID | Every response carries `X-Request-ID`, which also appears in the structured logs. |

## Status codes and error codes

| HTTP | Codes |
|---|---|
| 400 | `terms_required`, `weak_password`, `invalid_email`, `invalid_phone`, `invalid_url`, `code_invalid`, `code_expired`, `mfa_invalid`, `mfa_not_setup`, `type_not_suitable`, `confirm_first`, `finding_rejected`, `verify_email_first`, `authority_required`, `source_required`, `approval_required`, `approval_stale`, `manual_confirmation_required`, `confirmation_required`, `not_editable`, `not_verifiable`, `follow_up_not_due`, `follow_up_limit`, `invalid_transition`, `invalid_status`, `already_closed` |
| 401 | `unauthorized`, `invalid_credentials` (generic, so it does not reveal whether the account exists), `mfa_required` |
| 402 | `plan_limit`, `payments_unavailable` |
| 403 | `forbidden`, `csrf_failed` |
| 404 | `not_found` |
| 409 | `email_taken`, `duplicate_identifier`, `duplicate_request`, `idempotency_conflict`, `has_requests` |
| 422 | `validation_error` |
| 423 / 429 | `code_locked`, `rate_limited` |
| 502 / 503 | `email_send_failed`, `provider_auth`, `provider_rate_limited`, `no_provider`, `hibp` |

## Endpoints (generated from the OpenAPI document)

`public` = no session needed · `user` = signed-in user, own data only · `reviewer` = staff role for the contact registry.

| Method | Path | Access | Summary |
|---|---|---|---|
| `DELETE` | `/api/v1/account` | user | Delete Account |
| `GET` | `/api/v1/activity` | user | Activity |
| `POST` | `/api/v1/admin/contacts/{contact_id}/deactivate` | reviewer | Deactivate Contact |
| `POST` | `/api/v1/admin/contacts/{contact_id}/verify` | reviewer | Verify Contact |
| `GET` | `/api/v1/admin/organisations` | reviewer | List Orgs |
| `POST` | `/api/v1/admin/organisations` | reviewer | Upsert Org |
| `POST` | `/api/v1/admin/organisations/{org_id}/contacts` | reviewer | Add Contact |
| `GET` | `/api/v1/alerts` | user | List Alerts |
| `POST` | `/api/v1/alerts/{alert_id}/acknowledge` | user | Acknowledge |
| `POST` | `/api/v1/alerts/{alert_id}/actions/{action_id}` | user | Toggle Action |
| `POST` | `/api/v1/auth/login` | public | Login |
| `POST` | `/api/v1/auth/logout` | user | Logout |
| `POST` | `/api/v1/auth/logout-all` | user | Logout All |
| `GET` | `/api/v1/auth/me` | user | Me |
| `POST` | `/api/v1/auth/mfa/disable` | user | Mfa Disable |
| `POST` | `/api/v1/auth/mfa/enable` | user | Mfa Enable |
| `POST` | `/api/v1/auth/mfa/setup` | user | Mfa Setup |
| `POST` | `/api/v1/auth/password` | user | Change Password |
| `POST` | `/api/v1/auth/register` | public | Register |
| `POST` | `/api/v1/auth/verify-email` | user | Verify Email |
| `POST` | `/api/v1/auth/verify-email/request` | user | Request Email Verification |
| `POST` | `/api/v1/billing/plan` | user | Change Plan |
| `GET` | `/api/v1/billing/plans` | public | Plans |
| `GET` | `/api/v1/billing/subscription` | user | Subscription |
| `GET` | `/api/v1/breaches` | user | List Breaches |
| `POST` | `/api/v1/breaches/check` | user | Check |
| `GET` | `/api/v1/dashboard/overview` | user | Overview |
| `GET` | `/api/v1/findings` | user | List Findings |
| `GET` | `/api/v1/findings/{finding_id}` | user | Read Finding |
| `PATCH` | `/api/v1/findings/{finding_id}` | user | Note Finding |
| `POST` | `/api/v1/findings/{finding_id}/confirm` | user | Confirm Finding |
| `POST` | `/api/v1/findings/{finding_id}/reject` | user | Reject Finding |
| `POST` | `/api/v1/identifiers` | user | Add Identifier |
| `PATCH` | `/api/v1/identifiers/{identifier_id}` | user | Update Identifier |
| `DELETE` | `/api/v1/identifiers/{identifier_id}` | user | Delete Identifier |
| `POST` | `/api/v1/identifiers/{identifier_id}/send-code` | user | Send Identifier Code |
| `POST` | `/api/v1/identifiers/{identifier_id}/verify` | user | Verify Identifier |
| `POST` | `/api/v1/legal/assess` | user | Assess Preview |
| `GET` | `/api/v1/legal/frameworks` | public | Frameworks |
| `GET` | `/api/v1/mentions` | user | List Mentions |
| `POST` | `/api/v1/mentions/{finding_id}/assessment` | user | Assess Mention |
| `GET` | `/api/v1/meta` | public | Meta |
| `GET` | `/api/v1/monitoring` | user | List Schedules |
| `POST` | `/api/v1/monitoring` | user | Update Schedule |
| `POST` | `/api/v1/monitoring/run` | user | Run Now |
| `GET` | `/api/v1/notifications` | user | List Notifications |
| `POST` | `/api/v1/notifications/read` | user | Mark Read |
| `GET` | `/api/v1/profiles` | user | List Profiles |
| `POST` | `/api/v1/profiles` | user | Create Profile |
| `GET` | `/api/v1/profiles/{profile_id}` | user | Read Profile |
| `PATCH` | `/api/v1/profiles/{profile_id}` | user | Update Profile |
| `DELETE` | `/api/v1/profiles/{profile_id}` | user | Delete Profile |
| `POST` | `/api/v1/quick-check` | public | Quick Check |
| `POST` | `/api/v1/removal-requests` | user | Create |
| `GET` | `/api/v1/removal-requests` | user | List Requests |
| `GET` | `/api/v1/removal-requests/{request_id}` | user | Read |
| `PATCH` | `/api/v1/removal-requests/{request_id}` | user | Edit |
| `POST` | `/api/v1/removal-requests/{request_id}/approve` | user | Approve |
| `POST` | `/api/v1/removal-requests/{request_id}/follow-up` | user | Follow Up |
| `POST` | `/api/v1/removal-requests/{request_id}/status` | user | Record Status |
| `POST` | `/api/v1/removal-requests/{request_id}/submit` | user | Submit |
| `POST` | `/api/v1/removal-requests/{request_id}/withdraw` | user | Withdraw |
| `POST` | `/api/v1/scans` | user | Create Scan |
| `GET` | `/api/v1/scans` | user | List Scans |
| `GET` | `/api/v1/scans/{scan_id}` | user | Read Scan |
| `GET` | `/api/v1/settings` | user | Get Settings |
| `PATCH` | `/api/v1/settings` | user | Patch Settings |
| `GET` | `/api/v1/settings/export` | user | Export Data |
| `GET` | `/healthz` | public | Healthz |
| `GET` | `/readyz` | public | Readyz |

The development-only `GET /api/v1/dev/outbox` is mounted only when `ENVIRONMENT` is development or test **and** `DEV_MAILBOX=true`. Production configuration refuses it, and it is not part of the contract.

### Mapping to the brief's suggested endpoints

All suggested endpoints exist with the same paths, with these additions:

- `/identifiers/{id}/send-code`, because verification is a two-step flow;
- `/findings/{id}/confirm|reject`, for match confirmation;
- `/removal-requests/{id}/status|follow-up|withdraw`;
- `/quick-check`, for the anonymous flow;
- `/mentions`, for news;
- `/legal/*`, `/notifications`, `/dashboard/overview` and `/settings/export`;
- `DELETE /account`.

`POST /monitoring` updates a monitoring schedule; `GET /breaches` lists breach findings.

## Key contracts

### Quick Check (anonymous)
```http
POST /api/v1/quick-check
{"email": "amina@example.com", "full_name": "Amina Otieno", "username": null, "location": "Nairobi"}
```
```json
{"data": {
  "breaches": {"count": 1, "hidden_sensitive": true,
               "items": [{"title": "DemoShop (demo)", "domain": "demoshop.example", "breach_date": "2021-03-14",
                          "data_classes": ["Email addresses", "Passwords", "Names", "Phone numbers"], "passwords_exposed": true}]},
  "footprint": {"total": 6,
                "by_category": [{"category": "news", "label": "News articles", "count": 2}, …],
                "by_confidence": {"possible": 6},
                "note": "Counts only. Sign in and verify your details to see where, and to request removal. …"},
  "demo_data": true,
  "errors": [],
  "next_step": {"action": "register", "url": "/register?next=/app/footprint",
                "message": "Create a free account to see details, request removal and get alerts."}
}}
```
Nothing is stored. At least one field is required. Sensitive breaches are withheld (`hidden_sensitive`), and the footprint is returned as counts only: no URLs, titles or snippets. A name alone is scored only as `possible`.

### Removal request lifecycle
```http
POST /api/v1/removal-requests            {"finding_id": "…", "request_type": "erasure"}   (Kenyan user, UK-based broker shown)
→ 201 {"data": {"id": "…", "status": "awaiting_approval", "channel": "email"|"manual",
               "recipient": "dpo@…" | null, "organisation": {"name", "domain"}, "contact": {"source_url", "verified_at", "instructions"} | null,
               "subject": "…", "body": "…",
               "legal_basis": {"primary_framework": "KE_DPA", "response_deadline_days": 14,
                               "applicable": [{"code": "KE_DPA", "status": "likely", "article": "s.26(e) and s.40(1)(b)", "scope_reasons": […],
                                               "exemptions_flagged": […], "authority": {…}, "links": […], "last_reviewed": "2026-12-01"}],
                               "not_applicable": [{"code": "CCPA", "reasons": […]}],
                               "disclaimer": "…", "review_status": "engineering_draft_pending_legal_review"},
               "manual_guidance": "…" | null, "events": […]}}
PATCH  /api/v1/removal-requests/{id}    {"subject": "…", "body": "…"}         → status awaiting_approval
POST   /api/v1/removal-requests/{id}/approve {"confirm": true}              → status ready_to_submit
POST   /api/v1/removal-requests/{id}/submit  Idempotency-Key: <uuid>  {}    → status submitted, due_at set
POST   /api/v1/removal-requests/{id}/submit  {"manual_confirmation": true}  (manual channel: "I have sent it")
POST   /api/v1/removal-requests/{id}/status  {"status": "acknowledged", "note": "Reply received"}
```
Request types: `erasure`, `remove_contact_info`, `rectification`, `anonymisation`, `restriction`, `objection`, `deindexing`, `outdated_removal`, `data_broker_opt_out`, `access`.

Statuses (15): `draft`, `awaiting_approval`, `ready_to_submit`, `submitted`, `delivered`, `acknowledged`, `verification_required`, `under_review`, `approved`, `rejected`, `partially_fulfilled`, `removal_verified`, `no_response`, `escalation_required`, `closed`. Allowed transitions are defined in `app/modules/removal/state.py`.

## Contract tests

The backend suite exercises every endpoint group through FastAPI's TestClient against PostgreSQL, including:

- the error envelope;
- authentication and authorisation failures;
- tenant isolation;
- idempotency.

The OpenAPI document is regenerated from code. In CI, a diff against the committed `docs/openapi.json` is backlog item B-29.
