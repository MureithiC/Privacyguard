# ADR-0005 · Requests go only to contacts in a human-verified registry

**Status:** Accepted

## Context
Sending a person's data-rights request to a guessed address (`privacy@<domain>`) leaks their personal data to an unknown party, and the brief forbids inventing contacts.

## Decision
- `privacy_contacts` can only be marked verified by a user with the reviewer role, and only with an official `source_url`. A database check constraint enforces this.
- Request creation resolves recipients **only** from verified, active contacts.
- If there is none, the request uses the **manual** channel: the user gets the drafted text and guidance and records when they sent it themselves.
- An LLM may *suggest* a contact page for a reviewer to check. It never writes to the registry.

## Consequences
- Coverage of automated sending grows only as reviewers verify contacts. This is an operational task (see the runbook, "Contact registry").
- No request is ever emailed to an address nobody has verified.
