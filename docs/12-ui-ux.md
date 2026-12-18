# 12 · UI/UX design

## Principles
1. **Find → Review → Request removal → Track → Verify → Monitor.** Every screen points to the next step in this loop. The overview's "Recommended next steps" list and each finding's **Request removal** button are the main entry points.
2. **Value before sign-up.** The landing page *is* the Quick Check: results appear in place with no account. Acting (seeing where, requesting removal, monitoring) leads to registration and then back to the same place (`?next=`).
3. **Honest states.** Sent ≠ removed: the request stepper shows Review → Approved → Sent → Response → Verified. Confidence is shown as possible, likely or strong, never as certainty. Demo data is labelled everywhere, and legal guidance carries a not-legal-advice notice.
4. **The user stays in control.** Nothing is sent without a review screen and an explicit approval checkbox. Recipients are always shown, and editing after approval asks for approval again.
5. **Calm, trustworthy visual language.** Teal brand (`#0d6e66`), neutral ink and canvas, and status colours only for meaning (ok, warn, danger, info). Inter typography, 8‑pt spacing, and cards with a light border.

## Information architecture
Public: `/` (Quick Check, how it works, laws covered, promises, pricing), `/password-check`, `/login`, `/register`.
Signed in (sidebar, 11 pages): Overview · My Identity · **Find & remove:** Digital Footprint, News & Mentions, Removal Requests · **Protect:** Breach Monitoring, Security Alerts (with unread badge), Monitoring Settings · **Account:** Privacy Settings, Account Security, Subscription & Billing.

## Key screens

| Screen | Screenshot |
|---|---|
| Quick Check: counts only, sensitive breaches withheld, every action leads to sign-up | ![](screenshots/01-quick-check.png) |
| Overview: the 9 metrics the brief asks for, next steps, exposure by category, activity | ![](screenshots/02-overview.png) |
| Digital Footprint: filters, confidence meter, confirm or reject, Request removal | ![](screenshots/03-footprint.png) |
| Request review: editable letter, verified recipient, legal basis panel, stepper | ![](screenshots/04-request-review.png) |
| News & Mentions: assessment drives the allowed actions | ![](screenshots/05-news.png) |
| Security Alerts: severity and remediation checklist | ![](screenshots/06-alerts.png) |
| My Identity: identifiers with verification state | ![](screenshots/07-identity.png) |
| Removal Requests: grouped by stage | ![](screenshots/08-requests.png) |
| Mobile (390 px) | ![](screenshots/09-mobile-landing.png) |

## Components (`frontend/src/components/ui.tsx`)
Button and ButtonLink (primary, secondary, ghost, danger; sm, md, lg; loading state), Badge (tones), DemoBadge, Card, Alert, Field (label, hint, error wired with `aria-describedby`), PageHeader, EmptyState, Stat, Modal (native modal `<dialog>` via `showModal()`: inert background, Esc to close, labelled), ConfidenceMeter, Pagination.

## Accessibility
- Semantic landmarks and headings.
- Every input has a `<label>`.
- Dialogs have accessible names. The E2E tests locate elements by role and label, which helps keep this true.
- Colour is never the only signal: badges carry text.
- Visible focus rings; text contrast ≥ 4.5:1 for body text.
- **To do:** axe-core audit in CI, and a screen-reader pass on the request editor.

## Responsive
Mobile-first Tailwind layouts. Below `lg` the sidebar becomes a slide-in drawer opened from a menu button. The requests table scrolls horizontally on small screens.

## Copy guidelines
Plain words, second person, no legal jargon without an explanation. Never "guaranteed", "deleted" or "removed" until verified; say "request sent" and "awaiting response". Errors say what to do next (for example "Verify your email first" links to My Identity).
