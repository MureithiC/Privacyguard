# ADR-0008 · Approval bound to exact content; idempotent submission

**Status:** Accepted

## Decision
- On approval we store `approval_hash = SHA256(channel|recipient|subject|body)`. Any later edit returns the request to *awaiting approval*.
- `/submit` recomputes the hash and refuses with `approval_stale` if it differs.
- `/submit` requires an `Idempotency-Key`. A replay returns the original result.
- A partial unique index prevents two open requests of the same type for the same finding.
- A failed send is recorded as a `submission_failed` event, the request stays *ready to submit*, and the user can retry. Sent is never confused with fulfilled: `removal_verified` is set only after a re-check shows the content gone, or the user confirms it.
