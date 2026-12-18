# 03 — Solution Design and System Architecture

Version 1.0 · 2026-12-18

## 1. Architecture at a glance

PrivacyGuard is a **modular monolith**: one deployable FastAPI service and one Celery worker image built from the same code base, plus a Next.js web front end. Each business domain is its own Python package with a service layer, and every external system is reached through an adapter interface. The monolith can be split along these package lines later without rewriting business logic (ADR-0001).

### 1.1 System context (C4 level 1)

```mermaid
flowchart TB
  visitor([Visitor<br/>no account])
  user([Registered user])
  admin([Reviewer / admin])
  subgraph PG[PrivacyGuard]
    web[Web app<br/>Next.js]
    api[API<br/>FastAPI]
    worker[Workers<br/>Celery + beat]
  end
  hibp[(Have I Been Pwned<br/>API v3)]
  ppw[(Pwned Passwords<br/>range API)]
  search[(Search providers<br/>Brave web + news)]
  mail[(Email: SES / SMTP)]
  sms[(SMS provider)]
  llm[(LLM API<br/>optional)]
  orgs([Website owners,<br/>publishers, data brokers])
  visitor --> web
  user --> web
  admin --> web
  web --> api
  web -. k-anonymity prefix only .-> ppw
  api --> worker
  worker --> hibp
  worker --> search
  api --> hibp
  worker --> mail --> orgs
  api --> sms
  worker --> llm
  orgs -. replies .-> user
```

### 1.2 Containers (C4 level 2)

```mermaid
flowchart LR
  subgraph Client
    B[Browser]
  end
  subgraph Edge
    CDN[CDN / WAF<br/>TLS termination]
  end
  subgraph App
    FE[Next.js web<br/>SSR + static]
    API[FastAPI API<br/>/api/v1]
    W[Celery workers]
    BEAT[Celery beat<br/>scheduler]
  end
  subgraph Data
    PG[(PostgreSQL 16<br/>encrypted at rest)]
    R[(Redis<br/>queue + rate limits)]
    S3[(Object storage<br/>evidence, SSE-KMS)]
    KMS[[KMS / Secrets Manager]]
  end
  B --> CDN --> FE
  CDN -->|/api/*| API
  API --> PG
  API --> R
  W --> PG
  W --> R
  BEAT --> R
  W --> S3
  API -. keys at boot .-> KMS
  W -. keys at boot .-> KMS
```

The web app proxies `/api/*` to the API so browser cookies stay first-party. This keeps SameSite cookies and CSRF protection simple.

### 1.3 Components (C4 level 3: API)

```mermaid
flowchart TB
  subgraph api[app/]
    direction TB
    core[core/<br/>config · crypto · security · logging<br/>errors · rate limit · deps]
    subgraph domains[modules/]
      qc[quickcheck]
      auth[auth]
      identity[identity]
      discovery[discovery]
      news[news]
      removal[removal]
      legal[legal]
      breach[breach]
      alerts[alerts]
      monitoring[monitoring]
      notif[notifications]
      billing[billing]
      audit[audit]
      ai[ai]
    end
    providers[providers/<br/>search · breach · email · sms · llm]
    db[db/ models · session]
    tasks[worker/ Celery tasks]
  end
  qc --> breach & discovery
  removal --> legal & discovery & notif & ai
  discovery --> providers & ai
  breach --> providers & alerts
  monitoring --> discovery & breach & removal & alerts
  domains --> core & db
  tasks --> monitoring & discovery & breach & removal
```

Rules:

* Routers only parse requests and call a service; services own transactions and business rules; providers own I/O with outside systems.
* Services never import a concrete provider. They receive one from the provider registry, which reads configuration (dependency injection).
* Legal decisions, permission checks and submission authorisation are **deterministic code**. The AI module may only suggest (ADR-0006).

## 2. Key flows

### 2.1 Anonymous Quick Check → sign in → act

```mermaid
sequenceDiagram
  actor V as Visitor
  participant W as Web
  participant A as API
  participant H as HIBP
  participant S as Search provider
  V->>W: email + name
  W->>A: POST /api/v1/quick-check
  A->>A: rate limit (HMAC(IP)), validate
  par
    A->>H: breachedaccount (truncate=false)
    A->>S: name / username queries
  end
  A->>A: drop sensitive breaches, aggregate findings by category
  A-->>W: {breaches[], footprint: {category: count}} (nothing stored)
  V->>W: "Request removal"
  W->>V: redirect /register?next=/app/footprint
  V->>W: register, verify email
  W->>A: POST /scans (verified identifiers)
```

### 2.2 Request Removal

