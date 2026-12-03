# Execution Plan: Build What's Useful

_Turns the conclusions of docs 01–07 into a plan with go/no-go gates. Start date: December 2026._

## Principles

1. **Prove a buyer exists before building the product.** Every phase ends with a go/no-go gate tied to customer evidence, not features shipped.
2. **The cheapest test first.** Interviews, then synthetic prototypes, then pilots, then a product.
3. **One primary track.** The other tracks are deliberately small, or parked with an explicit condition for revisiting them.
4. **De-identification is a component, not the product.** Clean data on-site, then sell the outcome.

## Tracks

| Track | What | Effort |
| :--- | :--- | :--- |
| **A (primary)** | **Vet drug-safety signals:** detect suspected adverse drug reactions in vet clinic notes, help vets report them, and sell de-identified safety signals to drug companies | ~80% |
| **B (companion)** | **Household ingredient-reaction log:** eczema first, people + pets. Starts as a manual test, not an app | ~20% |
| **C (parked)** | Human-patient hub, hospitals, human↔pet household linking, research data marketplace | 0% until a revisit condition is met (section 6) |

---

## 1. Track A: vet drug-safety signals

### Why this one
- About 90% of suspected adverse drug reactions in vet records go unreported (SAVSNET).
- Drug makers are legally required to monitor safety after launch:
  - FDA CVM for animal drugs (manufacturer reporting under 21 CFR 514.80),
  - EPA for many flea/tick pesticide products, and
  - USDA CVB for vaccines.

  That's a mandatory budget.
- **Clinic records include denominators.** Voluntary reports can't tell how many animals got a drug. Clinic records can, which turns raw report counts into **actual reaction rates**. This is the core thing we'd be selling.
- It uses the platform core directly: ingest notes, de-identify on-site, extract events.

### Phase A0: validate and prototype (weeks 1–6)

**Customer discovery**
- [ ] 3–5 interviews with drug-safety (pharmacovigilance) leads. Include large companies (Zoetis, Elanco, Boehringer Ingelheim, Merck Animal Health) *and* mid-size ones (e.g. Dechra, Virbac, Vetoquinol, Norbrook), which often move faster.
- [ ] 5–8 interviews with independent vets: how often they suspect reactions, why they don't report them, and whether a one-click drafted report would get used.
- [ ] 1–2 interviews with drug-safety consultants or contract research organizations (CROs): who buys this today and at what price.
- [ ] Outreach to SAVSNET (University of Liverpool) and one US vet school about partnering.

**Questions to answer for buyers**
- How do you get US real-world safety signals today? What's missing?
- Would reaction rates from clinic records change a decision or a regulatory submission?
- What validation would you need, and what would a pilot look like and cost?
- Which products or drug classes worry you most right now?

**Technical prototype (synthetic data only)**
- [ ] 300–500 synthetic vet SOAP notes with seeded reaction mentions (including negatives and ambiguous cases) and test PII planted in the notes.
- [ ] Pipeline: local PII redaction, then adverse-event extraction. Fields: drug, event, time to onset, severity, outcome, stopped and improved, restarted and recurred.
- [ ] Map events to **VeDDRA**, the standard vet adverse-event vocabulary.
- [ ] A drafted report a vet can review.
- [ ] Measure precision and recall against hand labels.

**Gate A0 → A1 (go if all hold)**
- ≥2 drug-safety leads agree to a scoped paid pilot or sign an LOI.
- ≥3 independent clinics agree to pilot.
- Prototype: PII recall ≥99% on the planted test PII; reaction-mention recall ≥85% with precision good enough for vets to tolerate (≥70%).

**Kill or pivot if:** buyers say they already get this, won't pay, or need validation that's out of reach. Then switch the primary track to the consumer-product version of Track B (section 2) or pause.

### Phase A1: pilot MVP (months 2–4)

| Component | Scope |
| :--- | :--- |
| **Clinic intake** | Batch export upload first. On-site de-identification agent (container) for clinics that want raw data to stay local |
| **Vet review queue** | Suggested reactions with the source sentence highlighted. Vet confirms or dismisses. One-click draft report to the manufacturer or FDA (the vet submits; we never submit on their behalf) |
| **Sponsor dashboard** | De-identified counts and **rates** by product, VeDDRA term, time to onset, species and breed. De-identified case narratives |
| **Focus drug classes** | Pick 2–3 with buyer interest, e.g. pain monoclonal antibodies, NSAIDs, flea/tick isoxazolines, and **atopic dermatitis drugs** (links to Track B) |
| **Pilot size** | 5–10 independent clinics, 1–2 sponsors |

**Gate A1 → A2**
- ≥1 paid pilot completed; the sponsor reports that a signal or rate was useful.
- Vets confirm ≥50% of suggested reactions, and the review queue is used without prompting.
- A validation write-up exists that's good enough to show a second buyer.

### Phase A2: productize and scale (months 5–9)

- 25–50 clinics. Direct connectors for the 2 practice-management systems (PIMS) the pilot clinics use most.
- **Signal detection statistics:**
  - Standard disproportionality measures (PRR/ROR),
  - plus **rates with denominators** from clinic exposure data, and
  - comparison against background rates.
