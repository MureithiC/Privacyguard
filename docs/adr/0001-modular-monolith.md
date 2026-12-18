# ADR-0001 · Modular monolith, not microservices

**Status:** Accepted · 2026-12

## Context
A small team is launching a privacy product that has many domains (identity, discovery, removal, legal, breach, alerts, monitoring, billing) but modest early traffic. The brief asks for a design that can scale later.

## Decision
- Ship one FastAPI service and one Celery worker, built from the same code base, plus a Next.js web app.
- Give each domain its own package (`app/modules/<domain>`) with a router, a service layer and a model section.
- Put external systems behind adapters in `app/providers` that are resolved by a registry.

## Consequences
- **+** One deploy, one database, and real ACID transactions across domains: creating a removal request, recording consent and writing the audit log commit together.
- **+** Any domain can be extracted later along its package boundary. Discovery workers are the most likely first candidate.
- **−** Package boundaries are kept by convention and code review, not by the network. An import-linter rule is in the backlog (B-30).
