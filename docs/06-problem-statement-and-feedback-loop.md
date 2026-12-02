# Problem Statement v2: The One-Way Health Record

_Generalizes [`05-household-exposure-log.md`](05-household-exposure-log.md) beyond eczema. This is now the central problem statement the other docs build on._

## Problem

**Medical data flows one way.** Each provider (physician, specialist, hospital, veterinarian) keeps an isolated record that the patient can only *read*: through a portal, a records request or a patient-access API. Nothing flows back in a structured way.

As a result:

1. **Context outside the clinic never reaches the provider.** Diet, products used, contacts, environment, sleep, wearable data, symptoms between visits and the household's pets all stay outside the chart. At best they arrive as an unstructured portal message or a hurried comment in a 15-minute visit.
2. **Each provider sees only its own slice.** The dermatologist doesn't see the allergist's notes, the pediatrician doesn't see the vet's, and nobody sees the household.
3. **The patient is the only one who sees everything,** but has no tools to correlate it and no channel to hand it back in a form clinicians can use.
4. **Patterns that span years or providers stay invisible.** For example, recurring headaches years before a neurological diagnosis, or a shared household exposure behind a child's eczema and a dog's itching.

## Solution

A **patient- or household-controlled hub** that:

1. **Pulls** records in from every provider (human and vet).
2. **Captures** outside context: logs, products and ingredients, diet, contacts, wearables, and automatically added environmental data.
3. **Correlates** everything on one longitudinal timeline per person and per household.
4. **Feeds back** curated, clinically formatted insight to providers, in the channels they already use.
5. Optionally, **pools** consented data for research (the original platform mission).

```
  Providers (EHR / PIMS)          Household hub                   Providers
  ─────────────────────          ─────────────────────           ─────────────
  read-only records  ──pull──▶   unified timeline      ──feed──▶  report / SMART app /
  (portal, FHIR, PDF)            + external context               questionnaire / PIMS
                                 + correlation engine             (clinician reviews)
                                        │
                                        ▼ (opt-in, de-identified via vault)
                                 research / One Health dataset
```

---

## 1. Not just eczema: a condition-agnostic core with condition modules

The core is shared: timeline, capture, ingredient/exposure graph, environmental context, correlation engine and feedback. Each **condition module** defines:

- what to log,
- which standard patient-reported questionnaire to use,
- the expected delay between exposure and symptom, and
- the report format clinicians want.

| Module | Key external context | Standard questionnaire (examples) | Exposure → symptom delay |
| :--- | :--- | :--- | :--- |
| Eczema / atopic dermatitis (human + dog) | Products/ingredients, contact, weather, pets | POEM; owner-rated itch scale for pets | Hours to 72 hours |
| Migraine / headache | Food, sleep, screen time, weather/pressure, hormones | MIDAS, HIT-6 | Hours to 2 days |
| Asthma / allergy | Air quality, pollen, smoke, pets, cleaning products | ACT (Asthma Control Test) | Hours to days |
| IBS / GI (human + pet) | Diet, stress, medications, pet food | IBS-SSS | Hours to days |
| Seizures (human + pet) | Sleep, medication adherence, triggers | Seizure diary | Variable |
| Autoimmune flares | Diet, stress, infection, sun, exposures | Condition-specific | Days to weeks |
| **Longitudinal early-warning** (the original mission) | Everything, logged at low intensity over years | — | Years |

