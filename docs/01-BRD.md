# 01 — Business Requirements Document (BRD)

| | |
|---|---|
| Product | PrivacyGuard: international digital footprint discovery, removal and protection |
| Version | 1.0 (draft for review) |
| Date | 2026-12-18 |
| Owner | Product owner, PrivacyGuard |

## 1. Executive summary

People's personal data is spread across people-search sites, data brokers, forums, news archives and breach dumps. Getting it removed today means finding each site, working out who runs it, finding their privacy contact, knowing which law applies, writing a legally sound request, sending it, and chasing it. Most people give up at step one.

PrivacyGuard turns that into one guided loop: **find → review → request removal → track → verify → monitor**. Anyone can run a free check without an account. Once they want to act, they sign in, verify that the identifiers are theirs, and PrivacyGuard prepares, sends and tracks the requests on their behalf, only ever with their explicit approval.

## 2. Business objectives

| ID | Objective | Measure of success (12 months after launch) |
|---|---|---|
| BO-1 | Get people to their first insight quickly | Median time from landing to first Quick Check result under 30 seconds |
| BO-2 | Convert checkers into protected users | 8% or more of Quick Checks lead to a registration; 25% or more of registered users go on to verify an identifier |
| BO-3 | Deliver real removals | 60% or more of submitted data-broker requests reach "Removal verified" within 45 days |
| BO-4 | Build recurring revenue | 4% or more of free users convert to a paid tier; monthly churn under 3% |
| BO-5 | Be trusted with sensitive data | No reportable personal-data breach; an external penetration test passed before general availability |
| BO-6 | Work internationally | 7 legal frameworks at launch; the platform takes a new jurisdiction as configuration plus review, not code |

## 3. Scope

### In scope

* Consumers worldwide (individuals managing their own identity).
* Free Quick Check without registration (breaches plus an aggregate footprint preview).
* An account with identity profiles, verified identifiers, discovery scans, news and mention discovery, removal requests, breach monitoring, alerts, continuous monitoring and a dashboard.
* Subscription tiers: Free, Personal, Premium, Family.

### Out of scope (this release)

* Legal representation or litigation. PrivacyGuard is a tool, **not a law firm**, and does not give legal advice.
* Takedown of content through means other than privacy and data-protection requests (copyright, court orders).
* Crawling the whole web; dark-web scraping; bypassing website security.
* Enterprise and business accounts (the architecture allows for them later).

## 4. Stakeholders

| Stakeholder | Interest |
|---|---|
| Consumers | Find and remove their data; know whether they were breached |
| Product owner | Growth, conversion, retention |
| Legal and compliance (Data Protection Officer) | Correct legal assessments; lawful processing of our own users' data; journalism exemptions respected |
| Security | Protection of a high-value data set |
| Organisations receiving requests (data controllers, publishers) | Clear, legitimate, verifiable requests; no spam |
| Regulators (ICO, ODPC, CNIL, ANPD, OAIC, OPC, CPPA and others) | Requests made on lawful grounds; no abuse |
| Data providers (Have I Been Pwned, search APIs) | Usage within their terms and rate limits |

## 5. Business requirements

| ID | Requirement | Priority |
|---|---|---|
| BR-1 | A visitor must be able to check for exposure **without registering**, with results that cannot be used to profile someone else | Must |
| BR-2 | Any action (viewing full findings, requesting removal, monitoring) must require an account, and identifiers must be verified before they can be used for sensitive workflows | Must |
| BR-3 | Users must be able to discover where their personal information appears, including news and mentions, with a confidence level for each match | Must |
| BR-4 | Every eligible finding must offer a **Request Removal** action that produces a jurisdiction-appropriate request for the user to review | Must |
| BR-5 | No request may be sent without the user's explicit approval of its exact content | Must |
| BR-6 | The system must track every request from draft to resolution and tell *sent* apart from *fulfilled* | Must |
| BR-7 | Users must be alerted to known data breaches affecting their identifiers, with practical steps to take | Must |
| BR-8 | Monitoring must be continuous: removed content is re-verified, and reappearances raise new findings | Must |
| BR-9 | Several jurisdictions must be supported, and the platform must not claim rights a user does not have | Must |
| BR-10 | The platform must never invent contacts, legal rights, breach records or discovery results | Must |
| BR-11 | Paid tiers must unlock more scans, monitoring and profiles without weakening privacy controls | Should |
| BR-12 | The product must work in several languages, currencies, time zones and phone formats | Should |
| BR-13 | Family plans must allow several profiles where the account holder has authority | Could |

## 6. Business process: target state

```mermaid
flowchart LR
  V[Visitor] -->|Quick Check, no account| QC[Breaches + aggregate preview]
  QC -->|"Act on this"| REG[Register / sign in]
  REG --> VER[Verify email / phone]
  VER --> SCAN[Full discovery scan]
  SCAN --> REV[Review findings<br/>confirm / reject]
  REV --> RR[Request Removal]
  RR --> LEGAL[Legal assessment<br/>+ template]
  LEGAL --> EDIT[User reviews & edits]
  EDIT --> APP[Explicit approval]
  APP --> SEND[Send via verified channel]
  SEND --> TRACK[Track status & deadlines]
  TRACK --> VERIFY[Re-check URL:<br/>removal verified?]
  VERIFY --> MON[Continuous monitoring<br/>& reappearance detection]
  MON --> REV
```

## 7. Commercial model

| Tier | Price (indicative) | Includes |
|---|---|---|
| Free | 0 | Unlimited Quick Checks (rate limited), 1 profile, 1 full scan per month, breach alerts for 1 email, 3 removal requests per month |
| Personal | US$ 7 / month | 1 profile, weekly scans, 25 removal requests per month, monitoring for 5 identifiers |
| Premium | US$ 14 / month | Daily monitoring, news and mentions, unlimited removal requests, automatic follow-ups, all providers |
| Family | US$ 24 / month | Up to 5 profiles with recorded authority, everything in Premium |

Prices are shown in local currency through the billing provider. Billing data is kept separate from identity data (see the solution design).

## 8. Constraints and assumptions

* External data comes **only** from licensed or official sources: Brave Search API (or an equivalent), Have I Been Pwned, and lawful public sources.
* The anonymous Pwned Passwords check runs in the browser; the password never leaves the device.
* The legal registry is maintained by qualified reviewers. Templates are marked with their review date.
* Hosting is in a region chosen per data-residency needs (EU by default).
* Outgoing email is sent from a PrivacyGuard domain with SPF, DKIM and DMARC, with the user as the requester and PrivacyGuard as the authorised agent where the law allows.

## 9. Success criteria for release

1. All "Must" business requirements are implemented and traced to tests (see doc 09).
2. Security tests (tenant isolation, authentication, approval binding, log redaction) pass in CI.
3. An external penetration test has no open High or Critical findings.
4. A lawyer in each launch jurisdiction has signed off the legal registry and templates.
5. A DPIA has been completed and approved by the DPO.
