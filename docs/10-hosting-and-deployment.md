# 10 · Hosting advice and deployment guide

## TL;DR recommendation

| Stage | Where | Why |
|---|---|---|
| **Demo / pilot** (now; synthetic data, a few testers) | A single small VM (Hetzner, DigitalOcean, Lightsail) running `docker compose`, behind Caddy for automatic TLS | Cheapest; the compose stack in this repo is verified end to end |
| **Launch** (real users, real personal data) | **AWS in an EU region** (`eu-west-1` Ireland or `eu-central-1` Frankfurt): ECS Fargate + RDS PostgreSQL + ElastiCache Redis + SES + KMS/Secrets Manager + CloudFront/WAF | Matches the brief's stack. Managed encryption, backups and multi-AZ; strong compliance tooling; EU residency suits GDPR and is acceptable for Kenya DPA transfers with safeguards |
| **Simpler managed alternative** | Render or Railway (web + API + worker) with managed Postgres and Redis in an EU region, and AWS SES or Postmark for mail | Fewer moving parts if the team has no AWS experience. Less control over keys (no KMS envelope), so plan to move to AWS before scaling |

Do **not** host real users' data on the demo VM. The production config validator will in any case refuse dev keys, demo providers and insecure cookies.

## 1. Production architecture on AWS

```mermaid
flowchart LR
  user((Users)) --> cf[CloudFront + AWS WAF<br/>TLS, rate rules, bot control]
  cf --> alb[Application Load Balancer<br/>private origin]
  subgraph vpc[VPC: 2+ AZs]
    alb --> web[ECS Fargate: web<br/>Next.js standalone]
    web -- /api rewrite --> api[ECS Fargate: api<br/>uvicorn]
    worker[ECS Fargate: worker<br/>celery worker] --> rds
    beat[ECS Fargate: beat<br/>1 task only] --> redis
    api --> rds[(RDS PostgreSQL 16<br/>Multi-AZ, KMS)]
    api --> redis[(ElastiCache Redis<br/>TLS + AUTH)]
    worker --> redis
  end
  api & worker --> sm[Secrets Manager + KMS]
  api & worker --> ses[SES: SPF, DKIM, DMARC]
  worker --> nat[NAT gateway] --> ext[HIBP · Search API · public URLs for re-check]
  api --> cw[CloudWatch logs and alarms<br/>OpenTelemetry → X-Ray/Grafana]
```

| Component | Setting |
|---|---|
| **web** (frontend image) | Fargate, 0.5 vCPU / 1 GB, 2 tasks. Build with `--build-arg BACKEND_URL=http://api.privacyguard.local:8000` (Cloud Map service discovery). Rewrites are compiled at build time, so the URL must be right at build. |
| **api** (backend image) | Fargate, 1 vCPU / 2 GB, 2+ tasks, auto-scale on CPU and p95 latency. Command: default `uvicorn`. Health check `/healthz`; readiness `/readyz` (DB + Redis). |
| **worker** | Same image. Command: `celery -A app.worker.celery_app:celery worker --concurrency=4`. Scale on queue depth. |
| **beat** | Same image, **exactly one task** (desired count 1), so scheduled jobs are not duplicated. Command: `celery -A app.worker.celery_app:celery beat --schedule=/tmp/celerybeat-schedule`. |
| **migrations** | A one-off ECS task run by CI before each deploy: `alembic upgrade head`. Run `python -m app.seed` once for plans, laws and templates (it is idempotent). **Never pass `--demo` in production.** |
| **RDS PostgreSQL 16** | Multi-AZ, `db.t4g.medium` to start, storage encryption with a customer-managed KMS key, `rds.force_ssl=1`, PITR on with 14–35 days retention, deletion protection on. |
| **ElastiCache Redis 7** | In-transit encryption and AUTH token; `REDIS_URL=rediss://…`. Stores only HMAC'd rate-limit keys and task IDs. |
| **Network** | Only CloudFront reaches the ALB (managed prefix list or a secret header). Tasks run in private subnets. RDS and Redis security groups accept only the app tasks. Worker egress goes through NAT; add an egress proxy or firewall later if you want to allow-list provider hosts. Re-checking arbitrary URLs is guarded in code against SSRF. |
| **WAF** | AWS managed rules (common, known bad inputs, IP reputation) plus a rate-based rule on `/api/v1/quick-check` and `/api/v1/auth/*`. Add Bot Control or Cloudflare Turnstile (backlog B‑14) before launch. |