```mermaid
sequenceDiagram
  actor U as User
  participant A as API
  participant L as Legal engine
  participant C as Contact registry
  participant M as Mail adapter
  U->>A: POST /removal-requests {finding_id, type}
  A->>A: finding confirmed? profile has verified email? quota?
  A->>C: resolve organisation(domain) → verified contact?
  A->>L: assess(user country, org country, category, type)
  L-->>A: frameworks, rights, deadline, template key
  A->>A: render template (sandboxed) → status = awaiting_approval
  U->>A: PATCH (edit text) → stays/returns to awaiting_approval
  U->>A: POST /approve {confirm: true}
  A->>A: approval_hash = SHA256(recipient|subject|body) → ready_to_submit
  U->>A: POST /submit (Idempotency-Key)
  A->>A: re-hash == approval_hash? channel = email & contact verified?
  A->>M: send
  M-->>A: message-id
  A->>A: evidence + event, status = submitted, due_at = now + deadline
```

### 2.3 Removal request state machine

```mermaid
stateDiagram-v2
  [*] --> draft
  draft --> awaiting_approval
  awaiting_approval --> draft: edited
  awaiting_approval --> ready_to_submit: user approves
  ready_to_submit --> awaiting_approval: edited
  ready_to_submit --> submitted: sent
  submitted --> delivered
  submitted --> acknowledged
  delivered --> acknowledged
  submitted --> no_response: deadline passed
  delivered --> no_response
  acknowledged --> verification_required
  acknowledged --> under_review
  verification_required --> under_review
  under_review --> approved
  under_review --> rejected
  under_review --> partially_fulfilled
  acknowledged --> approved
  acknowledged --> rejected
  approved --> removal_verified: URL re-check confirms
  partially_fulfilled --> removal_verified
  no_response --> escalation_required
  rejected --> escalation_required
  escalation_required --> closed
  removal_verified --> closed
  rejected --> closed
  partially_fulfilled --> closed
  approved --> closed
  no_response --> closed
```

Any non-terminal state can move to `closed` when the user withdraws. The authoritative transition table is `app/modules/removal/state.py`.

### 2.4 Continuous monitoring

Celery beat runs `monitoring.dispatch_due` every 5 minutes. It selects `monitoring_schedules` whose `next_run_at` has passed and puts per-profile jobs on the queue:

* `rescan_profile`: runs discovery again; new findings go through reappearance detection.
* `check_breaches`: HIBP for verified emails; new breach findings create alerts once (unique constraint).
* `recheck_urls`: re-fetches finding URLs with a polite user agent (honouring robots.txt), records the status and content hash, and moves requests to `verification_required` when content has gone.
* `sweep_deadlines`: moves overdue requests to `no_response` and proposes a follow-up.

All tasks are idempotent: they use natural keys and unique constraints, so a retried task cannot create duplicate findings or alerts.

## 3. Discovery engine

1. **Query planning** (`discovery/queries.py`): `"Full Name"`, `"Full Name" "City"`, `"Full Name" "Employer"`, `"email@x"`, `"username"`, `"+254 7xx…"` in national and international formats, for each name or alias. Only verified email and phone identifiers are used.
2. **Provider fan-out**: each enabled `SearchProvider` returns `RawResult(url, title, snippet, published_at, publisher, author, kind=web|news)`.
3. **Normalisation**: canonical URL (lower-cased host, no fragment, tracking parameters removed, sorted query) → `url_fingerprint = HMAC(canonical URL)`.
4. **Classification**: a known-domain registry (data brokers, social, news, forums, directories) first, then keyword heuristics, then the optional LLM classifier that may only pick from the category enum.
5. **Exposure detection**: the profile's own identifiers are matched against title and snippet (normalised), plus generic patterns for addresses, phones, emails and birth dates. Values found are stored as **types**, not copied values, along with an `exposure_fingerprint` (HMAC of the sorted matched identifier IDs and the type).
6. **Confidence** (`discovery/scoring.py`): weights are full name 0.30, alias 0.20, email 0.45, phone 0.45, username 0.30, location 0.10, employer 0.15, plus 0.05 for a data-broker category (it holds real profiles), capped at 0.99. **If only names match, the score is capped at 0.40.** Bands: under 0.40 *possible*, 0.40–0.70 *likely*, over 0.70 *strong*.
7. **Deduplication**: unique `(profile_id, url_fingerprint)`. Rediscovery updates `last_seen_at` and the score.
8. **Reappearance**: a new finding whose `exposure_fingerprint` equals that of a finding with a verified removal, but on a different URL, gets `reappearance_of_id`, and a high-severity alert is raised.

## 4. Legal rules engine

Deterministic, data-driven (`legal/registry.py`), versioned through `jurisdiction_rules.version` and `last_reviewed`.

Inputs: `user_country`, `user_region` (for example US-CA, CA-QC), `org_country`, `org_targets_user_market` (a boolean that the user or reviewer supplies), `content_category`, `request_type`, `is_journalism`.

For each framework, the engine checks the **territorial scope rule**:

