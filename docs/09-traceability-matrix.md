# 09 · Requirements traceability matrix

Results are from runs executed on 2026‑12‑18. **Backend: 117 tests, 0 failures** (pytest with PostgreSQL 16). **Browser E2E: 4 of 4 passed** against the Docker Compose stack (separate Celery worker and beat, SMTP to Mailpit). They also pass against the single-process dev stack.

Test files: `U` = `backend/tests/test_unit_core.py`, `A` = `test_auth_identity.py`, `F` = `test_flows.py`, `FS` = `test_free_sources.py`, `E2E` = `frontend/e2e/journey.spec.ts`.

Status: ✅ implemented and verified by an automated test · 🟡 implemented, partly verified, or a known gap · ⏳ not implemented.

## Business requirements → functional requirements

| BR (01-BRD) | FRs |
|---|---|
| BR-1 Check without registering | FR-QC-1…5 |
| BR-2 Act only after sign-in, with verified identity | FR-QC-6, FR-AUTH-*, FR-ID-4/5, FR-REM-2 |
| BR-3 Discover exposure, incl. news | FR-DISC-*, FR-NEWS-* |
| BR-4 Request Removal on every eligible finding | FR-REM-1…4, FR-DISC-8 |
| BR-5 Explicit approval of exact content | FR-REM-5…7 |
| BR-6 Track; sent ≠ fulfilled | FR-REM-8…11, FR-MON-3 |
| BR-7 Breach alerts with remediation | FR-BR-*, FR-AL-* |
| BR-8 Continuous monitoring and reappearance | FR-MON-* |
| BR-9 Multi-jurisdiction, no over-claiming | FR-LEGAL-* |
| BR-10 Never fabricate | FR-DISC-2 (demo refused in production), FR-REM-3 (verified contacts), FR-LEGAL-3; ADR-0004/0005 |
| BR-11 Paid tiers without weakening privacy | FR-BILL-* |
| BR-12 International (languages, currencies, time zones, phones) | FR-ID-4 (E.164), FR-SET-1; translations pending (B‑23) |
| BR-13 Family profiles with authority | FR-ID-1 |

## Functional requirements → tests

