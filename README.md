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
| [`docs/08-execution-plan.md`](docs/08-execution-plan.md) | **Current plan.** Track A (vet drug-safety signals), Track B (household ingredient log), parked items; phases, go/no-go gates, team, metrics, first two weeks |
| [`docs/09-market-sizing.md`](docs/09-market-sizing.md) | Market sizing for Track A: Librela case, top-down and bottom-up estimates, expansion markets, competition, verdict |
| [`docs/10-pitch.md`](docs/10-pitch.md) | **Pitch.** Mission, the why, the problem, selling points by audience, demo proof points, 5-minute demo script, objections |
| [`docs/11-architecture-and-deployment.md`](docs/11-architecture-and-deployment.md) | **Stack and hosting.** Hosted centrally vs at the vet, architecture, demo → pilot → production |
| [`docs/12-public-owner-lookup.md`](docs/12-public-owner-lookup.md) | **Public pet-owner lookup.** Should anyone be able to search a medicine or symptom ("vomiting and not drinking") and see breed trends? Yes, with guardrails: totals only, small numbers hidden, warning signs first |
| [`docs/13-no-new-work-for-clinics.md`](docs/13-no-new-work-for-clinics.md) | How clinics take part with no new work |
| [`docs/14-clinic-agent-and-reporting.md`](docs/14-clinic-agent-and-reporting.md) | Reading every record area, verified owners, episode review, reports out |
| [`docs/15-business-plan.md`](docs/15-business-plan.md) | **Business plan.** Who pays: drug-maker subscriptions, owner add-on (70% to the vet organization), data share to vets, free public search; onboarding with the organization's IT; unit economics; validation |

## Current position (Dec 2026)

- **Plan:** [`docs/08-execution-plan.md`](docs/08-execution-plan.md).
- **Primary track (A):** veterinary drug-safety signals from clinic notes. About 90% of suspected adverse drug reactions go unreported; drug makers have mandatory safety-monitoring budgets; clinic records add denominators, so we can report rates. Local de-identification is a built-in component.
- **Companion track (B):** household ingredient-reaction log, starting with eczema. Manual test with 5–10 families before any app is built.
- **Parked:** human-patient hub, hospitals / HIPAA plane, standalone de-identification, human↔pet household linking. Each has a revisit condition in the plan.
- **Next gate (week 6):** ≥2 drug-safety buyers committing to a paid pilot or LOI, ≥3 pilot clinics, and a prototype meeting accuracy targets.
- **Market (doc 09):** real but niche: ~$45–90M addressable in North America, ~$2–12M a year realistic from drug safety alone. Larger only by expanding into real-world evidence, commercial analytics and insurers.
- **Viability (judgment-based):** ~35–45% for Track A; to be re-scored at each gate.

## Website

A simple project site with the mission, the problem, a silent captioned demo video and a **live interactive demo** (`site/app/`, runs entirely in the browser on precomputed synthetic data) is in [`site/`](site/). Regenerate the live demo with `python -m onehealth build && python -m onehealth export-static site/app`. It's deployed by GitHub Actions (`.github/workflows/pages.yml`) to **https://patguettler.github.io/One-health/** once GitHub Pages is enabled (Settings → Pages → Source: **GitHub Actions**). To regenerate the video, see [`scripts/README.md`](scripts/README.md).

## Animal medicine lookup (public, real data)

**https://patguettler.github.io/One-health/owners/** lets anyone search any animal medicine or describe symptoms and see what has been reported to the FDA, for every species: dogs, cats, horses, cattle, pigs, sheep and goats, poultry, rabbits, ferrets, small pets, birds, fish, reptiles, camelids, and people exposed to animal medicines. It is built from all ~1.4M FDA animal adverse-event reports. Warning signs come first (specific to each species). Then come outcomes, problems reported more than usual, breed and medicine patterns, reports per year and other species, as totals only. Rebuild with `python scripts/fetch_fda_bulk.py && python scripts/build_fda_owner_data.py` (bulk download, no API quota; about 3 minutes). See [`docs/12-public-owner-lookup.md`](docs/12-public-owner-lookup.md).

## Demo

A working demo of Track A on synthetic data lives in [`onehealth/`](onehealth/): synthetic clinic exports, PII vault and redaction, side-effect extraction, vet review queue with drafted reports, a sponsor dashboard with event rates. All names, products and notes are fictional.

```bash
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
python -m onehealth build && python -m onehealth serve   # http://127.0.0.1:8000
pytest
```

See [`docs/11-architecture-and-deployment.md`](docs/11-architecture-and-deployment.md) for how it becomes a live product.

## Status

Demo built (synthetic data only). Next: Phase A0 interviews and the week-6 gate in doc 08.

## Clinic agent (pull data, send reports)

`python -m onehealth agent config.json --every 60` runs at the clinic. It reads every area of the practice software (notes, doses, labs, vitals, diagnoses, documents; export folder or vendor API, read-only, rate-limited, optional after-hours window), takes reports from verified owners and caregivers linked to the animal (`onehealth/linked.py`), removes identities locally, and sends vet-confirmed reports to the drug maker or the FDA gateway folder. See `docs/14-clinic-agent-and-reporting.md` and the clinic-facing privacy page `site/privacy/`.

## Owner app

The demo's fourth tab is a phone-sized web app for owners and caregivers: link to an animal with a code sent to the contact the clinic has on file, report what you see at home (text, weight, temperature), and invite a sitter or other vet. Reports land in the vet's review queue, filterable by record area. With `serve`, codes go to an in-memory inbox unless SMTP or an SMS endpoint is set (`onehealth/notify.py`).

### Reporting a problem to FDA (`site/report/`)

Owners and vets answer plain questions and the page fills in FDA's own Form FDA 1932a (`site/report/fda-1932a.pdf`, prepared by `scripts/build_fda_form.py`). Vaccines, pesticides and pet food are routed to USDA, NPIC/EPA and FDA's Safety Reporting Portal instead.

- **Static site:** the reporter saves the filled form, and an email to CVM1932a@fda.hhs.gov opens, already written, to attach it to.
- **With `serve`:** the reporter confirms their email with a code and we send the form for them (`onehealth/fda_reports.py`): the reporter is named in the message, Cc'd, and set as Reply-To. To switch it on:

  ```
  ONEHEALTH_FDA_REPORT_TO=CVM1932a@fda.hhs.gov   # the only way a real destination is set
  ONEHEALTH_SMTP_HOST=...  ONEHEALTH_SMTP_FROM=...  (see onehealth/notify.py)
  ONEHEALTH_ALLOWED_ORIGINS=https://patguettler.github.io   # if the site is on another domain
  ```
  and set `reportApi` in `site/config.js` to the server's address. Without `ONEHEALTH_FDA_REPORT_TO`, development sends to the in-memory inbox and production refuses to send.
