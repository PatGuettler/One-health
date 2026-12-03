# Is There a Market? Track A Sizing (Vet Drug-Safety Signals)

_Supports [`08-execution-plan.md`](08-execution-plan.md). Figures are rough. The market reports cited are from commercial research publishers with varying methods, so treat them as directional._

## Short answer

**Yes, but it's a niche.** The market is real and budgeted, and there's a recent case that shows exactly why it's needed. On its own it's likely a **solid small business** (low tens of millions in revenue at maturity), not a venture-scale one. It becomes larger only if the same clinic data network expands into broader real-world evidence and commercial analytics.

---

## 1. Evidence the need is real

**Example: Librela (bedinvetmab), Zoetis's monoclonal antibody for dog osteoarthritis pain.**
- Approved in the US in May 2023.
- In Dec 2024, FDA's vet center (CVM) issued a "Dear Veterinarian" letter about reported neurologic signs, effects on muscles and joints, and deaths. FDA said the events were **not conclusively tied** to the drug and that **under-reporting was likely**.
- An independent study reported an increased reporting rate of musculoskeletal adverse events.
- Zoetis updated the label in early 2025 and said its own monitoring was consistent with FDA's data.

**What everyone lacked was a denominator:** how many dogs received the drug and how often each event actually occurred, compared with similar untreated dogs. Voluntary reports can't provide that. Clinic records can.

The manufacturer (to defend or adjust the label), regulators, vets and owners all want that answer. That's the product.

Supporting evidence:
- SAVSNET (UK) found that about 90% of suspected adverse drug reactions in vet records go unreported.
- Manufacturers are legally required to monitor safety after launch (21 CFR 514.80 for animal drugs; EPA for many flea/tick pesticide products; USDA for vaccines).

## 2. Market size (top-down)

| Measure | Estimate | Source quality |
| :--- | :--- | :--- |
| Global vet drug-safety market, 2025 | ~$0.9–1.1B | Several commercial reports; methods vary |
| Growth | ~12–14% a year | Same |
| North America share | ~42% → **~$0.45B** | Precedence Research |
| Mix | Mostly in-house staff and case processing. Outsourcing is the faster-growing segment | Grand View, Polaris |

Most of that spend goes on **processing cases** (intake, coding, regulatory submission), not on **detecting signals from real-world data**. A reasonable guess is that 10–20% goes to signal detection and real-world evidence. That gives **~$45–90M in North America** that this product could address directly.

## 3. Market size (bottom-up, US)

| Input | Assumption |
| :--- | :--- |
| Buyers | ~10 large and ~20 mid-size companion-animal drug/biologic companies, plus EPA flea/tick registrants |
| Realistic paying sponsors (5 years) | 10–25 |
| Price | ~$100k–$500k a year per sponsor (signal monitoring and rate reports for 1–3 products), plus one-off safety studies |
| **Revenue range** | **~$2–12M a year** from drug-safety monitoring alone |

For scale, Zoetis had ~$9.5B in 2025 revenue (about 70% from companion animals) and Elanco ~$4.7B. The buyers can afford this easily. The question is whether they *choose* to buy it.

## 4. Expansion: where the bigger market is

The same network of de-identified clinic records sells to budgets larger than drug safety:

| Expansion | Buyer | Why it matters |
| :--- | :--- | :--- |
| **Real-world effectiveness and label-expansion studies** | Animal-health drug companies (R&D and medical affairs) | Larger budgets than drug safety |
| **Commercial and market analytics** (treatment patterns, switching, uptake) | Drug companies (marketing) | Largest budgets. Vendor-neutral data across practice software systems is scarce |
| **Breed and condition risk models** | Pet insurers (Trupanion ~$1.4B revenue, others) | Pricing and underwriting |
| **Diagnostics performance and uptake** | IDEXX, Antech, Zomedica, etc. | Clinical evidence |
| **Consumer product reactions** (Track B) | Cosmetics, household and pet-product brands under MoCRA | Ingredient-level, cross-brand surveillance |
| **One Health research** | NIH, NSF, CDC, USDA grants | Funding for the human↔animal work |

Drug safety is the **way in**, because the budget is mandatory and the pain is urgent. It funds the clinic network, which then serves the larger expansion markets.