| Req | Summary | Implementation | Test(s) | Status |
|---|---|---|---|---|
| FR-QC-1 | Anonymous check by email/name | `quickcheck/router.py` | F `test_quick_check_works_without_account_and_stores_nothing`, `test_quick_check_requires_some_input`; E2E 1 | ✅ |
| FR-QC-2 | Nothing persisted | same | F `…stores_nothing` (row counts before and after) | ✅ |
| FR-QC-3 | Sensitive hidden; counts only | same | F `test_quick_check_hides_sensitive_breaches_and_details`; E2E 1 | ✅ |
| FR-QC-4 | Rate limit | `core/ratelimit.py` | F `test_quick_check_is_rate_limited` | ✅ |
| FR-QC-5 | k-anonymity password check in browser | `app/password-check/page.tsx` | Manual (no automated test); CSP limits it to `api.pwnedpasswords.com` | 🟡 |
| FR-QC-6 | Acting requires login | `middleware.ts`, `deps.py` | E2E 1 (register link) and 2 (redirect); A `test_unauthenticated_requests_are_rejected` | ✅ |
| FR-AUTH-1 | Register, strong password | `auth/router.py`, `security.py` | A `test_register_*`, `test_duplicate_registration_is_rejected` | ✅ |
| FR-AUTH-2 | Opaque hashed session cookie | `deps.py` | A `test_login_logout_and_session_revocation` | ✅ |
| FR-AUTH-3 | CSRF | `deps.py` | A `test_csrf_required_for_cookie_authenticated_writes` | ✅ |
| FR-AUTH-4 | TOTP MFA | `auth/router.py` | A `test_mfa_enrol_login_and_disable` | ✅ |
| FR-AUTH-5 | Rate limits; no account disclosure | `auth/router.py` | A `test_account_lockout_after_repeated_failures`, `test_login_errors_are_generic` | 🟡 Login is generic; registration still says `email_taken` (B‑13) |
| FR-AUTH-6 | Email verification; logout; logout everywhere; password change revokes sessions | `auth/router.py` | A `test_register_creates_session_profile_and_sends_code`, `test_password_change_revokes_other_sessions`, `test_login_logout_and_session_revocation`; E2E 3 | ✅ |
| FR-AUTH-7 | Deletion: shred now, purge later | `settings/router.py` | F `test_account_deletion_shreds_data_and_purges_after_retention` | ✅ |
| FR-ID-1 | Profiles per plan; authority for others | `identity/router.py` | A `test_free_plan_allows_one_profile`, `test_family_profile_requires_authority` | ✅ |
| FR-ID-2 | Identifier types; CRUD | same | A `test_duplicate_identifier_rejected`, `test_changing_verified_email_requires_reverification` | ✅ |
| FR-ID-3 | Encrypted + HMAC fingerprint | `core/crypto.py` | A `test_identifiers_are_encrypted_at_rest`; U `test_encrypt_*`, `test_fingerprint_*`, `test_key_rotation_*` | ✅ |
| FR-ID-4 | Code verification; E.164 | `identity/verification.py` | A `test_phone_normalised_to_e164_and_invalid_rejected`, `test_phone_verification_flow_with_attempt_limit`, `test_code_locks_after_five_wrong_attempts` | ✅ |
| FR-ID-5 | Only verified identifiers used | `discovery/service.py`, `breach/service.py` | F `test_unverified_email_is_not_used_for_discovery`, `test_unverified_email_is_not_monitored` | ✅ |
| FR-ID-6 | Never logged | `core/logging.py` | A `test_secrets_never_appear_in_logs`; U `test_redaction_*`, `test_json_formatter_redacts_*` | ✅ |
| FR-DISC-1 | Query planning | `discovery/service.py` | F `test_scan_creates_scored_findings` | ✅ |
| FR-DISC-2 | Pluggable providers; demo refused in production | `providers/registry.py` | F `test_demo_provider_refused_in_production`, `test_provider_failure_marks_scan_partial_or_failed`; U `test_production_refuses_*` | ✅ |
| FR-DISC-3 | Normalisation and classification | `discovery/analysis.py` | U `test_canonical_url_*`, `test_registrable_domain_*`, `test_classification` | ✅ |
| FR-DISC-4 | Multi-attribute confidence; name-only capped | same | U `test_name_only_match_is_capped_as_possible`, `test_multi_attribute_match_is_strong`, `test_unrelated_page_does_not_match` | ✅ |
| FR-DISC-5 | Dedupe | unique `(profile_id, url_fp)` | F `test_rescan_deduplicates_findings` | ✅ |
| FR-DISC-6 | Confirm/reject | `discovery/router.py` | F `test_false_match_can_be_rejected_and_is_excluded` | ✅ |
| FR-DISC-7 | Filter/sort/page/search | same | F `test_findings_filtering_sorting_and_pagination` | ✅ |
| FR-DISC-8 | Eligibility and recommendation | `analysis.assess_eligibility` | U `test_eligibility_by_category` | ✅ |
| FR-NEWS-1…4 | News mentions, assessments, restricted actions | `news/service.py` | F `test_news_mentions_offer_appropriate_actions`; U `test_journalism_downgrades_erasure` | ✅ |
| FR-REM-1 | Request Removal button | `request-removal.tsx` | E2E 3 | ✅ |
| FR-REM-2 | Confirmed finding + verified email | `removal/service.py` | F `test_unconfirmed_finding_and_unverified_email_block_requests` | ✅ |
| FR-REM-3 | Verified contacts only, else manual | same | F `test_no_verified_contact_means_manual_submission`, `test_contacts_require_reviewer_role_and_source` | ✅ |
| FR-REM-4 | Legal assessment and template choice | `legal/*` | F `test_full_removal_flow_…` (Kenya DPA in body); E2E 3 | ✅ |
| FR-REM-5 | Edit draft | `removal/service.py` | F `test_editing_after_approval_requires_reapproval` | ✅ |
| FR-REM-6 | Explicit approval and hash | same | F `test_approval_needs_explicit_confirmation`; E2E 3 (checkbox gate) | ✅ |
| FR-REM-7 | Approved and idempotent submission; no duplicates | same + partial unique index | F `test_submission_is_idempotent`, `test_duplicate_open_request_prevented`; U `test_state_machine_rejects_skipping_approval` | ✅ |
| FR-REM-8 | Evidence; failures recorded | same | F `test_failed_email_submission_is_recorded_and_retryable` | ✅ |
| FR-REM-9 | 15 statuses, valid transitions | `removal/state.py` | F `test_invalid_status_transition_rejected` | ✅ |
| FR-REM-10 | Deadline → no_response; follow-up | `monitoring/service.py` | F `test_deadline_sweep_and_follow_up` | ✅ |
| FR-REM-11 | Full history | `removal_request_events` | F `test_full_removal_flow_…` | ✅ |
| FR-LEGAL-1 | Registry | `legal/registry.py` | U legal tests; `GET /legal/frameworks` | ✅ (content needs counsel review, B‑18) |
| FR-LEGAL-2 | Scope assessment | `legal/engine.py` | U `test_gdpr_*`, `test_ccpa_*`, `test_kenya_*`, `test_canada_*`, `test_australia_*` | ✅ |
| FR-LEGAL-3 | Never over-assert | same | U `test_australia_has_no_general_erasure_right`, `test_no_applicable_law_falls_back_to_generic` | ✅ |
| FR-LEGAL-4 | Disclaimer | same | F full flow (response contains disclaimer) | ✅ |
| FR-LEGAL-5 | Templates as data, versioned | `legal/templates.py` | U `test_reseeding_publishes_changed_template_wording`; full flow renders one and checks no internal guidance leaks into the letter | ✅ |
| FR-BR-1 | Breach adapters (XposedOrNot free, HIBP optional) | `providers/breach/xposedornot.py`, `hibp.py` | FS parsing, sensitive flag, cache, 429, daily budget; live XposedOrNot call from the Render image | ✅ XposedOrNot / 🟡 HIBP (no key) |
| FR-BR-2 | Breach events and findings | `breach/service.py` | F `test_breach_check_creates_findings_and_alerts_once`, `test_clean_email_has_no_breaches` | ✅ |
| FR-BR-3 | No plaintext passwords | design | No password field exists in the schema; A `test_secrets_never_appear_in_logs` | ✅ |
| FR-BR-4 | Scheduled; exactly-once alerts | `monitoring/service.py` | F `test_breach_check_creates_findings_and_alerts_once`, `test_scheduled_run_is_recorded` | ✅ |
| FR-AL-1…3 | Severity, remediation, acknowledge | `alerts/*` | F `test_alert_acknowledge_and_remediation`; E2E 4 | ✅ |
| FR-AL-4 | In-app + email | `alerts/service.py` | F `test_breach_alerts_emailed_when_enabled` | ✅ |
| FR-MON-1 | Schedules within plan limits | `monitoring/*` | F `test_monitoring_schedule_respects_plan_minimum`, `test_scheduled_run_is_recorded` | ✅ |
| FR-MON-2 | Re-check: status, hash, modified | same | F `test_recheck_marks_changed_content_as_modified`, `test_ssrf_guard_blocks_internal_addresses` | ✅ |
| FR-MON-3 | Gone → removal verified | same | F `test_full_removal_flow_…`; E2E 3 | ✅ (demo domains simulated; real URLs fetched) |
| FR-MON-4 | Reappearance | `detect_reappearance` | F `test_reappearance_creates_new_linked_finding_and_alert` | ✅ |
| FR-DASH-1 | Overview metrics | `dashboard_router.py` | F `test_dashboard_overview`; E2E 3 | ✅ |
| FR-DASH-2 | 11 pages | `src/app/app/*` | `next build` (all routes compile); E2E covers overview, footprint, requests, monitoring, alerts and breaches | 🟡 Not every page has an E2E test |
| FR-SET-1 | Preferences | `settings/router.py` | Exercised by the UI; no dedicated test | 🟡 |
| FR-SET-2 | Export | same | F `test_export_contains_decrypted_user_data` | ✅ |
| FR-BILL-1 | Plans and entitlements enforced | `billing/service.py` | A `test_free_plan_allows_one_profile`; F `test_free_plan_request_quota`, `test_monitoring_schedule_respects_plan_minimum` | ✅ |
| FR-BILL-2 | No card data; real payments | `billing/*` | Payment provider not implemented (B‑10) | ⏳ |

