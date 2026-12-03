# One Health Clinical Data Platform

## Problem

Medical data flows one way. Each provider (physician, specialist, hospital, vet) keeps an isolated record that the patient can only *read*. Context from outside the clinic never flows back into care in a usable form: diet, products, contacts, environment, symptoms between visits, and the household's pets. The patient is the only one who sees everything, but has no tools to correlate it and no channel to return it.

## Solution

A household-controlled hub that **pulls** records from every human and vet provider, **captures** outside context, **correlates** it on one timeline, and **feeds back** concise, clinician-ready insight to providers. Consented, de-identified data can optionally be **pooled** through a PII vault for longitudinal, cross-species (One Health) research.

See [`docs/06-problem-statement-and-feedback-loop.md`](docs/06-problem-statement-and-feedback-loop.md).

## Documents

| Doc | Contents |
| :--- | :--- |
| [`docs/01-platform-plan.md`](docs/01-platform-plan.md) | Original concept: mission, architecture, phased roadmap, tech stack, security checklist |
| [`docs/02-market-viability.md`](docs/02-market-viability.md) | Competitive landscape, key risks, viability estimate, recommendations, assumptions to test |
| [`docs/03-hospitals-and-clinics-expansion.md`](docs/03-hospitals-and-clinics-expansion.md) | Analysis of adding vet and human hospitals and small clinics, plus the household-consent model |
| [`docs/04-usefulness-and-uniqueness.md`](docs/04-usefulness-and-uniqueness.md) | Workflow tools that collect data as they're used, unique data assets, flagship diseases, products to sell |
| [`docs/05-household-exposure-log.md`](docs/05-household-exposure-log.md) | Consumer household log of exposures and symptoms (people + pets), starting with eczema; competition, design, guardrails |
| [`docs/06-problem-statement-and-feedback-loop.md`](docs/06-problem-statement-and-feedback-loop.md) | **Current problem statement.** Pull, capture, correlate and feed back; condition modules; tiers for getting data back to providers; competition (ChatGPT Health, b.well); revised MVP |
| [`docs/07-gaps-and-local-deidentification.md`](docs/07-gaps-and-local-deidentification.md) | Honest reassessment: why not to sell standalone de-identification; open gaps (vet drug-safety monitoring, cross-brand product-reaction surveillance); recommended wedge |

## Current position (Dec 2026)

- **Positioning:** be the *context and feedback layer* (outside data plus getting it back to clinicians, across household and pets), not another record aggregator. Consumer record aggregation is now contested by ChatGPT Health, b.well, Apple and Google.
- **First module:** eczema / atopic dermatitis (people + dogs). More modules (migraine, asthma, GI) are added once a clinician partner signs on.
- **Riskiest assumptions:**
  1. Clinicians will use (and ideally order) the feedback summaries.
  2. Families keep logging past 30 days.
  3. Animal-health or pharma buyers will pay for pooled data (from doc 02).
- **Viability (judgment-based, from doc 02/03):** ~20–25% for the original plan; ~35–45% for vet-focused variants. These figures haven't been re-scored for the hub direction yet.

- **Latest recommendation (doc 07):** lead with **veterinary drug-safety monitoring from clinic notes** (~90% of suspected reactions go unreported; pharma has a mandatory budget). Local de-identification is a built-in component, not the product.

## Status

Planning stage. No code yet.
