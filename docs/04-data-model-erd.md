# 04 · Data model and ERD

Status: implemented. Source of truth: `backend/app/db/models.py`; schema migration `backend/alembic/versions/9c6830a83e7d_initial_schema.py`.
`alembic check` reports no drift between the models and the migration.

The diagram below is **generated from the SQLAlchemy metadata**, not drawn by hand. Columns marked `"encrypted"` hold AES‑256‑GCM ciphertext; columns marked `"HMAC"` hold keyed HMAC‑SHA256 fingerprints used for lookups and uniqueness without decrypting.

To regenerate it, run `python scripts/gen_erd.py` from `backend/`.

## Entity overview

| Area | Tables |
|---|---|
| Accounts | `users`, `sessions`, `consent_records`, `audit_logs` |
| Identity | `identity_profiles`, `personal_identifiers`, `identifier_verifications` |
| Discovery | `discovery_providers`, `scan_jobs`, `exposure_findings`, `exposure_evidence`, `news_mentions`, `monitored_sources` |
| Organisations and law | `organisations`, `privacy_contacts`, `jurisdiction_rules`, `legal_request_templates` |
| Removal | `removal_requests`, `removal_request_events` |
| Breach and alerts | `breach_events`, `breach_findings`, `security_alerts`, `remediation_actions`, `notifications` |
| Monitoring | `monitoring_schedules` |
| Commercial | `subscription_plans`, `payments` |

These are the 25 entities the brief asked for, plus `sessions` (server-side session store) and `identifier_verifications` split out from verification.

## Key constraints (integrity rules that the database itself enforces)

| Constraint | Purpose |
|---|---|
| `users.email_fp` unique | One account per email, looked up by HMAC (the email itself is encrypted). |
| `personal_identifiers (profile_id, value_fp)` unique | No duplicate identifiers per profile. |
| `exposure_findings (profile_id, url_fp)` unique | Duplicate discoveries are merged, never stored twice. |
| `exposure_findings.exposure_fp` index + `reappearance_of_id` | Same exposure published at a new URL is linked to the original (reappearance detection). |
| `removal_requests` partial unique `uq_open_request_per_finding_type` (status not in closed / rejected / removal_verified) | Duplicate open requests are impossible even under race conditions. |
| `removal_requests.submission_idempotency_key` unique | A retried "Send" cannot send twice. |
| `privacy_contacts` check: `verified_at IS NULL OR source_url IS NOT NULL` | A contact cannot be marked verified without an official source. |
| `breach_events (provider, provider_ref)` unique; `breach_findings (identifier_id, breach_event_id)` unique | Breach monitoring is idempotent. |
| `security_alerts (user_id, dedupe_key)` unique | The same breach never alerts twice. |
| `monitoring_schedules (profile_id, kind)` unique | One schedule per kind per profile. |

## Tenant isolation

Every user-owned row carries `user_id` (directly or via `profile_id → identity_profiles.user_id`). Every query in the service layer filters by the caller's `user_id`. A request for another user's resource returns **404**, not 403, so it does not reveal that the resource exists. This is tested by `test_user_cannot_access_another_users_data`.

Row-level security in Postgres is a planned defence-in-depth item (backlog B-31).

## Encryption and fingerprints

| Data | Storage |
|---|---|
| Account email, identifier values, full names, evidence snippets, request bodies and recipients, MFA secret, notes | `*_enc`: AES‑256‑GCM, format `v1:<key_id>:<base64(nonce‖ciphertext)>`, associated data = `table:column:owner_id`. A ciphertext copied into another row or user fails to decrypt. |
| Searchable identifiers | `*_fp`: HMAC‑SHA256 over the normalised value with a separate `FINGERPRINT_KEY`. |
| Passwords | Argon2id (t=3, m=64 MiB, p=4) in `users.password_hash`. |
| Session tokens, verification codes | SHA‑256 / HMAC hashes only; the raw token exists only in the user's cookie or message. |
| Client IPs (rate limiting, audit) | HMAC only, never the raw IP. |
| Breached passwords | **Never stored.** Pwned Passwords checks run in the browser with k‑anonymity. |