## Non-functional requirements

| NFR | Evidence | Status |
|---|---|---|
| NFR-SEC-1 Encryption | crypto unit tests; at-rest test; TLS is a deployment concern (hosting guide) | ✅ app / 🟡 infra |
| NFR-SEC-2 Isolation | A `test_user_cannot_access_another_users_data` | ✅ |
| NFR-SEC-3 AppSec | CSRF, headers, SSRF, lockout tests; bandit clean; F `test_production_app_does_not_serve_interactive_docs` | ✅ (DAST and pen test pending: B‑28, B‑32) |
| NFR-SEC-4 Logging | redaction tests | ✅ |
| NFR-SEC-5 Supply chain | pip-audit clean; npm audit in CI | ✅ |
| NFR-PRIV-1 Minimisation | Quick Check tests; verified-only tests | ✅ |
| NFR-PRIV-2 Retention | deletion and purge test | ✅ (audit-log purge: B‑24) |
| NFR-PERF-1 Performance | Not load tested | ⏳ |
| NFR-AV-1 Availability | Health and readiness endpoints; multi-AZ design in the hosting guide | 🟡 |
| NFR-ACC-1 Accessibility | Semantic HTML, labelled inputs, dialog roles (E2E selects by role and label); no axe audit yet | 🟡 |
| NFR-OBS-1 Observability | JSON logs and request IDs; OpenTelemetry pending (B‑25) | 🟡 |
| NFR-MAINT-1 Maintainability | ruff clean; typed TS (`tsc` clean); modular packages; migrations with drift check | ✅ |