### Secrets and keys

| Variable | Source | Notes |
|---|---|---|
| `DATA_ENCRYPTION_KEYS` | Secrets Manager | `k1:<base64 32 bytes>`. Generate with `python -c "import os,base64;print(base64.b64encode(os.urandom(32)).decode())"`. Rotate yearly by prepending `k2:…` (see the runbook). Stronger: store a KMS-encrypted data key and decrypt at boot (envelope encryption; small code change in `core/crypto.py`). |
| `FINGERPRINT_KEY` | Secrets Manager | A **separate** 32-byte key. Rotating it requires re-fingerprinting, so treat it as long-lived. |
| `SECRET_KEY` | Secrets Manager | ≥ 40 random characters (verification-code and IP HMAC). |
| `HIBP_API_KEY`, `BRAVE_API_KEY`, `SMTP_PASSWORD`, `ANTHROPIC_API_KEY` (optional) | Secrets Manager | Inject as ECS task secrets; never bake them into images. |
| Everything else | ECS task environment | See `backend/.env.example`. |

Required production values:

```
ENVIRONMENT=production
COOKIE_SECURE=true
PUBLIC_WEB_URL=https://app.yourdomain.com
DATABASE_URL=postgresql+psycopg://…@<rds-endpoint>:5432/privacyguard?sslmode=require
REDIS_URL=rediss://:<token>@<elasticache-endpoint>:6379/0?ssl_cert_reqs=required
TASKS_EAGER=false
SEARCH_PROVIDERS=["brave"]
BREACH_PROVIDERS=["hibp"]
EMAIL_BACKEND=smtp
SMTP_HOST=email-smtp.eu-west-1.amazonaws.com
SMTP_PORT=587
SMTP_STARTTLS=true
MAIL_FROM=PrivacyGuard <requests@mail.yourdomain.com>
DEV_MAILBOX=false
```

The app **refuses to start** if any of the dev keys, demo providers, insecure cookies, the dev mailbox or a non-SMTP mail backend are present in production.

### Email deliverability (critical: removal requests are sent by email)

* Use a dedicated sending subdomain (`mail.yourdomain.com`), verified in SES, with **SPF, DKIM (Easy DKIM) and DMARC** (`p=quarantine` once aligned), a custom MAIL FROM domain, and a configuration set with bounce and complaint SNS notifications.
* Request SES production access (leave the sandbox) and explain the use case: user-approved data-rights requests to organisations' published privacy contacts.
* Requests set **Reply-To and CC to the user's verified email**, so organisations reply to the person directly. Inbound parsing to track replies automatically is backlog B‑21.
* Watch the bounce rate. A hard bounce on a registry contact should mark that contact for re-verification (runbook).

### Provider accounts and licences

| Provider | What to get | Notes |
|---|---|---|
| Have I Been Pwned | API key (a subscription tier that fits your lookup volume); review HIBP's terms for commercial and consumer-facing use | Set `HIBP_USER_AGENT` to your product name. The rate limiter is configured by `HIBP_RATE_PER_MINUTE` to match your tier. Pwned Passwords needs no key and runs in the browser. |
| Search | Brave Search API (web + news) | Respect the provider's terms on storing results; we store only the URL, title, snippet and metadata needed for the finding. Add more providers via `app/providers/search/`. |
| Email | SES (or Postmark) | See above. |
| SMS | Not implemented yet (B‑11). Use AWS SNS or Twilio Verify. | Until then, phone verification codes only go to the console backend, so do not offer phone verification in production. |
| Payments | Not implemented yet (B‑10). Stripe Billing is recommended (multi-currency, tax). | Plan upgrades are refused in production until a provider is wired in. |

## 2. CI/CD

`.github/workflows/ci.yml` (in this repo) runs on every pull request:

* **backend:** ruff, bandit, pip-audit, `alembic upgrade head && alembic check`, then pytest against a Postgres service;
* **frontend:** `tsc`, `next build`, `npm audit`;
* **e2e:** the compose stack plus Playwright.

