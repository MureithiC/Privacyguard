# 11 · Operational runbook

For the on-call engineer and the operations, privacy and legal staff who run PrivacyGuard day to day. Commands assume an ECS exec shell into an **api** task (same image as the worker), or a local shell with production secrets. Do not paste identifier values into tickets or chat; use IDs.

## 1. Service map and health

| Check | How | Healthy |
|---|---|---|
| API liveness | `GET /healthz` | `{"status":"ok"}` |
| API readiness | `GET /readyz` | `{"status":"ready"}` (DB and Redis reachable) |
| Providers in use | `GET /api/v1/meta` | `search_providers` / `breach_providers` do **not** include `demo` |
| Worker | `celery -A app.worker.celery_app:celery inspect ping` | every worker replies `pong` |
| Beat | ECS service `beat` desired = running = **1** | Logs show `dispatch-due-monitoring` every 5 min |
| Queue depth | `redis-cli -u $REDIS_URL llen celery` | < 100 sustained |

Logs are JSON with `request_id`. Find one request by its `X-Request-ID`: CloudWatch Logs Insights `fields @timestamp, level, message | filter request_id = "<id>"`.

## 2. Scheduled jobs (Celery beat)

| Job | Interval | What it does | If it fails |
|---|---|---|---|
| `monitoring.dispatch_due` | 5 min | Runs due schedules: rescans, breach checks, URL re-checks | Schedules catch up on the next run. Check worker logs for provider errors. |
| `removal.sweep_deadlines` | hourly | Overdue submitted requests → `no_response` + alert | Safe to re-run; idempotent |
| `account.purge` | daily | Hard-deletes accounts past `purge_after` | Safe to re-run. Investigate if it fails twice in a row (retention commitment). |
| `auth.expire_sessions` | daily | Deletes expired sessions | Safe to re-run |

Run a job by hand from a worker shell: `celery -A app.worker.celery_app:celery call account.purge` (or another task name above).

## 3. Common incidents

### 3.1 Scans failing or `partial`
1. `GET /api/v1/meta` shows which providers are configured; worker logs show `provider_auth` or `provider_rate_limited`.
2. `provider_auth`: the API key has expired or been revoked. Rotate it in Secrets Manager and force a new ECS deployment.
3. `provider_rate_limited`: lower the scan concurrency or upgrade the provider plan. Users see "partial" with a retry hint, so nothing is lost.

### 3.2 HIBP 401 or 429
* 401: key invalid → rotate. 429: the adapter retries once and the schedule retries later. If the 429s persist, lower `HIBP_RATE_PER_MINUTE` to your subscription's rate.

### 3.3 Removal emails failing (`submission_failed` events)
1. The SES console shows the sending quota, the reputation dashboard and suppression-list hits.
2. Requests stay `ready_to_submit`, and users can retry; nothing was marked as sent.
3. Hard bounce for a registry contact: **deactivate the contact** (`POST /api/v1/admin/contacts/{id}/deactivate`) and open a re-verification task (§5). New requests to that organisation then fall back to the manual channel automatically.

### 3.4 Spike in failed logins or Quick Check traffic
* WAF dashboard: tighten the rate-based rule, and enable a challenge on `/api/v1/quick-check`.
* Per-account lockouts are automatic. To sign a targeted user out everywhere (psql):
  `DELETE FROM sessions WHERE user_id = '<user id>';`

### 3.5 Suspected platform misuse (profiling someone else)
* Signals: profiles with an authority basis being created repeatedly; many profiles with unrelated names; user reports from organisations.
* Action: suspend the account. Until a proper suspension flag exists (backlog B‑47), run `UPDATE users SET locked_until = '9999-01-01' WHERE id = '<id>'; DELETE FROM sessions WHERE user_id = '<id>';`. Keep the evidence and escalate to the DPO. Organisations that received requests may need to be told the request was not authorised.

## 4. Key management

### Rotate the data encryption key (yearly, or after suspected exposure)
1. Generate a new 32-byte key. Set `DATA_ENCRYPTION_KEYS=k2:<new>,k1:<old>` (new first) and deploy. New writes use `k2`, and reads accept both.
2. Re-encrypt old rows in batches with a maintenance script that iterates the `*_enc` columns and calls `FieldCipher.needs_rotation()`, then `decrypt` / `encrypt` (backlog: package it as `python -m app.maintenance.rotate`).
3. When no ciphertexts start with `v1:k1:`, remove `k1` from the variable and destroy it.

