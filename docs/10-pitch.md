# One Health Signals: Pitch

_Working name. Product: veterinary drug-safety signals from clinic records (Track A in [`08-execution-plan.md`](08-execution-plan.md))._

## Mission

**Make every animal's medical record count toward safer medicines, without exposing anyone's identity.**

## One-liner

One Health Signals turns the notes vets already write into real-world drug-safety evidence. It catches the ~90% of suspected side effects that never get reported and gives drug-safety teams actual event **rates**, not just a trickle of reports.

## The why

Animals can't describe side effects. Owners rarely connect a new symptom to a drug given two weeks earlier, and vets are too busy to file reports. So most harm from veterinary drugs is written down in a chart somewhere and never counted.

In late 2024 FDA warned vets about neurologic signs, other side effects and deaths reported in dogs given Librela, a widely used arthritis drug. FDA said the link wasn't proven and under-reporting was likely. A drug company, a regulator, thousands of vets and millions of owners were all asking the same question: **how often does this actually happen?** Nobody could answer it, because voluntary reports have no denominator.

The data that answers it already exists, in clinic records.

## The problem

| Who | Pain today |
| :--- | :--- |
| **Drug-safety (pharmacovigilance) teams** | Legally required to monitor safety after launch, but they only see voluntary reports. ~90% of suspected reactions go unreported. Without a denominator they can't tell a real signal from noise, so they react late or overreact |
| **Vets** | Reporting is tedious: forms, phone calls, digging through charts. Most suspected reactions stay in the note |
| **Regulators** | Decide on labels and warnings from incomplete, biased voluntary reports |
| **Owners and pets** | Carry the risk of slow detection, and lose trust when safety questions go unanswered |

## The solution

1. **Ingest** the records clinics already keep: notes, patients and every dose from billing/prescription lines.
2. **Protect:** identities go to an isolated vault. Notes are redacted and dates shifted. Microchips are hashed so the same animal links across clinics.
3. **Detect** side effects mentioned in notes, ignoring "no vomiting", "monitor for…" and old history, and link them to doses in the prior 30 days.
4. **Confirm:** the vet reviews each suspected case in seconds and gets a drafted report to submit.
5. **Measure:** event rates after each product, compared with similar animals that weren't dosed. Signals are flagged with confidence intervals and broken down by lot.

## Selling points

### For drug-safety teams (the buyer)
- **Rates, not just counts.** Every dose is recorded, so you get the true denominator voluntary reports can't provide.
- **Earlier and more complete detection.** You see suspected cases that would never have been reported.
- **Vet-confirmed cases.** Each case is reviewed by the treating vet, with the exact source sentence attached.
- **Lot-level breakdown.** Separate a product problem from a manufacturing-batch problem.
- **Across practice software and independent clinics.** A neutral view no single software vendor or corporate chain provides.
- **Comparison built in.** Background rates from comparable undosed animals, with confidence intervals.
- **Privacy by design.** You never receive an identity. Re-identification is only possible at the clinic, and every lookup is audit-logged.

### For vets and clinics (the data partner)
- **One-click drafted reports.** The tedious part is done for you; you review and submit.
- **No new data entry.** It works from notes you already write.
- **Your data stays yours.** Identities never leave your control. You can opt out at any time.
- **Free,** plus practice-level benchmarks.
- **A real contribution** to safer drugs for your patients.

### For regulators and researchers
- Population-level safety evidence with denominators, and a validated, transparent method.

## Proof points in the demo

Measured on synthetic data. Real-world numbers must be validated.

| Claim | Demo result |
| :--- | :--- |
| Finds the side effects mentioned in notes | ~92% recall, ~94% precision (rule-based baseline) |
| Recovers true signals | All 9 planted product–event signals flagged, plus 1 chance flag (Flexumab vomiting) among the 36 non-planted pairs. That's expected when testing 45 pairs; production adds multiple-testing control and vet/safety-team review of every flag |
| Doesn't cry wolf | The negative-control product shows no signal |
| No identity leaks | 0 leaks across ~19,400 known identifiers scanned in the analytics store |
| Links across clinics | ~220 animals matched across two clinics by hashed microchip |
| Tamper-evident audit | Hash-chained log of every identity lookup |

## 5-minute demo script

1. **Overview (30 s):** "90% of suspected reactions never get reported. Here are six clinics, 4,000 dogs and 4,600 doses. That last number is the denominator nobody has today."
2. **Privacy (60 s):** "Left is the raw note at the clinic; right is what we store. Names, phones, addresses, microchips and vets are gone. Dates are shifted per animal, so intervals stay true."
3. **Vet review (90 s):** Pick a high-confidence case. "The vet sees their own patient, with the sentence that triggered it. Confirm, pick an outcome, and here's the drafted report. Ten seconds instead of twenty minutes."
4. **Sponsor signals (90 s):** Open Flexumab. "Ataxia after dosing is several times background, and the confidence interval excludes 1. Here are the de-identified, vet-confirmed cases and the lot breakdown." Then open Dermumab: "No signal. We don't flag everything."
5. **Optional, pet owners (30 s):** type "my dog is vomiting and not drinking". "Warning signs first. Then breed trends and medicines that came before it, as totals only. This is how owners find us, and every search tells us what they worry about."
6. **Close (30 s):** "In a Librela-type situation, this is the answer everyone was missing. We'd like to pilot on one of your products."

## Objections and answers

| Objection | Answer |
| :--- | :--- |
| "Clinic notes are messy; your extraction will be wrong." | Every case is vet-confirmed before it counts. We publish precision and recall on labelled real notes and show you confirmed and suspected cases separately |
| "Correlation isn't causation." | Agreed. This is a screening signal with a comparison group and confidence intervals, built to show you where to look sooner. Causality assessment remains yours |
| "Banfield/Mars already has data." | One chain's population, one software system. We cover independent clinics across many systems: a different population and an independent check |
| "Will clinics really share data?" | They get drafted reports and benchmarks free, and identities never leave their control. Pilots start with export uploads, with no integration needed |
| "How do we use this in regulatory work?" | Validated method documentation, audit trail and data lineage, with sponsor-specific quality agreements as we scale |
| "Privacy and liability?" | Isolated vault, de-identified analytics tier, automated leak tests on every release, clinic-only re-identification, hash-chained audit log |
