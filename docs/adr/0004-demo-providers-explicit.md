# ADR-0004 · Clearly marked demo providers instead of silent mocks

**Status:** Accepted

## Context
The brief forbids fabricated discovery results, breach records and contacts. Development, tests and demos still need something to run against when no API keys are configured.

## Decision
- Ship `demo` search and breach providers that return synthetic data, only on RFC 2606 `.example` domains and only with obviously fake breach names (`DemoShop2021`).
- Store the data with `is_demo = true`, show a **Demo data** badge in the UI, and report the providers in `/api/v1/meta`.
- The production configuration validator refuses to start with a demo provider, and the provider registry raises `DemoProviderInProduction` as a second guard.

## Consequences
- The product can be demonstrated and tested end to end without real personal data.
- Real use requires a Brave Search API key and an HIBP API key. Both are documented in the hosting guide.