## 5. Competition in this niche

| Competitor | Threat | Our angle |
| :--- | :--- | :--- |
| **Mars Veterinary Health** (Banfield, VCA) | **High.** Has the largest single-owner clinic dataset and could sell rate studies to drug companies | Independent clinics across many practice software systems. A population that doesn't skew toward a single corporate chain's wellness-plan clients. Neutral |
| **IDEXX / Covetrus** (practice software owners) | Medium–High. Could mine their own customers' records | Cross-vendor coverage. Practice software vendors are cautious about monetizing clinic data |
| **Drug-safety service vendors and software** (case-processing outsourcers; Oracle Argus, ArisGlobal) | Low–Medium. They process reports; they don't generate real-world signals | Partner: feed them signals |
| **SAVSNET / VetCompass** (UK, academic) | Low in the US | Partner on methods; possible UK collaboration |

## 6. Verdict

| Question | Answer |
| :--- | :--- |
| Is there a need? | **Yes.** Mandatory budget, measured ~90% under-reporting, and a recent high-profile case (Librela) where missing rate data mattered |
| Is it big? | **No, not alone:** ~$45–90M addressable in North America; ~$2–12M a year realistic from drug safety in 5 years |
| Is it a good wedge? | **Yes.** Urgent, budgeted, defensible with cross-vendor data, and it builds the clinic network |
| Biggest market risk | Mars/Banfield or a practice software owner selling the same rate studies first |
| What would make it venture-scale | Expanding into real-world evidence, commercial analytics and insurer markets using the same network |

## 7. Questions for Phase A0 interviews

- [ ] Would rate data have changed how you handled a recent signal (e.g. a Librela-type situation)? What would it have been worth?
- [ ] Which budget would pay: drug safety, medical affairs, or commercial?
- [ ] Do you already buy clinic-record studies (e.g. from Banfield)? What's missing?
- [ ] What price range for ongoing monitoring of one product? For a one-off study?

## Sources

- [FDA Dear Veterinarian letter: Librela adverse events (Dec 2024)](https://www.fda.gov/animal-veterinary/product-safety-information/dear-veterinarian-letter-notifying-veterinarians-about-adverse-events-reported-dogs-treated-librela)
- [AAHA: FDA evaluation of Librela adverse effects](https://www.aaha.org/newstat/publications/fda-publishes-evaluation-of-adverse-effects-reported-for-canine-oa-treatment-librela)
- [AAHA: Librela label update](https://www.aaha.org/trends-magazine/publications/librela-update-changes-to-librela-label-from-zoetis/)
- [PMC: Librela adverse event reporting study](https://pmc.ncbi.nlm.nih.gov/articles/PMC12100767/)
- [Zoetis statement on Librela safety](https://news.zoetis.com/press-releases/press-release-details/2024/Zoetis-Statement-on-the-Safety-of-Librela/)
- [dvm360: FDA notifies veterinarians (Jan 2025)](https://www.dvm360.com/view/fda-notifies-veterinarians-of-adverse-events-linked-to-osteoarthritis-treatment)
- [Precedence Research: vet pharmacovigilance market](https://www.precedenceresearch.com/veterinary-pharmacovigilance-market)
- [Straits Research: vet pharmacovigilance market](https://straitsresearch.com/report/veterinary-pharmacovigilance-market)
- [The Business Research Company: vet pharmacovigilance](https://www.thebusinessresearchcompany.com/report/veterinary-pharmacovigilance-global-market-report)
- [Research Nester: vet pharmacovigilance](https://www.researchnester.com/reports/veterinary-pharmacovigilance-market/7172)
- [Grand View Research: vet pharmacovigilance](https://www.grandviewresearch.com/industry-analysis/veterinary-pharmacovigilance-market-report)
- [Polaris: vet pharmacovigilance](https://www.polarismarketresearch.com/industry-analysis/veterinary-pharmacovigilance-market)
- [Zoetis FY2025 results](https://investor.zoetis.com/news/news-details/2026/Zoetis-Reports-Fourth-Quarter-and-Full-Year-2025-Results/default.aspx)
- [GlobalPETS: pet health company revenues FY2025](https://globalpetindustry.com/news/pet-health-companies-register-surge-in-revenue-in-fy2025)
