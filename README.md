# PrivacyGuard

Find where your personal information is exposed online and in data breaches, send removal requests you have approved, track them until removal is verified, and keep monitoring.

**FIND → REVIEW → REQUEST REMOVAL → TRACK → VERIFY → MONITOR.** Anyone can run the Quick Check without an account. Acting on the results requires sign-in with a verified email.

## What's here

| Path | What |
|---|---|
| `docs/01-BRD.md` | Business requirements |
| `docs/03-solution-design.md` | Solution design: architecture (C4), flows, security, AI design |
| `docs/00`, `02`, `04`–`12`, `adr/` | Analysis and MVP scope, SRS, ERD, API contracts (+ `openapi.json`), threat model, DPIA plan, backlog, traceability matrix, **hosting guide**, runbook, UI/UX, 8 ADRs |
| `backend/` | FastAPI + SQLAlchemy + Alembic + Celery (Python 3.12+) |
| `frontend/` | Next.js 15 + React 19 + Tailwind v4 (TypeScript) |
| `docker-compose.yml` | Full local stack in demo mode (Postgres, Redis, API, worker, beat, web, Mailpit) |
| `.github/workflows/ci.yml` | Lint, SAST, dependency audit, migrations check, tests, build, E2E |

## Run it

**Public demo from your phone:** on render.com choose New → Blueprint and pick this repository (uses `render.yaml`). See `docs/10-hosting-and-deployment.md` §4.

**Locally:**

```bash
docker compose up -d --build
```
Then open http://localhost:3000 (web), http://localhost:8025 (Mailpit: verification codes and sent requests) and http://localhost:8000/api/v1/docs (API).

This runs **demo providers**: synthetic results on reserved `.example` domains, clearly labelled. To go live, see `docs/10-hosting-and-deployment.md`. Production refuses to start with demo providers or development keys.

For development without Docker, see the hosting guide §6.

## Tests (last run 2026-12-18)

* Backend: **122 passed** (`cd backend && pytest`), ruff clean, bandit clean, pip-audit clean, `alembic check` clean.
* Browser E2E (Playwright): **4 passed** against the dev servers, the Docker Compose stack and the single-container Render image.
* Live free sources checked from the Render image: XposedOrNot breach data and the California Data Broker Registry import (602 brokers). GDELT could not be reached from the build sandbox and is verified on the first live scan.

## Not yet implemented (see `docs/08-backlog.md`)

* Payments (Stripe)
* Real SMS provider
* Inbound email parsing
* LLM features (adapter only, off by default)
* Automation of broker opt-out web forms
* UI translations

Outside engineering:

* Legal content needs counsel review.
* The real contact registry must be populated by reviewers.
* No paid API keys are needed: the test site uses free sources (XposedOrNot, GDELT, the California Data Broker Registry, Pwned Passwords). Profiles on Gravatar, GitHub, GitLab, Bluesky, Mastodon and Stack Overflow, and mentions on Hacker News and Wikipedia, are also checked. A free email account is needed before real users (B-51).
