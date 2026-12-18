# ADR-0003 · Application-level AES-256-GCM field encryption, with HMAC fingerprints for lookups

**Status:** Accepted

## Context
Disk or RDS encryption does not protect against a leaked database dump, an over-privileged analyst or a SQL injection. Identifier values (emails, phones, names, addresses) are the most sensitive data we hold. We still need uniqueness checks and lookups on them.

## Decision
- Encrypt sensitive columns (`*_enc`) in the application with AES-256-GCM.
- Use the associated data `table:column:owner_id`, so a ciphertext cannot be moved to another row or tenant.
- Prefix each ciphertext with a key ID so keys can be rotated.
- Use deterministic HMAC-SHA256 over normalised values (`*_fp`) with a separate key for equality lookups and unique constraints.
- Keep keys in a secrets manager, never in the database. A KMS envelope is the target for production (see the hosting guide).
- Deleting an identifier or account overwrites its ciphertext ("crypto-shred") before the row is purged.

## Consequences
- No SQL `LIKE` over identifier values. Search over findings uses non-sensitive metadata (title, domain).
- HMAC fingerprints reveal equality, which we accept for uniqueness. They are keyed, so they cannot be brute-forced without the key.
