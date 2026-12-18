# ADR-0002 · Server-side opaque sessions in HttpOnly cookies, with double-submit CSRF

**Status:** Accepted

## Context
The web app holds highly sensitive data. A JWT kept in `localStorage` can be read by any XSS, and a stateless token cannot be revoked immediately (for example "sign out everywhere" or after a password change).

## Decision
- Use a random 256-bit opaque token in the `pg_session` cookie (HttpOnly, SameSite=Lax, Secure in production). Only its SHA-256 is stored, in `sessions`, and expiry slides over 14 days.
- Every unsafe method authenticated by cookie must send `X-CSRF-Token` matching the readable `pg_csrf` cookie.
- Bearer tokens are accepted for future API and mobile clients and are exempt from CSRF.
- The web app reaches the API through a same-origin `/api` rewrite, so cookies are first-party and CORS is not needed in production.

## Consequences
- Instant revocation, with no token readable by JavaScript.
- One database lookup per request. This is acceptable, and the lookup can be cached in Redis later.