Start with **eczema/allergy** (doc 04's flagship). Add modules only when a clinician partner and an outcome measure are in place.

## 2. The feedback loop: getting data back to providers

Writing data directly into an EHR remains the hard part. Read-only APIs dominate, and write-back is mostly through vendor-specific, provider-facing integrations. Plan for **tiers**, from always available to deeply integrated:

| Tier | Channel | Friction | Notes |
| :--- | :--- | :--- | :--- |
| 1 | **Shareable visit summary** (one-page PDF + secure link): timeline, suspects, questionnaire trends | Lowest: works with any provider | Patient uploads it to the portal or brings it to the visit. Ship first |
| 2 | **Standard questionnaire responses** (FHIR Questionnaire/QuestionnaireResponse) | Low–Medium | Structured scores clinicians already recognize |
| 3 | **SMART on FHIR app** launched inside the EHR | Medium: needs listing with each EHR vendor and practice approval | Clinician sees hub data in context without logging into another system. Clinicians are known to ignore data kept in a separate system |
| 4 | **Provider-ordered tracking** ("log diet and flares for 2 weeks before your follow-up") | Medium | Reverses the flow: the provider asks, the patient logs, the result returns for review. This makes providers *want* the hub |
| 5 | **Vet PIMS integration** or share link | Low–Medium | Vets are generally more receptive and less constrained |

**Design rule for clinician burden:** never send raw logs. Send a **short, cited summary** (what changed, top suspects with confidence, questionnaire trend) that can be read in under 60 seconds.

**Reimbursement to look into:** remote monitoring billing codes and CMS's ACCESS model (technology-enabled chronic care). If ordering and reviewing the tracking can be billed, provider adoption becomes much easier. Check eligibility for each condition before relying on this.

## 3. Competitive reality: the "single place" is now contested

| Player | What they do | Implication |
| :--- | :--- | :--- |
| **ChatGPT Health** (OpenAI, launched Jan 2026; US 18+ broadly from Jul 2026) | Connects medical records (via b.well) and wellness apps. AI Q&A over personal data | Consumer record aggregation plus an AI chat interface is **no longer unique** |
| **b.well** | Consumer-mediated access network (patient-access APIs, TEFCA, HIEs, Blue Button). Also powers Google's health AI work | Infrastructure to **use rather than rebuild** for pulling human records |
| **Apple Health Records, Google** | Aggregation on the phone or platform | Large distribution, limited clinical feedback loop |
| **CMS Health Tech Ecosystem** (600+ pledged orgs, incl. OpenAI and Anthropic) | Policy push for patient access and "kill the clipboard" | Pulling records keeps getting easier for everyone, which favors whoever owns the *feedback* and *context* layers |
| **Eczema / symptom trackers** (see doc 05) | Single-person diaries | Crowded at the low end |

**Where this platform can still win** (none of the above does all of it):

1. **Closing the loop back to providers.** Provider-ordered tracking, a SMART app and clinician-grade summaries. Consumer AI products are built for the patient, not the clinician.
2. **Structured outside context.** The ingredient/exposure graph, environment and contacts, not just records and step counts.
3. **The household and pets.** Shared exposures across people and animals, with vet records included. No human-health aggregator covers vets.
4. **Condition modules with standard questionnaires** that clinicians trust.
5. **Consented research pooling through the vault.** A path to the longitudinal One Health dataset.

**Strategy:** be the **context and feedback layer**, not another record aggregator. Pull human records through an existing network (e.g. b.well or similar) and spend engineering on capture, correlation and clinician feedback.

## 4. Architecture implications

- **Two data planes become three:**
  - **Personal plane:** the household's own data, fully identified, controlled by the patient.
  - **Research plane:** de-identified, opt-in.
  - **Provider-integration plane:** feedback channels.
- **Ownership and consent:** the household owns its hub. Consent is granular: by provider, by data type, for research, and for being contacted again.
- **Regulatory posture:**
  - A **direct-to-consumer app** is generally outside HIPAA but under FTC and state consumer health-data laws (e.g. Washington's My Health My Data Act).
  - Once a **provider contracts** with the platform (e.g. provider-ordered tracking), the platform likely becomes a HIPAA business associate for that data. Route that through the HIPAA plane from doc 01, Phase 3.
- **Medical claims:** present correlations as "suspects to discuss," not diagnoses, to stay out of medical-device regulation.
- **Reuse:** ingestion/OCR/extraction (doc 01), the PII vault and record matching (PPRL), the ingredient graph and environmental computation (docs 04–05).

## 5. Revised MVP

1. Household hub app: people + pets, eczema module, quick capture, automatic environmental data.
2. Record pull-in: vet records (owner request/upload) and human records via patient access (an existing network or FHIR).
3. Correlation engine v1 with exposure-delay windows and ingredient-level suspects.
4. **Tier 1 feedback:** a one-page clinician summary, piloted with **2–3 pediatric dermatologists/allergists and 2–3 vets**.
5. **Tier 4 pilot:** one clinician who "orders" 2-week tracking before follow-up visits.

## 6. Questions to validate

- [ ] Do clinicians find the one-page summary useful enough to change a decision or ask for it again?
- [ ] Will a clinician order tracking, and is it billable for their use case?
- [ ] Do families keep logging past 30 days when a clinician asked them to (versus on their own)?
- [ ] Is an existing consumer-access network affordable at early scale, or is direct FHIR patient access enough to start?
- [ ] Which second module (migraine, asthma, GI) has the most eager clinician partner?

## Sources

- [OpenAI: Introducing ChatGPT Health](https://openai.com/index/introducing-chatgpt-health/)
- [Fierce Healthcare: OpenAI launches ChatGPT Health](https://fiercehealthcare.com/ai-and-machine-learning/openai-launches-chatgpt-health-connect-data-health-apps-medical-records)
- [MobiHealthNews: ChatGPT Health partners with b.well](https://www.mobihealthnews.com/news/openai-launches-chatgpt-health-partners-bwell)
- [Forrester: OpenAI and b.well](https://www.forrester.com/blogs/openai-and-b-well-promise-greater-patient-empowerment-with-some-caveats)
- [Paubox: ChatGPT Health records not HIPAA protected](https://www.paubox.com/blog/chatgpt-health-launches-nationwide-but-medical-records-not-hipaa-protected)
- [Fierce Healthcare: CMS health tech goals for 2026](https://fiercehealthcare.com/ai-and-machine-learning/cms-trying-speed-tech-innovation-and-ai-patients-major-goalposts-set-2026)
- [Health Affairs Forefront: ChatGPT Health](https://www.healthaffairs.org/content/forefront/chatgpt-health-becomes-health-record-direct-consumer-care)
- [ONC API Write-back Workshop Report (2021)](https://www.healthit.gov/sites/default/files/page/2021-11/20211117_API%20Write-back%20Workshop%20Summary%20Report.pdf)
- [SMART Markers: collecting patient-generated health data (PMC)](https://pmc.ncbi.nlm.nih.gov/articles/PMC6978521/)
- [AHRQ: Patient App Interoperability topic highlight (2025)](https://cdsic.ahrq.gov/sites/default/files/2025-06/SRF%20Topic%20Highlight%20Patient%20App%20Interoperability.pdf)
