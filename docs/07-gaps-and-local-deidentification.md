# What's Actually Open, and Should We Sell Local De-identification?

_An honest reassessment after docs 01–06. Judgment-based; not yet validated with buyers._

## 1. Should we sell a local (on-premise) de-identification system to medical institutions?

**Not as a standalone product.** Sell what de-identification makes possible (a finished dataset, a compliance report, revenue from licensing data), with the scrubber built in as a component.

### Why a standalone scrubber is a weak business

| Issue | Detail |
| :--- | :--- |
| **Crowded and becoming a commodity** | John Snow Labs (on-prem and air-gapped), Azure Health Data Services de-identification, AWS Comprehend Medical, Google Cloud Healthcare API, Private AI, Tonic Textual, Oracle (RedactX inside Oracle Health), new AWS Marketplace entrants (e.g. NoteGuard, ClerkAI, both 2026), plus free open-source tools (Microsoft Presidio, Philter, OpenMed) |
| **Getting cheaper every year** | Each new open-weights model makes local, LLM-based redaction easier to build in-house |
| **Large institutions build their own** | Academic medical centers often assemble open-source tools themselves. Philter came out of UCSF |
| **Slow sales, high liability** | 12–24 month procurement cycles. If your tool leaks patient data (PHI), you're blamed |
| **No hard-to-copy advantage** | Redaction accuracy is a benchmark race, and large vendors publish their own benchmarks |

### Where local de-identification *does* still earn its place

- **Built into a product that produces an outcome**, e.g. an edge agent that turns a clinic's records into a ready-to-license or study-ready dataset, with the Expert Determination paperwork prepared.
- **Underserved segments:**
  - Veterinary clinics (no one serves them).
  - Small research teams and IRB-approved projects without engineering staff.
  - Small practices that want to license data to AI developers.
- **As the trust layer** for the products in section 2: clinics share data more readily when the raw data never leaves the building.

**Rule:** buyers pay for outcomes (revenue, compliance, finished datasets), not for redaction.

---

## 2. What's useful and *not* done yet

### Already done (don't build)

| Area | Who's there |
| :--- | :--- |
| Gathering a consumer's medical records in one place | ChatGPT Health + b.well, Apple Health Records, Google (via b.well) |
| Single-person eczema / symptom trackers | A dozen-plus apps (doc 05) |
| Standalone de-identification | See section 1 |
| Vet AI scribes and AI-native practice software | Scribenote, ScribbleVet, CoVet, Digitail, Lupa, Vetspire |
| Pet health record apps for owners | Several practice-software vendors' owner apps and standalone apps |

### Open gaps, ranked by how attractive they are

#### 1. Veterinary drug-safety monitoring from clinic notes (strongest)

- **The gap:** a SAVSNET study (UK) manually reviewed 10,565 vet records and found 827 suspected adverse drug reactions. **About 90% were never reported.** Work so far is academic: regex search plus manual review, and a 2025 proof-of-concept using language processing. No commercial US equivalent was found.
- **Why it's attractive:**
  - **A paying buyer with a mandatory budget.** Animal-health pharma companies (Zoetis, Elanco, Boehringer Ingelheim, Merck Animal Health) *must* monitor drug safety after launch. That's a compliance spend, not an optional purchase, which answers doc 02's riskiest assumption ("will buyers pay?").
  - **Uses the platform's core directly:** ingest vet notes, de-identify locally, extract events.
  - **Gives clinics a reason to join:** a "one-click adverse event report" that drafts the report for the vet. Today, reporting is tedious, and that's why it rarely happens.
  - Also useful to the FDA's veterinary center (CVM) and to vet schools.
- **Risks:**
  - Pharma safety teams are conservative and need validated methods.
  - Clinic data access is still required.
  - SAVSNET or a practice-software vendor could commercialize this first.

#### 2. Cross-brand, ingredient-level reaction surveillance for consumer products (cosmetics, household products, pet products)