Key rotation: `DATA_ENCRYPTION_KEYS="k2:new,k1:old"`. New writes use `k2` and reads accept both. `FieldCipher.needs_rotation()` identifies rows still on old keys; see the runbook.

## Retention and deletion

| Data | Retention |
|---|---|
| Account, after the user deletes it | Identifier ciphertexts are shredded immediately and the account is soft-deleted (`deleted_at`, `purge_after = +30 days`). After that `purge_deleted_accounts` hard-deletes with cascade. |
| Identity profile deleted | Identifiers are shredded immediately; findings and requests cascade. |
| Removal requests, events and consent records | Kept for the account's lifetime as evidence of what was sent with the user's approval. Deleted with the account. |
| Quick Check (anonymous) | Nothing persisted except an HMAC'd rate-limit counter in Redis (1 hour TTL). |
| Sessions | Expire after 14 days (sliding); revoked on logout, password change and "sign out everywhere". |
| Verification codes | 15 minutes, 5 attempts. |
| Audit logs | 1 year recommended (contains no identifier values). Purge job: backlog B-24. |
| Identity documents | Not collected in the MVP. If added, use a separate restricted bucket with 30‑day expiry (ADR‑0003). |

## Generated ERD

```mermaid
erDiagram
  audit_logs {
    uuid actor_user_id
    string action
    string target_type
    string target_id
    string ip_hmac
    string request_id
    json meta
    datetime created_at
    uuid id PK
  }
  breach_events {
    string provider_code
    string provider_ref
    string title
    string domain
    date breach_date
    datetime added_date
    integer pwn_count
    json data_classes
    text description
    boolean is_verified
    boolean is_sensitive
    boolean is_demo
    uuid id PK
    datetime created_at
    datetime updated_at
  }
  breach_findings {
    uuid owner_id FK
    uuid profile_id FK
    uuid identifier_id FK
    uuid breach_event_id FK
    enum severity
    datetime first_detected_at
    datetime resolved_at
    uuid id PK
    datetime created_at
    datetime updated_at
  }
  consent_records {
    uuid user_id FK
    uuid profile_id FK
    enum purpose
    boolean granted
    string document_version
    string evidence_hash
    datetime created_at
    uuid id PK
  }
  discovery_providers {
    string code UK
    string name
    string kind
    boolean enabled
    boolean is_demo
    string terms_url
    integer rate_limit_per_minute
    json config
    uuid id PK
    datetime created_at
    datetime updated_at
  }
  exposure_evidence {
    uuid finding_id FK
    uuid owner_id FK
    string kind
    datetime captured_at
    integer http_status
    string content_hash
    text snippet_enc  "encrypted"
    string object_key
    json meta
    uuid id PK
  }
  exposure_findings {
    uuid owner_id FK
    uuid profile_id FK
    uuid scan_job_id FK
    uuid organisation_id FK
    string provider_code
    enum kind
    text source_url
    string url_fp  "HMAC"
    string domain
    string site_name
    text title
    text description
    enum category
    json exposed_types
    json matched_identifier_ids
    string exposure_fp  "HMAC"
    float confidence
    string confidence_band
    json match_reasons
    enum status
    json eligibility
    string recommended_action
    boolean is_demo
    uuid reappearance_of_id FK
    datetime first_seen_at
    datetime last_seen_at
    datetime last_verified_at
    string content_hash
    integer http_status
    text user_note
    uuid id PK
    datetime created_at
    datetime updated_at
  }
  identifier_verifications {
    uuid identifier_id FK
    uuid user_id FK
    string purpose
    string channel
    string code_hash
    integer attempts
    datetime created_at
    datetime expires_at
    datetime consumed_at
    uuid id PK
  }
  identity_profiles {
    uuid owner_id FK
    string label
    string relationship_to_owner
    string authority_basis
    string country
    string region
    boolean is_primary
    uuid id PK
    datetime created_at
    datetime updated_at
    datetime deleted_at
  }
  jurisdiction_rules {
    string framework_code
    integer version
    string jurisdiction
    string legislation
    json definition
    date last_reviewed
    string reviewed_by
    boolean active
    uuid id PK
    datetime created_at
    datetime updated_at
  }
  legal_request_templates {
    string framework_code
    enum request_type
    string locale
    integer version
    text subject_template
    text body_template
    date last_reviewed
    boolean active
    uuid id PK
    datetime created_at
    datetime updated_at
  }
  monitored_sources {
    uuid finding_id FK
    uuid owner_id FK
    text url
    datetime last_checked_at
    integer last_status
    string last_content_hash
    boolean identifiers_present
    integer consecutive_gone
    datetime next_check_at
    uuid id PK
    datetime created_at
    datetime updated_at
  }
  monitoring_schedules {
    uuid owner_id FK
    uuid profile_id FK
    enum kind
    integer interval_hours
    boolean enabled
    datetime next_run_at
    datetime last_run_at
    json last_result
    uuid id PK
    datetime created_at
    datetime updated_at
  }
  news_mentions {
    uuid finding_id FK
    uuid owner_id FK
    string publisher
    string author
    datetime published_at
    text context_snippet
    string assessment
    string assessment_source
    json available_actions
    uuid id PK
    datetime created_at
    datetime updated_at
  }
  notifications {
    uuid owner_id FK
    string channel
    string title
    text body
    string link
    datetime created_at
    datetime sent_at
    datetime read_at
    string error
    uuid id PK
  }
  organisations {
    string name
    string primary_domain UK
    json other_domains
    string country
    string region
    enum category
    json targets_markets
    boolean is_ccpa_business
    boolean is_journalistic
    boolean is_demo
    text notes
    uuid id PK
    datetime created_at
    datetime updated_at
  }
  payments {
    uuid user_id FK
    string plan_code FK
    string provider
    string provider_ref
    integer amount_minor
    string currency
    string status
    datetime period_start
    datetime period_end
    uuid id PK
    datetime created_at
    datetime updated_at
  }
  personal_identifiers {
    uuid profile_id FK
    uuid owner_id FK
    enum type
    text value_enc  "encrypted"
    string value_fp  "HMAC"
    string display_hint
    string label
    enum verification_status
    datetime verified_at
    boolean use_for_discovery
    boolean use_for_monitoring
    uuid id PK
    datetime created_at
    datetime updated_at
    datetime deleted_at
  }
  privacy_contacts {
    uuid organisation_id FK
    enum channel
    string value
    string purpose
    string source_url
    datetime verified_at
    uuid verified_by FK
    text instructions
    boolean active
    uuid id PK
    datetime created_at
    datetime updated_at
  }
  remediation_actions {
    uuid alert_id FK
    uuid owner_id FK
    string code
    string title
    integer position
    datetime completed_at
    uuid id PK
    datetime created_at
    datetime updated_at
  }
  removal_request_events {
    uuid request_id FK
    uuid owner_id FK
    string event_type
    string from_status
    string to_status
    string actor
    text note
    json data
    datetime created_at
    uuid id PK
  }
  removal_requests {
    uuid owner_id FK
    uuid profile_id FK
    uuid finding_id FK
    uuid organisation_id FK
    uuid contact_id FK
    uuid template_id FK
    enum request_type
    enum channel
    enum status
    string recipient
    text subject_enc  "encrypted"
    text body_enc  "encrypted"
    json legal_basis
    json framework_codes
    string approval_hash
    datetime approved_at
    datetime submitted_at
    string submission_idempotency_key UK
    json submission_evidence
    datetime due_at
    integer follow_up_count
    datetime resolved_at
    uuid id PK
    datetime created_at
    datetime updated_at
  }
  scan_jobs {
    uuid owner_id FK
    uuid profile_id FK
    string trigger
    enum status
    json scope
    integer queries_planned
    integer results_seen
    integer findings_new
    integer findings_updated
    json provider_errors
    datetime started_at
    datetime finished_at
    uuid id PK
    datetime created_at
    datetime updated_at
  }
  security_alerts {
    uuid owner_id FK
    uuid profile_id FK
    enum type
    enum severity
    string title
    text message
    enum status
    string dedupe_key
    json related
    datetime acknowledged_at
    uuid id PK
    datetime created_at
    datetime updated_at
  }
  sessions {
    uuid user_id FK
    string token_hash UK
    string csrf_token
    datetime created_at
    datetime last_seen_at
    datetime expires_at
    datetime revoked_at
    string user_agent
    string ip_hmac
    uuid id PK
  }
  subscription_plans {
    string code PK
    string name
    json prices
    json entitlements
    integer position
    boolean active
  }
  users {
    text email_enc  "encrypted"
    string email_fp UK "HMAC"
    datetime email_verified_at
    string password_hash
    string display_name
    string role
    string country
    string region
    string locale
    string timezone
    text mfa_secret_enc  "encrypted"
    boolean mfa_enabled
    json notification_prefs
    string plan_code FK
    integer failed_logins
    datetime locked_until
    datetime purge_after
    uuid id PK
    datetime created_at
    datetime updated_at
    datetime deleted_at
  }
  breach_events ||--o{ breach_findings : "breach_event_id"
  exposure_findings ||--o{ exposure_evidence : "finding_id"
  exposure_findings ||--o{ exposure_findings : "reappearance_of_id"
  exposure_findings ||--o{ monitored_sources : "finding_id"
  exposure_findings ||--o{ news_mentions : "finding_id"
  exposure_findings ||--o{ removal_requests : "finding_id"
  identity_profiles ||--o{ breach_findings : "profile_id"
  identity_profiles ||--o{ consent_records : "profile_id"
  identity_profiles ||--o{ exposure_findings : "profile_id"
  identity_profiles ||--o{ monitoring_schedules : "profile_id"
  identity_profiles ||--o{ personal_identifiers : "profile_id"
  identity_profiles ||--o{ removal_requests : "profile_id"
  identity_profiles ||--o{ scan_jobs : "profile_id"
  identity_profiles ||--o{ security_alerts : "profile_id"
  legal_request_templates ||--o{ removal_requests : "template_id"
  organisations ||--o{ exposure_findings : "organisation_id"
  organisations ||--o{ privacy_contacts : "organisation_id"
  organisations ||--o{ removal_requests : "organisation_id"
  personal_identifiers ||--o{ breach_findings : "identifier_id"
  personal_identifiers ||--o{ identifier_verifications : "identifier_id"
  privacy_contacts ||--o{ removal_requests : "contact_id"
  removal_requests ||--o{ removal_request_events : "request_id"
  scan_jobs ||--o{ exposure_findings : "scan_job_id"
  security_alerts ||--o{ remediation_actions : "alert_id"
  subscription_plans ||--o{ payments : "plan_code"
  subscription_plans ||--o{ users : "plan_code"
  users ||--o{ breach_findings : "owner_id"
  users ||--o{ consent_records : "user_id"
  users ||--o{ exposure_evidence : "owner_id"
  users ||--o{ exposure_findings : "owner_id"
  users ||--o{ identifier_verifications : "user_id"
  users ||--o{ identity_profiles : "owner_id"
  users ||--o{ monitored_sources : "owner_id"
  users ||--o{ monitoring_schedules : "owner_id"
  users ||--o{ news_mentions : "owner_id"
  users ||--o{ notifications : "owner_id"
  users ||--o{ payments : "user_id"
  users ||--o{ personal_identifiers : "owner_id"
  users ||--o{ privacy_contacts : "verified_by"
  users ||--o{ remediation_actions : "owner_id"
  users ||--o{ removal_request_events : "owner_id"
  users ||--o{ removal_requests : "owner_id"
  users ||--o{ scan_jobs : "owner_id"
  users ||--o{ security_alerts : "owner_id"
  users ||--o{ sessions : "user_id"
```
