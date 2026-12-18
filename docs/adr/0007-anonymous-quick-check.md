# ADR-0007 · Anonymous Quick Check; act only after sign-in

**Status:** Accepted (product owner request)

## Context
Users should be able to check their exposure without registering. Anonymous search over a person's details could, however, be abused to profile *someone else*.

## Decision
`POST /quick-check` is anonymous and:
- persists nothing;
- is rate limited per HMAC(IP) and globally;
- shows breach names and dates only for non-sensitive breaches (sensitive ones are counted, not named);
- shows footprint results only as **counts per category**, with no URLs, titles or snippets.

Every action (seeing details, requesting removal, monitoring) requires an account with a **verified** email. Discovery for an account uses only identifiers that the owner has verified (email and phone), or that they declared on their own profile.

## Consequences
- The anonymous check gives a useful signal and a reason to sign up, but cannot be used to harvest someone else's data.
- HIBP's terms for consumer-facing lookups must be respected (see the hosting guide on licensing).
