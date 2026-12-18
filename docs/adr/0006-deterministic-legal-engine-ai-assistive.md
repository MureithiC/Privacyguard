# ADR-0006 · Deterministic legal engine; AI is assistive only

**Status:** Accepted

## Context
Deciding which law applies and which rights exist is high-impact, and it must be explainable and reviewable. LLM output is non-deterministic and can be prompt-injected by the pages we analyse.

## Decision
- Applicability, rights, deadlines and exemptions come from a versioned registry (`app/modules/legal/registry.py`), evaluated by plain Python rules.
- Each result is labelled "possible", "likely" or "applies", with reasons and a disclaimer, and the registry carries `review_status` and `last_reviewed`.
- The LLM adapter (off by default) may only classify text, summarise, or suggest wording. Untrusted page text is wrapped and the model is told to treat it as data.
- LLM output is never used to choose recipients, approve or send a request, or decide legal eligibility.
- Every request is sent only after the user's explicit approval of the exact text (approval hash).

## Consequences
- Legal content must be maintained by people. This is covered by a quarterly review in the runbook, and counsel review is required before launch.