| Framework | Applies when (simplified) |
|---|---|
| GDPR | User in the EU/EEA **and** (org established in the EU/EEA **or** org targets or monitors people in the EU) |
| UK GDPR | User in the UK **and** (org in the UK **or** targets or monitors people in the UK) |
| Kenya DPA 2019 | User in Kenya **or** org established in Kenya (the Act also covers processing of data subjects in Kenya by controllers outside it) |
| CCPA/CPRA | User is a California resident **and** org is a "business" (meets the thresholds; unknown → "possible") |
| LGPD | User in Brazil **or** processing in Brazil **or** offering goods or services in Brazil |
| PIPEDA / Law 25 | User in Canada and a private-sector org in commercial activity (Québec residents: Law 25 too) |
| Australia Privacy Act | User in Australia and an APP entity (turnover over A$3m, or a data trader); the act gives correction and access rights, **not a general erasure right** |

It then checks the requested **right** (erasure, rectification, objection, restriction, access, de-indexing, opt-out of sale) against the framework's rights list and exemptions. For example, journalistic content under GDPR Article 85 or 17(3)(a) gives "erasure: unlikely; suggest rectification or de-indexing".

The output includes the status (`likely` / `possible` / `not_applicable`), the article citations, the statutory deadline in days, the supervisory authority with its official link, the template key, and the disclaimer.

## 5. AI design (assistive only)

| Capability | Where | Guard |
|---|---|---|
| Classify a website or category | discovery | Output must be one value of the `ContentCategory` enum; otherwise the heuristic result is used |
| Help with identity matching | discovery | Can only *lower* confidence or flag "needs review"; never confirms a match |
| Polish request wording | removal | Runs only on the template output; legal citations are re-inserted from the engine; the user must still approve |
| Classify an organisation's reply | removal | Suggests a status; the user confirms the change |
| Summarise exposure | dashboard | Uses counts only, no raw page text |

Defence against prompt injection: page text is passed inside a delimited `<untrusted_content>` block with an instruction to treat it as data; outputs are parsed as JSON against a schema; page text never reaches a model call that has tool access; models have no tools. With `LLM_PROVIDER=none` (the default), deterministic fallbacks are used, so the product works fully without an LLM.

## 6. Security architecture

* **Encryption** (`core/crypto.py`): AES-256-GCM with a 96-bit random nonce. The ciphertext format is `v1:<key_id>:<b64(nonce‖ct‖tag)>`, and the associated data binds each ciphertext to its table, column and row owner, so ciphertexts cannot be swapped between rows. Keys come from `DATA_ENCRYPTION_KEYS` (KMS-provided in production) and support rotation by key ID.
* **Fingerprints**: `HMAC-SHA256(FINGERPRINT_KEY, type ‖ normalised value)` for uniqueness and search, with no decryption needed.
* **Passwords**: Argon2id (`argon2-cffi`, RFC 9106 low-memory profile), rehashed when parameters change.
* **Sessions**: a 256-bit random token; only its SHA-256 is stored; sliding 14-day expiry; revocable.
* **CSRF**: double-submit cookie `pg_csrf` plus an `X-CSRF-Token` header on unsafe methods for cookie-authenticated requests.
* **Headers**: CSP, HSTS, X-Content-Type-Options, Referrer-Policy, Permissions-Policy (set by both the API and Next.js).
* **Tenant isolation**: all repository functions take `owner_id`; a resource not owned by the caller returns **404**, not 403, so its existence is not revealed.
* **Logs**: a JSON formatter with a redaction filter (emails, phone-like numbers, `password`, `token`, `secret`, `authorization` keys); request IDs.
* **Audit**: `audit_logs` records security-relevant actions (log-in, MFA change, approval, submission, deletion) with an actor and a pseudonymised IP.

## 7. Repository structure

```
privacyguard/
├── backend/
│   ├── app/
│   │   ├── core/            config, crypto, security, logging, errors, ratelimit, deps
│   │   ├── db/              base, session, models (all tables)
│   │   ├── modules/         one package per domain: router.py, schemas.py, service.py
│   │   ├── providers/       search/, breach/, email/, sms/, llm/ adapters + registry
│   │   ├── worker/          celery_app.py, tasks.py
│   │   └── main.py          app factory
│   ├── alembic/             migrations
│   └── tests/               unit + API + integration tests
├── frontend/                Next.js 15 (App Router, TypeScript, Tailwind)
├── docs/                    this documentation set
├── docker-compose.yml       postgres, redis, api, worker, beat, web, mailpit
└── .github/workflows/ci.yml
```

## 8. Internationalisation

* Countries are ISO 3166-1 alpha-2 (plus a subdivision where it matters: US-CA, CA-QC); phones use E.164 through `phonenumbers`; time zones are IANA; all timestamps are stored in UTC (`timestamptz`) and rendered in the user's zone.
* UI strings live in `frontend/src/i18n/<locale>.json` (English at MVP; the structure is ready for more).
* Plan prices are stored per currency (`subscription_plans.prices` JSON, ISO 4217).
* Request templates are per framework and language (`legal_request_templates.locale`).
