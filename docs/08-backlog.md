# 08 · Development backlog

Status as of 2026‑12‑18. ✅ done and tested · 🟡 partial · ⏳ pending · ⛔ blocked (needs something from outside engineering).

## Phase status

| Phase | Status | Evidence |
|---|---|---|
| 1 Requirements and architecture | ✅ | `00`–`07`, ADRs 0001–0008 |
| 2 Foundation: repo, FastAPI, Next.js, Postgres, Redis, Docker, CI | ✅ | `docker-compose.yml` builds and runs (smoke-tested with E2E). `ci.yml` is written but has not yet run on GitHub (the project is not in a repository yet). |
| 3 Auth and identity | ✅ | 20 tests in `test_auth_identity.py` |
| 4 Digital footprint discovery | ✅ (demo provider) / 🟡 (real provider) | Brave adapter written but not exercised against the live API (no key) |
| 5 News and mentions | ✅ | `test_news_mentions_offer_appropriate_actions` |
| 6 Removal request engine | ✅ | 11 removal tests and the E2E journey |
| 7 Legal rules engine | ✅ engineering draft / ⛔ legal review | 9 legal unit tests; counsel sign-off pending |
| 8 Breach monitoring | ✅ (demo) / 🟡 (HIBP live) | HIBP adapter written but not exercised live (no key) |
| 9 AI capabilities | 🟡 | Adapter with injection guard; features off by default; classification and drafting use deterministic code |
| 10 Continuous monitoring and notifications | ✅ | Schedules, re-check, reappearance, deadline sweep, in-app and email notifications |
| 11 Security validation and production deployment | 🟡 | SAST and dependency audit done; DAST, pen test and production deploy pending |

## Completed (selected)

| ID | Item |
|---|---|
| C‑01 | Anonymous Quick Check: counts only, stores nothing, rate limited (product owner request) |
| C‑02 | Registration, verification, login, lockout, MFA (TOTP), sessions, CSRF, sign out everywhere |
| C‑03 | Identity profiles and identifiers, encrypted, fingerprinted, verified by code; E.164 phones |
| C‑04 | Discovery engine: query planning, scoring, classification, dedupe, eligibility, evidence |
| C‑05 | News assessments: public interest, inaccurate, outdated, etc. → allowed actions |
| C‑06 | Request Removal: confirm → draft → edit → approve (hash) → send (idempotent) → track → follow up → verify |
| C‑07 | Legal registry for 7 frameworks plus a generic fallback; 80 sandboxed templates |
| C‑08 | Breach monitoring with alerts, severity and remediation checklists |
| C‑09 | In-browser Pwned Passwords check (k‑anonymity) |
| C‑10 | Monitoring: schedules, SSRF-safe re-check, content-change detection, reappearance detection, deadline sweep |
| C‑11 | Dashboard and all 11 signed-in pages; responsive layout |
| C‑12 | Settings: export, account deletion with crypto-shredding and a 30‑day purge |
| C‑13 | Plans and entitlements (free / personal / premium / family) with enforcement |
| C‑14 | Reviewer-only contact registry endpoints |
| C‑15 | Dockerfiles, compose stack, CI workflow, production configuration guard |
| C‑16 | Scan progress polling for the asynchronous worker (found by the Docker E2E run) |
| C‑17 | Interactive API docs disabled in production |
| C‑18 | Free, no-key data sources: XposedOrNot breach adapter (cached, daily budget), GDELT news adapter, `["free"]` provider setting |
| C‑19 | Data broker directory from the official California Data Broker Registry (602 brokers, 1,204 contacts), one-tap opt-out drafts, DROP link for California residents |
| C‑20 | "Add a page you found": user-reported findings get the same removal, tracking and re-check workflow |
| C‑21 | Free for everyone (`ALL_FREE`): fair-use entitlements, no paid tiers shown; data-source credits on every page |
| C‑22 | Without a real email service, requests to real organisations become manual with the official address (never "sent" falsely) |
| C‑25 | Internet Archive check: "Archived copies" on each finding, a draft exclusion request following the Archive's official help page (info@archive.org), and an alert when a verified removal still has an archived copy |
| C‑26 | Pages users add themselves are categorised as website pages, so removal (not only de-indexing) is offered |
| C‑24 | More free sources: exact profile lookups (Gravatar, GitHub, GitLab, Bluesky, Mastodon, Stack Exchange) and mention search (Hacker News, Wikipedia); exact-lookup credit in scoring; "Found via" on each finding |
| C‑23 | HTTP client logs silenced and URL-encoded emails redacted (found in the live container: the checked email was being logged) |

## Pending and blocked

