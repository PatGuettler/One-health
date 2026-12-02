# Expansion Analysis: Adding Hospitals and Small Clinics

_Question: would supporting hospitals and small clinics make the platform more useful?_

## Short answer

**Yes, it makes the data more useful. It only makes the business more viable if you add them in the right order.**

Hospitals and small clinics hold different parts of a patient's history:

- **Small and primary-care clinics** hold the early, low-level signals: the "intermittent headaches for a decade" in the plan's example.
- **Hospitals** (especially specialty and emergency hospitals) hold the confirmed diagnoses and outcomes those signals lead to.

You need both to find early warning signs. A dataset with only one side shows either symptoms with no outcome or outcomes with no history.

The risk lies in cost and focus. Each new provider type adds integration, compliance and sales work before it adds revenue.

---

## 1. Veterinary side: hospitals are the strongest addition

| Provider type | Why it helps | Difficulty | Recommendation |
| :--- | :--- | :--- | :--- |
| **Independent general practices** (current plan) | Lifelong primary-care history, early signals | Low–Medium | Core: keep |
| **Independent specialty and emergency hospitals** (oncology, neurology, internal medicine, ER) | Hold the confirmed diagnoses (cancer, neurologic disease, kidney failure) that general practices refer out. Linking them shows what preceded a diagnosis | Medium: fewer sites, richer records, often different PIMS | **Add in Phase 1–2.** Highest value per integration |
| **University veterinary teaching hospitals** | Detailed diagnostic workups. Research-minded partners. Access to grant funding | Medium: institutional agreements, but aligned incentives | **Add as research partners early.** Co-investigators on One Health grants |
| **Corporate-owned hospitals** (BluePearl, VCA, etc.) | Large volume | Very high: owners have their own data strategy | Avoid. Approach only as buyers or partners |

**Why this matters:** referral hospitals hold the outcome that makes primary-care history worth buying. A buyer asking "what preceded lymphoma in Golden Retrievers?" needs the general-practice timeline *and* the specialty diagnosis. Linking the two across clinics is the core job of the plan's PPRL token. Referral linkage is one of the clearest early uses for it.

## 2. Human side: small clinics yes (later), large hospitals no (for now)

| Provider type | Why it helps | Difficulty | Recommendation |
| :--- | :--- | :--- | :--- |
| **Large health systems / academic medical centers** | Huge volume, rich outcomes | Very high: 12–24 month procurement. Often already in Epic Cosmos, TriNetX or Truveta | **Avoid.** That's where the incumbents are strongest |
| **Independent / unaffiliated community and rural hospitals** (incl. critical access hospitals) | Often on non-Epic EHRs (Meditech, Oracle Health, TruBridge) and left out of big consortia. Serve stable rural populations who also own pets, which suits One Health geography | High: HIPAA, BAAs, security reviews, thin IT staff | **Possible later lane** (Phase 4+), via the edge sanitization container |
| **Small independent primary-care and specialty clinics** | The decades-long primary-care histories the plan's dementia example depends on | High per clinic (HIPAA), and each clinic is small | **Phase 3–4**, after the veterinary product proves out. Bundle many clinics through an EHR vendor or a management services organization (MSO) rather than signing them one by one |

### Changes since the original plan that make human ingestion easier

- **Certified EHRs must support FHIR bulk export** (US Cures Act rules). Small clinics on athenahealth, eClinicalWorks, NextGen and similar systems can export standard data, so the plan's FHIR R4 connector covers many of them with one integration.
- **TEFCA / QHIN networks** are maturing as a nationwide exchange route. Treat this as something to watch rather than a dependency.
- **Patient right of access** lets individuals pull their own records into an app. This is the route PicnicHealth and Citizen Health use.

## 3. The real One Health unlock: households, not institutions

Adding more hospitals and clinics doesn't solve the plan's hardest problem: **linking a pet to the people it lives with without breaking the privacy model.** Institution-by-institution ingestion only allows geography-level comparison.

A **consent-based household enrollment model** solves it:

1. A pet owner enrolls through an app and consents for themselves and their pet.
2. Pet records are pulled from vet clinics and hospitals. The owner's own records are pulled through patient right of access.
3. The vault stores the household link under explicit consent. Analysts see only a household token.

This gets around both gatekeepers: PIMS vendors and hospital procurement. It creates a dataset incumbents can't easily copy, and it reuses the plan's existing vault and PPRL design.

## 4. Effect on viability (judgment-based)

| Change | Effect on viability | Rationale |
| :--- | :--- | :--- |
| Add independent vet specialty/ER + teaching hospitals | **+5 pts** (vet-only path → ~40–45%) | Supplies the outcomes buyers pay for. Few sites, high value |
| Add large human hospitals early | **−5 to −10 pts** | Heads straight into incumbents, long sales cycles, early HIPAA spend |
| Add small human clinics in Phase 3–4 via FHIR + edge agent | **Neutral to +** | Valuable once the vet product works; a distraction before then |
| Pilot consent-based household enrollment | **High upside, unproven** | The only path to true cross-species linkage. Test with a small cohort |

## 5. Suggested roadmap changes

- **Phase 1:** Add 1–2 independent vet specialty/referral hospitals as design partners alongside the general practices. Sign one vet school as a research partner.
- **Phase 2:** Show linkage from general practice to referral hospital as the first paid cohort use case.
- **Phase 2–3:** Pilot household enrollment with 50–200 consenting owners (pet records first, the owner's own records second).
- **Phase 3–4:** Human small clinics and unaffiliated community hospitals through FHIR bulk export and the edge container. Large health systems remain out of scope.