### Fingerprint key
Long-lived. Rotating it requires recomputing every `*_fp` column (a dual-key lookup window). Only do it after a compromise, and plan it as a maintenance window.

### Compromised secret
Rotate the secret. For `SECRET_KEY`, all outstanding verification codes become invalid, which is acceptable. For session theft, delete all rows from `sessions` to sign everyone out.

## 5. Contact registry (ADR-0005)

The registry decides where requests are emailed, so its integrity is safety-critical.

**Adding or verifying a contact (reviewer role):**
1. Find the organisation's **official** privacy notice or DSAR page on its own domain, or in an official regulator register.
2. `POST /api/v1/admin/organisations` (domain, legal name, country, category, journalistic flag, CCPA-business flag, markets targeted).
3. `POST /api/v1/admin/organisations/{id}/contacts` with the channel (`email`, `portal`, `form`, `postal`), the value, and the **source_url** where you found it, plus any instructions (for example "requires account login").
4. A **second reviewer** opens the source URL and confirms. Until B‑22 is built, record this in the ticket. Then `POST /api/v1/admin/contacts/{id}/verify`.
5. Never add guessed addresses (`privacy@domain`) unless the source page lists that exact address.

**Re-verification:** every 6 months per contact, and immediately after a hard bounce or an organisation saying "wrong address".

## 6. Legal registry maintenance (ADR-0006)

* Owner: Legal or DPO. Review **quarterly**, and whenever a monitored law changes (subscribe to EDPB, ICO, ODPC, CPPA, ANPD, OPC and OAIC updates).
* Edit `backend/app/modules/legal/registry.py` (frameworks, rights, deadlines, exemptions, links) and `templates.py`. Bump `last_reviewed`. Change `REVIEW_STATUS` only after counsel sign-off.
* Run `pytest tests/test_unit_core.py -k "gdpr or ccpa or kenya or canada or australia or generic or journalism"`, then deploy and run `python -m app.seed` (it upserts templates).
* **Open item:** Kenya DPA deadline (currently 14 days) and statute links are flagged "confirm with counsel".

## 7. User data rights (for our own users)

| Request | Action |
|---|---|
| Access / portability | The user uses Settings → Download my data (`/settings/export`). Support can trigger the same export for the user ID. |
| Erasure | Settings → Delete account (shreds now, purges after 30 days). For an urgent purge, set `purge_after = now()` for that user ID, then run the `account.purge` task. |
| Rectification | The user edits identifiers in My Identity. |

## 8. Personal data breach (incident response)

1. **Triage (≤ 1 h):** severity S1 (confirmed exfiltration of identifiers or keys) to S4 (no personal data). Open an incident channel and assign an incident lead and a scribe.
2. **Contain:** revoke sessions (`DELETE FROM sessions`), rotate the affected keys and secrets (§4), disable affected providers or sending (`EMAIL_BACKEND` → stop the worker), and take WAF actions.
3. **Assess:** which tables and fields, encrypted or not, how many users and which countries (`users.country`).
4. **Notify:** the DPO decides. GDPR and UK GDPR: the supervisory authority **within 72 h** if there is risk; users without undue delay if there is high risk. Kenya: ODPC **within 72 h**; data subjects as required by s.43. Other markets as their laws require.
5. **Recover and review:** blameless post-mortem within 5 working days; update the threat model and DPIA.

## 9. Backups and restore

* RDS automated backups with point-in-time restore (14–35 days); daily snapshots copied to the DR region.
* **Quarterly restore drill:** restore to a new instance, point a staging api task at it, check `/readyz` and a sample decrypt (needs the same `DATA_ENCRYPTION_KEYS`; keys are backed up in Secrets Manager with replication), then record the time to restore.
* Redis holds no data that needs restoring (rate limits and queue). After a Redis loss, in-flight tasks are retried by the schedules.

## 10. Deploys and rollback

* Normal deploys go through CI (see the hosting guide §2). Migrations run first and must be backward-compatible with the previous app version (expand, then contract).
* Rollback: `aws ecs update-service --task-definition <previous revision>` for api, worker, beat and web. Roll back a migration only if it was destructive. Prefer a forward fix.