| ID | Item | Priority | Status | Notes |
|---|---|---|---|---|
| B‑10 | Stripe (or Paddle) payments, webhooks, invoices, tax | P1 for revenue | ⏳ | `PaymentProvider` interface exists; upgrades are a demo switch outside production and refused in production |
| B‑11 | Real SMS provider (AWS SNS / Twilio) for phone verification | P1 | ⏳ | Console and memory backends only |
| B‑12 | Pwned Passwords check on the signup and password-change forms | P2 | ⏳ | Reuse the `/password-check` code |
| B‑13 | Registration that does not reveal whether an email is registered ("check your inbox") | P2 | ⏳ | Currently returns `email_taken` |
| B‑14 | CAPTCHA / Cloudflare Turnstile on Quick Check | P1 before launch | ⏳ | Rate limits exist |
| B‑15 | General web search (people-search pages, forums) | P1 | ⛔ no free official API | Brave adapter switches on automatically if a key is ever added (≈$5 credit/month ≈ 1,000 searches). Coverage today: news (GDELT), broker registry, user-added pages |
| B‑16 | Breach data capacity | P1 | 🟡 | XposedOrNot free tier ≈100 checks/day per server IP (budget set to 90, results cached 12 h). Its README steers product use to xonAPI+; confirm terms with XposedOrNot. HIBP adapter remains for later |
| B‑17 | Seed the real contact registry for the top ~200 data brokers and people-search sites in launch markets | P0 | ⛔ ops staff | Must follow ADR-0005: official source plus reviewer |
| B‑18 | Counsel review of the legal registry and templates (EU, UK, KE first) | P0 | ⛔ counsel | Kenya deadline and links flagged "confirm with counsel" |
| B‑19 | Playwright automation for approved broker opt-out forms (no CAPTCHA bypass) | P2 | ⏳ | Manual channel with guidance today |
| B‑20 | Abuse heuristics: many profiles, mismatched names, rapid non-self profiles | P1 before launch | ⏳ | DPIA risk D1 |
| B‑21 | Inbound email: reply-to address per request, parsing and AI classification of responses | P2 | ⏳ | Users record responses manually today |
| B‑22 | Two-person verification for contact registry changes | P2 | ⏳ | |
| B‑23 | UI translations (strings externalised; fr, pt-BR, sw first) | P2 | ⏳ | Data model, currencies, time zones and phones are already international |
| B‑24 | Audit log retention purge (1 year) | P3 | ⏳ | |
| B‑25 | OpenTelemetry traces and metrics export | P2 | 🟡 | Structured JSON logs and request IDs done |
| B‑26 | Dependabot / Renovate | P3 | ⏳ | |
| B‑28 | DAST: OWASP ZAP baseline against staging in CI | P1 | ⏳ | |
| B‑29 | CI check that `docs/openapi.json` matches the code | P3 | ⏳ | |
| B‑30 | import-linter contracts for module boundaries | P3 | ⏳ | |
| B‑31 | Postgres row-level security as defence in depth | P3 | ⏳ | |
| B‑32 | External penetration test | P0 before launch | ⏳ | |
| B‑33 | Mobile app with push notifications | P3 | ⏳ | Notification model is channel-agnostic |
| B‑34 | Family and organisation workspaces (members, roles, authorised representatives) | P2 | 🟡 | Multiple profiles with authority basis exist; no shared workspaces |
| B‑35 | Search engine de-indexing via the official Google and Bing forms (guided) | P2 | 🟡 | De-indexing requests use the manual channel |
| B‑36 | Email change flow for the account email | P3 | ⏳ | |
| B‑40 | LLM features (match assistance, response classification, summaries) plus prompt-injection test suite | P2 | ⏳ | Adapter and guard exist |
| B‑41 | Identity document verification workflow (only where a controller requires it) | P3 | ⏳ | Separate restricted bucket, 30-day expiry |
| B‑44 | Explicit special-category consent at monitoring opt-in | P1 | ⏳ | DPIA §2 |
| B‑45 | DPAs and transfer impact assessments with HIBP, the search provider and the email provider | P0 | ⛔ legal | |
| B‑48 | GDELT live verification | P1 | ⏳ | Not reachable from the build sandbox; built from the official docs and tested with recorded shapes. Verify on the first live scan |
| B‑49 | Own matching model trained on users' confirmed and rejected findings (opt-in, de-identified features only) | P2 | ⏳ | Replaces hand-tuned confidence weights once there is enough labelled data |
| B‑50 | More official broker registries (Vermont, Texas, Oregon) | P2 | ⛔ no download | Today they are interactive search forms only. Vermont must publish a downloadable list from 1 Jan 2027 (H.211): add it then with the California importer pattern |
| B‑51 | Free transactional email (e.g. Brevo free plan or a Gmail app password) for real sign-up codes and sending | P0 before public users | ⏳ | Until then, codes are shown on screen (test only) and requests are sent by the user |
| B‑53 | Wikipedia-specific guidance (talk page / OTRS-VRT process) instead of generic removal wording | P2 | ⏳ | Wikipedia findings are categorised "other" today |
| B‑54 | Live check of GitHub lookups and Wikipedia from the deployed site | P1 | ⏳ | Blocked or throttled from the build sandbox; adapters tested with recorded shapes |
| B‑47 | Account suspension flag and an admin endpoint (today: lock plus session revoke via SQL; see the runbook §3.5) | P1 before launch | ⏳ | |