Add a **deploy** workflow on `main`:
1. Authenticate to AWS with GitHub OIDC; no long-lived keys.
2. `docker build` both images. Tag with the git SHA and push to ECR. Enable ECR image scanning.
3. Run the migration task (`alembic upgrade head`) and wait for it to succeed.
4. `aws ecs update-service` for api, worker, beat and web (rolling, with circuit breaker rollback).
5. Smoke test `https://app…/api/v1/meta` and `/readyz`.

Infrastructure as code: Terraform or AWS CDK for everything above (VPC, RDS, ElastiCache, ECS, ALB, CloudFront, WAF, SES, KMS, Secrets, alarms). Keep a separate **staging** account that mirrors production with demo providers disabled and test API keys. Run the OWASP ZAP baseline against staging (B‑28).

## 3. Rough monthly cost (order of magnitude; check the AWS Pricing Calculator)

| Item | Pilot (single VM) | AWS launch (small, Multi-AZ) |
|---|---|---|
| Compute | ~$10–25 (one 4 GB VM) | Fargate: 2 web + 2 api + 1 worker + 1 beat ≈ $120–200 |
| Database | included | RDS t4g.medium Multi-AZ ≈ $120–150 + storage |
| Redis | included | ElastiCache t4g.small ≈ $25–50 |
| NAT, ALB, CloudFront, WAF | — | ≈ $80–120 |
| Email | free tier or a few $ | SES ≈ $0.10 per 1,000 emails |
| HIBP / search API | per your plan | per your plan |
| **Total (excl. provider APIs)** | **≈ $10–30** | **≈ $350–550** |

To save money early, use a single-AZ RDS in staging, Fargate Spot for workers, and one NAT gateway.

## 4. Free test site on Render (works from a phone)

`render.yaml` is a Render Blueprint for a **free test site with live data and no paid API keys**:
- one free web service built from `deploy/render/Dockerfile`, with the website and API in one container;
- one free Postgres database in Frankfurt.

1. Put this repository on GitHub.
2. On render.com, sign in with GitHub. Open `https://dashboard.render.com/blueprints` → **New Blueprint Instance**, pick the repository, and tap **Apply**. (On a phone, switch the browser to "Desktop site" if the menu is cut off.)
3. Wait for the first build (about 5–10 minutes), then open the `https://privacyguard-demo-….onrender.com` link.

Live, free, no-key data sources (`SEARCH_PROVIDERS` / `BREACH_PROVIDERS` = `["free"]`):

| Source | Used for | Limits and conditions |
|---|---|---|
| XposedOrNot | Email breach checks | About 100 checks a day per server IP; PrivacyGuard caps at 90 (`XON_DAILY_BUDGET`) and caches 12 h. Credit shown on every page. Its terms ask that the data not be sold or monetised: keep the service free, or move to a paid plan. |
| GDELT DOC 2.0 | News and online mentions | Last ~3 months; one request every 5 s |
| Hacker News Search (Algolia) | Forum mentions of your name or username | Budget 500/hour |
| Wikipedia (MediaWiki API) | Encyclopedia mentions of your full name | Budget 300/hour; Wikimedia requires a descriptive User-Agent, which includes your site address (`PUBLIC_WEB_URL`). Language: `WIKIPEDIA_LANG` (default `en`) |
| Gravatar | Public profile linked to your email (only a SHA-256 hash is sent) | ~100/hour per server IP; budget 90 |
| GitHub, GitLab | Public developer profile for your username | GitHub 60/hour per IP (budget 50) |
| Bluesky, Mastodon | Public social profile for your handle (`name`, `name.bsky.social`, `@name@instance`) | Custom Mastodon instances go through the SSRF guard |
| Internet Archive (Wayback availability API) | Whether an archived copy of a finding's page exists (on request, and after a verified removal) | Budget 300/hour; throttles bursts. Switch off with `ARCHIVE_CHECK=false` |
| Stack Exchange | Stack Overflow profile with exactly your name or username | 300/day per IP; budget 250 |
| California Data Broker Registry | Data broker directory and official privacy contacts | Re-imported on every start (background, failure-tolerant) |
| Pwned Passwords | Password check (in the browser, k-anonymity) | None |