- **The gap:** MoCRA (2022) now requires cosmetic companies to report serious adverse events to FDA within 15 business days, and FDA launched a public dashboard in Sept 2025. Existing tools (e.g. Registrar Corp's adverse event software) handle complaints **for one company**. Nobody appears to offer **consumer-sourced, cross-brand, ingredient-level** signal detection that covers people and pets.
- **Fit:** this is the eczema/household log (doc 05) and the ingredient graph (doc 04) with a business buyer.
- **Buyers:** brands and retailers (safety signals, reformulation), dermatology researchers, and possibly regulators.
- **Risks:** getting consumers to sign up costs money, and brands may resist a third-party signal that names their products.

#### 3. Clinician-ordered trigger tracking protocols

- Structured 2–4 week tracking protocols that a clinician prescribes, with results returned as a short summary (doc 06, Tier 4). Remote monitoring companies cover vital signs for chronic disease; **trigger-driven conditions** (eczema, migraine, GI, asthma) are poorly served.
- **Risk:** depends on whether it can be billed and whether clinicians adopt it.

#### 4. Linking human and pet records within a household

- Unique, but mostly of value for research and grants. Keep it as a long-term asset, not the business.

---

## 3. Recommendation

**Lead with veterinary drug-safety monitoring.** It's the most concrete gap found so far: unmet, measured (~90% under-reporting), and with a buyer whose budget is mandatory. It uses the local de-identification and note-extraction core as a component rather than as the product, and it builds the cross-clinic vet dataset the original plan wanted.

Keep the household / ingredient log (gap 2) as the consumer-facing companion. It shares the ingredient graph, and its strongest business buyers are brands under MoCRA, not consumers.

**Rough viability (judgment-based):** vet drug-safety wedge ~35–45%. This is the highest of the paths considered, because a buyer with a mandatory budget exists. Validate before building.

## 4. Validation steps (before writing product code)

- [ ] Interview 3–5 animal-health pharma safety (pharmacovigilance) leads: how do they get US clinic signals today, what would they pay for, and what validation do they need?
- [ ] Interview 5 independent vets: how often do they see suspected reactions, and would a one-click report tool get used?
- [ ] Prototype adverse-event extraction on synthetic vet notes (Phase 0 sandbox), measuring precision and recall against hand labels.
- [ ] Check FDA CVM adverse event submission formats and whether drafting reports for vets is feasible.
- [ ] Look into a partnership with SAVSNET / University of Liverpool rather than competing.

## Sources

- [John Snow Labs de-identification](https://www.johnsnowlabs.com/deidentification)
- [arXiv: Can zero-shot commercial APIs deliver regulatory-grade clinical de-identification?](https://arxiv.org/abs/2503.20794v2)
- [arXiv: RedactX (Oracle)](https://arxiv.org/html/2505.18380v2)
- [OpenMed (PyPI)](https://pypi.org/p/openmed)
- [SourceForge: on-premise de-identification tools (Feb 2026)](https://www.sourceforge.net/software/data-de-identification/on-premise)
- [SAVSNET: adverse drug reactions and drug safety](https://www.liverpool.ac.uk/savsnet/research/adverse-drug-reactions-and-safety)
- [Under-reporting of suspected ADRs in vet EHRs (PubMed 38441325)](https://www.pubmed.gov/38441325/)
- [Frontiers in Vet Science 2025: vet pharmacoepidemiology from EHRs](https://www.frontiersin.org/articles/10.3389/fvets.2025.1550468/full)
- [PMC: Developing EHRs as real-world data for vet pharmacoepidemiology](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC11996780/)
- [FDA: MoCRA](https://www.fda.gov/cosmetics/cosmetics-laws-regulations/modernization-cosmetics-regulation-act-2022-mocra)
- [Cooley: FDA cosmetic safety reporting dashboard](https://www.cooley.com/news/insight/2025/2025-09-22-with-launch-of-new-cosmetic-safety-reporting-dashboard-fdas-mocra-implementation-inches-forward)
- [DIA Global Forum: Cosmetovigilance under pressure (Feb 2026)](https://globalforum.diaglobal.org/issue/february-2026/cosmetovigilance-under-pressure-deadlines-data-and-trust/)
- [Personal Care Insights: Registrar Corp adverse event software](https://www.personalcareinsights.com/news/registrar-corp-sees-software-helping-cosmetics-industry-not-prepared-for-new-fda-adverse-event-reporting-requirements.html)