- **Quality system** (drug-safety buyers will audit): SOPs, validation documentation, audit trail, data lineage.
- Clinic value beyond reporting: practice-level safety and outcome benchmarks.
- Prepare a submission or briefing to the FDA's vet center (CVM) on the method. That builds credibility with buyers.

**Gate A2:** 2–3 paying sponsors with renewal intent, and clinics joining through referrals rather than only direct outreach.

### Business model (hypotheses to test in A0)
- **Sponsors:** subscription per product or drug class (signal monitoring plus rate reports). Also one-off safety studies.
- **Clinics:** free tools (drafted reports, benchmarks).
  - **Don't pay vets per report.** It biases reporting.
  - Consider a flat, per-clinic data-partnership fee or revenue share once sponsor revenue exists.

---

## 2. Track B: household ingredient-reaction log (eczema first)

Kept small and manual until it earns more.

| Step | When | What | Pass condition |
| :--- | :--- | :--- | :--- |
| B1 | Weeks 1–4 | **Founder self-test:** log your daughter's products/ingredients, food, contacts, daily itch score and photos with a simple form (and the dog, if relevant). Ask her dermatologist about **patch testing** | You're still logging at week 4. Patch-test results (if done) compared against your suspect list |
| B2 | Weeks 5–10 | **5–10 families** from eczema parent groups use the same form. Hand-build a one-page summary for each | ≥50% still logging at day 30 |
| B3 | Weeks 8–10 | Show the summaries to **2–3 dermatologists/allergists and 1–2 vet dermatologists** | ≥2 say it would change what they do, or would ask patients to do it |
| B4 | Month 3 | **Decision** | Pass → build ingredient graph v1 and explore **brand-side buyers** (cross-brand reaction surveillance under MoCRA) from month 6. Fail → park, keep the form for personal use |

**Shared asset:** the **ingredient/product graph** (product → ingredients → known allergens and irritants) serves both Track B and Track A's flea/tick and topical products. Build it once.

---

## 3. Team

| Role | When | Notes |
| :--- | :--- | :--- |
| Founder (product, customer discovery) | Now | Owns all interviews and gates |
| ML / data engineer (NLP, extraction, de-identification) | Phase A0 (part-time or contract OK) | Builds the synthetic prototype |
| **Vet advisor (DVM)** | Phase A0 | Labels notes, validates extraction, opens clinic doors |
| **Drug-safety (pharmacovigilance) advisor** (ex-animal-health safety lead) | Phase A0 | Credibility with buyers; defines validation needs |
| Full-stack engineer | Phase A1 | Review queue, dashboard, intake |
| Quality/compliance lead (part-time) | Phase A2 | SOPs and validation documentation |

## 4. Metrics

| Phase | Leading metrics |
| :--- | :--- |
| A0 | Interviews done; LOIs or pilot commitments; prototype precision/recall; PII recall |
| A1 | Clinics live; suggested-reaction confirmation rate; reports drafted vs submitted; sponsor satisfaction |
| A2 | Paying sponsors; annual recurring revenue; clinics through referral; time from first signal to sponsor alert |
| B | 30-day logging retention; clinician "would use" rate; suspect list agreeing with patch tests |

## 5. Risks

| Risk | Mitigation |
| :--- | :--- |
| Drug-safety buyers are conservative and slow | Start with mid-size companies; pilot on one drug class; hire an ex-industry drug-safety advisor |
| Clinic data access | Free drafted reports plus benchmarks; batch export first; on-site agent for privacy-sensitive clinics |
| Extraction errors reach sponsors | Vet confirms every case; sponsors see confirmed and suspected cases separately; publish validation |
| SAVSNET or a practice-software vendor moves first | Partner early. Focus on the US, where no equivalent was found |
| Founder attention split | Track B capped at ~20% and manual until gate B4 |
| Reporting ethics and liability | Vets always review and submit. Legal review of the clinic data agreement and report-drafting role before A1 |

## 6. Parked (with revisit conditions)

| Parked item | Revisit when |
| :--- | :--- |
| Human-patient hub / provider feedback (doc 06) | Track B passes B4 **and** a clinician partner wants to prescribe the tracking |
| Human hospitals and clinics, HIPAA plane (docs 01, 03) | Track A has ≥3 paying sponsors and a human-side buyer asks for it |
| Standalone de-identification product (doc 07) | Never as a standalone. Only as part of the on-site agent |
| Human↔pet household linking (docs 04–06) | A grant or research partner funds it |

## 7. First two weeks

- [ ] Write a one-page pitch for drug-safety leads and a 10-question interview guide.
- [ ] Line up 10 outreach targets for drug-safety leads (LinkedIn, vet drug-safety conferences, advisor introductions) and 10 for independent vets.
- [ ] Recruit a vet advisor and a drug-safety advisor (advisory equity).
- [ ] Draft 50 synthetic vet notes with seeded reactions and test PII. Set up the repo scaffold for the prototype pipeline.
- [ ] Start the Track B self-test form and log daily. Book a dermatology visit to discuss patch testing.
- [ ] Email SAVSNET about collaboration.