## Critical scenarios from the brief (§10)

| Scenario | Test | Result |
|---|---|---|
| User cannot access another user's profile | `test_user_cannot_access_another_users_data` | ✅ pass |
| Unverified identifiers cannot trigger sensitive workflows | `test_unconfirmed_finding_and_unverified_email_block_requests`, `test_unverified_email_is_not_used_for_discovery`, `test_unverified_email_is_not_monitored` | ✅ pass |
| Duplicate discoveries handled | `test_rescan_deduplicates_findings` | ✅ pass |
| False matches can be rejected | `test_false_match_can_be_rejected_and_is_excluded` | ✅ pass |
| Removal requests require explicit approval | `test_approval_needs_explicit_confirmation`, `test_state_machine_rejects_skipping_approval`, E2E 3 | ✅ pass |
| Failed email submissions are recorded | `test_failed_email_submission_is_recorded_and_retryable` | ✅ pass |
| Duplicate submissions prevented | `test_submission_is_idempotent`, `test_duplicate_open_request_prevented` | ✅ pass |
| Breach alerts generated correctly | `test_breach_check_creates_findings_and_alerts_once`, E2E 4 | ✅ pass |
| Passwords never appear in logs | `test_secrets_never_appear_in_logs` | ✅ pass |
| Deleted user information follows retention | `test_account_deletion_shreds_data_and_purges_after_retention` | ✅ pass |
| Reappearing information triggers a new finding | `test_reappearance_creates_new_linked_finding_and_alert` | ✅ pass |