Every source has its own budget below the provider's limit, caches answers for 6–12 hours, and a busy or failing source only marks the scan "partial". Emails and phone numbers are never sent to public search engines; profile lookups send only the exact identifier (Gravatar: a hash).

If you later add `BRAVE_API_KEY` or `HIBP_API_KEY`, those services switch on automatically.

How the test site differs from production:
- Secrets are generated by Render. `ENVIRONMENT=staging`.
- No email service yet: verification codes are shown on screen (`DEMO_SHOW_CODES`, which production refuses), and removal requests are sent by the user from their own inbox to the official address PrivacyGuard shows.
- `SEED_DEMO=true` adds the fictional demo organisations (off by default; they only show alongside demo data).
- Background jobs run inline. There is no Celery or Redis, so scheduled monitoring does not run; "Run now" buttons still work.

**Keep the database: use Neon (free, doesn't expire).** Render's free Postgres is deleted after its free period. To switch: create a free project at neon.tech (no card), copy its connection string, and paste it as `DATABASE_URL` in the service's Environment tab (replacing the Render database link). The app accepts `postgres://` and `postgresql://` URLs.

Free-tier limits:
- The service sleeps after about 15 minutes idle; the next visit takes up to a minute.
- Treat this as a test site: limit it to your own details and a few testers until email, backups and the go-live checklist are done.

## 5. Running the pilot on one VM

```bash
# Ubuntu 24.04 with Docker installed; DNS A record for app.yourdomain.com → VM
git clone <your repo> privacyguard && cd privacyguard
docker compose up -d --build        # demo mode: synthetic providers, Mailpit for email
```
Put Caddy in front for HTTPS (`app.yourdomain.com { reverse_proxy localhost:3000 }`). Do not expose ports 8000, 8025 or 5432 publicly. This mode is for demonstrations only. It runs **demo providers and development keys** and must not hold real personal data.

## 6. Local development

```bash
cd backend && python3 -m venv .venv && . .venv/bin/activate && pip install -e ".[dev]"
# Postgres 16 and Redis running locally (or: docker compose up -d postgres redis)
alembic upgrade head && python -m app.seed --demo
DEV_MAILBOX=true uvicorn app.main:app --reload
```
```bash
cd frontend && npm ci && npm run dev     # http://localhost:3000 (proxies /api to :8000)
```
Tests:
```bash
cd backend && pytest                     # needs database privacyguard_test
```
```bash
cd frontend && npx playwright test       # needs the stack running with DEV_MAILBOX=true
```
Against docker compose, set `E2E_BASE_URL` and `E2E_MAILPIT_URL=http://localhost:8025`, and start the stack with `QUICK_CHECK_PER_HOUR=100`.

## 7. Data residency and compliance notes

* Keep the primary region in the EU for EU and UK users. Kenya DPA s.48–50 allows transfers with appropriate safeguards; document them in the DPIA. If you later target markets with localisation rules, deploy a regional stack and route users by country at signup. The schema is region-agnostic.
* Sign DPAs with AWS (GDPR DPA is built into the AWS Service Terms), the search provider, HIBP and the email provider. Record sub-processors in the privacy notice.
* Register with the Kenya ODPC as a data controller/processor, and with the UK ICO (data protection fee), before processing real data.
* Backups: RDS automated backups and snapshots are KMS-encrypted. Copy snapshots to a second region with a separate KMS key for disaster recovery. A deleted account's data disappears from backups as they expire (≤ 35 days), so state this in the privacy notice.

## 8. Go-live checklist

- [ ] Counsel review of the legal registry and templates (B‑18); remove the "engineering draft" label
- [ ] Contact registry seeded and verified for the launch markets (B‑17)
- [ ] HIBP and search API keys in Secrets Manager; demo providers off
- [ ] SES out of the sandbox; SPF, DKIM and DMARC passing
- [ ] Turnstile or WAF bot rules on Quick Check (B‑14); abuse heuristics (B‑20)
- [ ] DPIA signed off; ODPC and ICO registrations; privacy notice and terms published
- [ ] Pen test (B‑32) and ZAP baseline clean (B‑28)
- [ ] Alarms: 5xx rate, p95 latency, queue depth, failed scans, email bounces, RDS CPU and storage, failed logins spike
- [ ] Restore drill from an RDS snapshot completed
- [ ] On-call rota and the incident runbook reviewed
