# One Health Clinical Data Platform

A platform for ingesting, sanitizing, PII-vaulting and searching longitudinal clinical histories across veterinary and human healthcare. The goal is to surface early disease patterns across clinics, and eventually across species, without compromising privacy.

## Documents

| Doc | Contents |
| :--- | :--- |
| [`docs/01-platform-plan.md`](docs/01-platform-plan.md) | Original concept: mission, architecture, phased roadmap, tech stack, security checklist |
| [`docs/02-market-viability.md`](docs/02-market-viability.md) | Competitive landscape, key risks, viability estimate, recommendations, assumptions to test |
| [`docs/03-hospitals-and-clinics-expansion.md`](docs/03-hospitals-and-clinics-expansion.md) | Analysis of adding vet and human hospitals and small clinics, plus the household-consent model |
| [`docs/04-usefulness-and-uniqueness.md`](docs/04-usefulness-and-uniqueness.md) | Workflow tools that collect data as they're used, unique data assets, flagship diseases, products to sell |
| [`docs/05-household-exposure-log.md`](docs/05-household-exposure-log.md) | Consumer household log of exposures and symptoms (people + pets), starting with eczema; competition, design, guardrails |

## Current position (Dec 2026)

- **Viability (judgment-based):** ~20–25% as written; ~35–40% vet-only; ~40–45% vet-only plus independent vet specialty/referral hospitals.
- **Riskiest assumption:** that animal-health buyers will pay for data from independent clinics. Validate this with a pre-sale or LOI during Phase 0.
- **Recommended focus:** US independent vet general practices plus independent specialty/referral hospitals first. Human small clinics come later, via FHIR bulk export and the edge container. Large health systems are out of scope.

## Status

Planning stage. No code yet.
