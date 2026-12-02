# Strategy: Maximizing Usefulness and Uniqueness

_Builds on [`02-market-viability.md`](02-market-viability.md) and [`03-hospitals-and-clinics-expansion.md`](03-hospitals-and-clinics-expansion.md)._

## Core principle

- **Usefulness** means the platform does a job someone would pay for *today*, inside their existing workflow.
- **Uniqueness** means it builds a data asset that Mars, IDEXX, insurers and PIMS vendors *structurally cannot* build themselves.

The best features do both. Every time a clinic or owner uses a tool to get its job done, the dataset grows in ways competitors can't copy.

---

## 1. Usefulness: workflow tools that collect the data as a side effect

Don't ask clinics to "contribute data." Give them tools they'd use anyway. Each use quietly produces the data and the cross-clinic link.

| Tool | Pain it solves | Data it produces as a side effect |
| :--- | :--- | :--- |
| **Referral packet builder** | General-practice vets spend time assembling history for specialists, and specialists receive messy faxes and PDFs | A **linked record between the general practice and the referral hospital**. This joins early signals to confirmed diagnoses (see doc 03) |
| **Records transfer between clinics** | Pets switch clinics when owners move or change vets. Record requests are slow and manual | The **full prior history** arrives and is matched to the same pet, giving years of history from one event |
| **Pre-visit chart summary** | Vets have seconds to review long histories. Each summary cites the source note it came from | Notes structured into events, validated by the clinician who uses the summary |
| **Owner-facing pet health record app** | Owners hold records scattered across clinics and want reminders and portability | **Owner consent** for research and recontact, plus owner-reported symptoms between visits |

## 2. Uniqueness: assets competitors structurally can't build

Ranked by how hard each is for incumbents to copy.

1. **Household-linked, consented One Health cohort.** Pet records and the owner's own records (via patient right of access), linked under explicit consent in the vault. No vet incumbent holds human data, and no human incumbent holds pet data.
2. **Environmental exposures, computed privately.** Inside the vault boundary, join household location to public exposure data: air quality, wildfire smoke, water quality, pesticide and lawn-chemical use, radon, heat. **Release only the computed exposure measures, never the location.** Pets as early-warning "sentinels" for shared exposures is the scientific heart of One Health.
3. **A living cohort you can contact again (the recontact gateway).** Retrospective records are a commodity. Being able to invite consented owners into prospective studies, trials and sample collection is what buyers pay the most for.
4. **Linkage across PIMS vendors and independent clinics.** IDEXX and Covetrus each see only their own customers. A neutral layer that links across vendors, and across general practices and referral hospitals, is something no single vendor offers.
5. **Signals from notes that never get coded.** Behavioral changes, intermittent symptoms and owner-reported complaints buried in free text. Lab data (IDEXX) and claims data (insurers) never capture these.
6. **A cross-species concept map.** Map veterinary terms (VeNom, SNOMED veterinary extension) to human terms (SNOMED CT, ICD-10). **Publish it openly** to become the reference standard and earn academic credibility.
7. **Optional richer data (later).** Owner-consented genotype data (breed-DNA test partners), activity-collar data for pets and human wearable data. Add only once the core cohort exists.

## 3. Focus: pick 1–2 flagship diseases

A dataset that is "broad but shallow" is neither useful nor unique. Choose flagship conditions that:

- (a) occur naturally in both species,
- (b) plausibly share household or environmental drivers, and
- (c) have identifiable buyers.

| Candidate | Shared-environment angle | Buyers | Time to signal |
| :--- | :--- | :--- | :--- |
| **Allergy / atopic dermatitis** | Shared allergens, housing, climate | Animal-health pharma (dermatology is a major category), human allergy/immunology (already a target vertical) | Fast |
| **Lymphoma and bladder cancer** | Published research links lawn chemicals and herbicides to cancer in dogs | Oncology researchers, diagnostics, insurers, NIH/NCI comparative oncology | Medium |
| **Obesity / diabetes** | Shared household diet and activity | Pet-food companies, pharma, insurers | Medium |
| **Cognitive decline** (canine cognitive dysfunction ↔ dementia) | Aging, exposures | Neurology researchers, grant funders | Slow on the human side |

**Recommendation:** lead with **allergy/dermatology**, which has fast signals and buyers on both sides, and run **cancer plus environmental exposure** as the flagship for research and grants.

## 4. Products buyers will pay for (built on the above)

- **Natural-history datasets** for each flagship condition (breed, age of onset, precursors, progression).
- **Drug-safety monitoring after launch:** detect adverse events for newly launched vet drugs across clinics, from note-derived signals.
- **Trial recruitment and external control arms** for vet drug and device studies, using the recontact gateway.
- **Breed risk and early-detection models** for insurers and diagnostics companies.
- **One Health sentinel surveillance** for public-health agencies and researchers (zoonoses, environmental toxins), mainly grant-funded.

## 5. Trust as a differentiator

Uniqueness is fragile if trust breaks. Make privacy and quality visible:

- Every extracted event cites the source sentence it came from (auditable).
- Publish redaction recall and extraction accuracy metrics for each release.
- Show clinics and owners a clear consent and recontact ledger: who asked, what was approved.
- Environmental joins and household linkage happen only inside the vault. Analysts never see locations or identities.

## 6. Next actions

- [ ] Add the **referral packet builder** and **records transfer** to the Phase 1 scope as the primary clinic-facing features.
- [ ] Choose a flagship condition (proposed: allergy/dermatology). Run 3–5 buyer interviews (animal-health pharma dermatology teams, insurers).
- [ ] Draft the household consent model and the design for computing exposures inside the vault.
- [ ] Prototype a draft vet↔human concept map for the flagship condition.
- [ ] Identify one vet school partner for a One Health grant application (cancer plus environment).
