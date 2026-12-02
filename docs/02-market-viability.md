# Market Viability Assessment

_Assessment date: December 2026. Reviews [`01-platform-plan.md`](01-platform-plan.md)._

> **Note:** The viability percentages below are judgment calls. They weigh competition, buyer concentration and how hard the plan is to carry out. They are not the output of a quantitative model. Re-score them as the plan's assumptions are tested.

## Summary

| Scope | Estimated viability |
| :--- | :--- |
| Plan as written (vet + human, 16 months) | **~20–25%** |
| Narrowed to a veterinary-only wedge | **~35–40%** |

The technology is sound and the gap in US veterinary data is real. The business depends on one question: **will a handful of animal-health buyers pay for data from independent clinics, when Mars, IDEXX and pet insurers already hold large datasets?** Test that question before building the full platform.

---

## 1. Strengths

- **There is a real gap in US veterinary data.** The UK already pools primary-care vet records for research:
  - **VetCompass** covers roughly 1,800+ clinics and 15M+ animals.
  - **SAVSNET** covers 500+ practices.

  Both are academic, not commercial. The US has no equivalent covering independent clinics. The closest is the **Dog Aging Project**, which uses records that owners submit (~30,000 dogs).
- **Pets' shorter lives make patterns show up faster.** Multi-year disease patterns can be observed in less time than in human data.
- **The privacy architecture is credible.** The isolated PII vault, privacy-preserving record linkage (PPRL) and canary-based redaction testing in CI/CD meet what serious buyers expect.

## 2. Competitive Landscape (Veterinary)

| Player | What they hold | Threat |
| :--- | :--- | :--- |
| **Mars Veterinary Health** (Banfield, VCA, BluePearl, Antech) | Likely the largest longitudinal companion-animal dataset in the world, plus lab data | High: a potential buyer who also competes with you |
| **IDEXX** | Reference-lab data across most US clinics. Owns the ezyVet, Cornerstone and Neo practice-management systems (PIMS) | High: competitor *and* gatekeeper to clinic data |
| **Covetrus** | Pulse and Ascend PIMS, with built-in Vetlytics analytics | Medium–High: already offers benchmarking to clinics |
| **Pet insurers** (Trupanion, Nationwide, etc.) | Years of claims histories | Medium: likely buyers, but already hold their own data |
| **AI scribes / AI-native PIMS** (Scribenote, ScribbleVet, CoVet, Digitail, Lupa, Vetspire) | Already handle unstructured SOAP notes at the point of care | High: best placed to add a research-data product |
| **Academic networks** (VetCompass, SAVSNET, Dog Aging Project, VMDB) | Research datasets | Low commercially; strong partnership potential |

Recent funding shows money is flowing into the note-handling layer: Digitail raised a $23M Series B (Jan 2026), Scribenote $8.2M led by a16z (2024) and Lupa a $20M Series A.

## 3. Key Risks

| Risk | Why it matters |
| :--- | :--- |
| **Buyers are concentrated and partly self-supplied** | The natural buyers (Zoetis, Elanco, Boehringer, Merck Animal Health, IDEXX, insurers) are few, and several already hold internal data. |
| **PIMS gatekeepers** | The plan names ezyVet as an early connector, but IDEXX owns it. Vendors can limit export or price API access. |
| **AI scribes moving into this space** | Scribe vendors already sit on the notes. Building a dataset is a short step for them. |
| **"Zero HIPAA" overstates how easy vet data is** | Many US states have vet-client confidentiality laws that restrict releasing records without owner consent. Owner names and addresses fall under state privacy laws (e.g. CCPA/CPRA). The burden is lower than HIPAA, but not zero. |
| **Building two products at once** | Human data preparation is crowded (Datavant, John Snow Labs, Private AI, Tuva, plus TriNetX, Truveta, Epic Cosmos and nference). Pharma buyers want millions of patients. Building both planes in 16 months risks doing neither well. |
| **Cross-species linking conflicts with the privacy model** | Linking a pet to its owner's medical record needs a household-level PII match, which the vault is designed to prevent. Without consent-based linkage, "One Health" reduces to geography-level comparison. |
| **Weak reasons for clinics to join** | Timelines and benchmarks are already bundled free by PIMS vendors. A share of future data revenue is speculative. |

## 4. Recommendations

1. **Start with the veterinary market only.** Treat the human HIPAA plane as a future option, not part of the 16-month plan.
2. **Pre-sell before building.** Get an LOI from one animal-pharma, diagnostics or insurer buyer for a specific question (e.g. precursors of chronic kidney disease or of cancer in a given breed). Aim for this during Phase 0.
3. **Evaluate owner-submitted records ("PicnicHealth for pets").** Owners can request their pets' records. This gets around PIMS gatekeepers, solves consent and allows household-level linkage later.
4. **Partner rather than compete.** Candidates:
   - AI scribe vendors or independent PIMS (e.g. Shepherd) as data partners.
   - Vet schools as co-investigators on NIH/NSF One Health grants that fund the early dataset.
5. **Change the Phase 2 exit gate.** Use "first paid cohort/data engagement" as the primary gate and clinic count as secondary.

## 5. Assumptions to Test Next

- [ ] At least one buyer will commit an LOI or paid pilot for a defined cohort question.
- [ ] Independent clinics will share data for the value offered on day one (measure conversion in 5–10 discovery interviews).
- [ ] Export access from the target PIMS (Shepherd, Covetrus Pulse, ezyVet) is technically and contractually possible.
- [ ] Redaction on real (not synthetic) vet notes reaches ≥99% recall.
- [ ] State vet-record confidentiality rules allow the planned consent flow in the launch states.

## Sources

- [SAVSNET for veterinary practices](https://www.liverpool.ac.uk/savsnet/about/veterinary-practices/)
- [Using SAVSNET data for research](https://www.liverpool.ac.uk/savsnet/research/using-savsnet-data-for-research/)
- [VetCompass / Dog Aging Project comparison table (PMC)](https://pmc.ncbi.nlm.nih.gov/articles/PMC8300140/table/animals-11-01872-t001)
- [EMA presentation on veterinary big data](https://www.ema.europa.eu/system/files/documents/presentation/session-4-leveraging-unified-big-data-ai-n-kennedy_en.pdf)
- [Covetrus Vetlytics](https://software.covetrus.com/apac/veterinary-insights/article/announcements/vetlytics-business-intelligence-covetrus-ascend/)
- [Digitail × iVET360 benchmarking](https://digitail.com/blog/digitail-and-ivet360-team-up-to-turn-everyday-clinic-data-into-profitability-insights/)
- [Digitail $23M Series B (Vet Times)](https://www.vettimes.com/news/vets/international/digitail-announces-us23m-investment-funding)
- [Scribenote $8.2M raise](https://uwaterloo.ca/news/waterloo-startup-scribenote-secures-82-million-tackle-vet)
- [Lupa $20M Series A](https://www.cityam.com/?p=2366594)
- [Frontiers editorial on veterinary real-world data](https://www.frontiersin.org/journals/veterinary-science/articles/10.3389/fvets.2025.1745155/full)
