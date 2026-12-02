# Concept: Household Exposure & Symptom Log (Cross-Domain)

_Builds on [`04-usefulness-and-uniqueness.md`](04-usefulness-and-uniqueness.md): household cohort, environmental exposures, allergy/dermatology flagship._

## The problem

A parent of a child with eczema (atopic dermatitis) suspects many triggers, such as bath soap, bandages, paint and food, but can't tell which one matters. Flares are often **delayed** (contact allergy can appear 24–72 hours after exposure). They are **multi-causal**: irritants, allergens, dry air, heat, sweat and infection can all play a part. And the culprit is usually **an ingredient, not a product**.

Dogs and cats get atopic dermatitis too, often from the same household exposures (dust mites, detergents, cleaning products, new flooring or paint).

## The idea

A household app where anyone can log **anything**: contact, food, products, environment and symptoms, for every person **and pet** in the home. Users don't need to decide what's relevant. The system works out which entries matter, and logging "nothing changed" is useful too.

This becomes the **front door** to the consented household cohort in doc 04. It gives families a reason to join on day one, without waiting for clinic integrations.

---

## 1. Competitive reality: single-person trackers are crowded

As of late 2026 the App Store has many eczema trackers: EczemaLess, Flara, Skintrics, Eczemate, Aureya, Salvora, Exemio, FlareLog, Skinote and others. Most offer:

- product and ingredient scanning,
- flare photos,
- AI-generated "trigger" correlations, and
- doctor-ready reports.

**A standalone eczema diary is not unique.** Building one alone would put this project in a crowded, low-moat consumer category.

## 2. What would be unique

| Differentiator | Why single-person trackers can't easily copy it |
| :--- | :--- |
| **Household graph (people + pets)** | One exposure, such as a new detergent, carpet cleaner or paint job, is logged once and applies to everyone it touched. Flares in a child *and* the dog after the same exposure are a far stronger signal than either alone |
| **Ingredient knowledge graph** | Break every product into ingredients and known allergens. The real culprit can be one ingredient shared across "unrelated" products. Example: the preservative methylisothiazolinone (MI) can appear in soaps, wet wipes and water-based paints, and bandage adhesives can contain rosin (colophony) or acrylates |
| **Passive environmental context** | Humidity, temperature, pollen, air quality and wildfire smoke come in automatically from location. The location is processed inside the vault and only computed measures are stored, so no manual logging is needed |
| **Link to clinical records** | Patch-test results, prescriptions and dermatologist or vet notes come in through the platform's ingestion engine. This connects diary signals to confirmed diagnoses |
| **Pooled, consented population signal** | One family's diary is noisy. Thousands of families with opt-in pooling can confirm or rule out ingredient–flare associations. This is the research dataset |
| **Cross-species** | The same ingredient graph covers pet shampoos, pet foods (protein sources) and household products. No human or vet player has this |

## 3. Product design

### Capture (must take seconds)
- **Barcode or photo of the label** → product → ingredients (seed from open product databases such as Open Food Facts / Open Beauty Facts, plus manual entry).
- **Quick tags and voice notes:** "new paint in bedroom", "swimming", "ate strawberries", "Band-Aid on knee".
- **Skin photo plus a severity score:**
  - People: a weekly standard eczema questionnaire (POEM, Patient-Oriented Eczema Measure) plus a daily itch score.
  - Pets: a standard owner-rated itch scale.
- **"Nothing new today"** with one tap. Negative and boring days are data too.
- **Per-member tagging:** who was exposed (child, parent, dog).

### Analysis
- **Time-lag-aware correlation:** test exposure windows of 0–6 hours (irritant/food), 24–72 hours (contact allergy) and multi-day (environment).
- **Suspect list with confidence levels**, at ingredient level, with plain-language explanations of *why* something is suspected.
- **Structured self-tests** for low-risk items, e.g. swap the soap to a fragrance-free, preservative-limited one for two weeks and compare.
  - **Never** suggest food elimination for children without a clinician. Restrictive diets in children carry nutrition and allergy risks.
- **Doctor or vet report:** a timeline plus a suspect-ingredient list to bring to a dermatologist, allergist or vet. This includes preparing for **patch testing**, the clinical standard for identifying contact allergens.

### Pooled insights (opt-in)
- "Families with similar profiles who removed X saw…" (only shown with enough users and appropriate caveats).
- Pooled data feeds the allergy/dermatology flagship datasets in doc 04.

## 4. Positioning and guardrails

- **Medical claims:** keep the app a **tracking and insight tool** ("suspects to discuss with your doctor"), not a diagnostic. Diagnostic claims could bring FDA medical-device (Software as a Medical Device) regulation.
- **Privacy:** HIPAA doesn't apply to a consumer app, but consumer health-data laws do:
  - the FTC Health Breach Notification Rule,
  - state laws such as Washington's My Health My Data Act, and
  - COPPA considerations for children's data (accounts are parent-managed).
- **Business model:** no ad-based monetization of health data. Use explicit, granular consent for research pooling and for being contacted again.
- **Architecture:** reuse the vault. Household location and identities stay in the vault, and analysts see only tokens and computed exposure measures.

## 5. How it fits the roadmap

| Phase | Addition |
| :--- | :--- |
| Phase 0–1 | Prototype the household log for **eczema / atopic dermatitis** (people + dogs). Recruit 50–200 families. Validate whether people keep logging and whether the suspect lists are useful |
| Phase 1–2 | Ingredient knowledge graph v1. Automatic environmental context. Doctor/vet report export |
| Phase 2 | Link to vet clinic records (dog dermatology visits) via the platform. Opt-in research pooling |
| Phase 3+ | Link human records via patient right of access / FHIR (patch tests, prescriptions). Products sold to dermatology pharma and insurers |

## 6. Open questions to validate

- [ ] Will parents log for 4+ weeks? Measure how many are still logging at day 7, day 30 and day 60.
- [ ] Do households with both a child with eczema and an itchy pet join at a higher rate (the One Health hook)?
- [ ] Do suspect lists agree with patch-test results when those are available?
- [ ] Will dermatologists and vets accept the exported report? (Interview 5 of each.)
- [ ] What is the minimum pooled cohort size for useful ingredient-level signals?

## Sources

- [EczemaLess](https://apps.apple.com/app/id1464477139)
- [Flara](https://apps.apple.com/app/id6763494466)
- [Skintrics](https://apps.apple.com/us/app/id6762195789)
- [Eczemate](https://apps.apple.com/app/id6759606605)
- [Aureya](https://apps.apple.com/app/id6757940854)
- [Salvora](https://apps.apple.com/app/id6768401099)
- [Exemio](https://apps.apple.com/app/id6757302855)
- [FlareLog](https://apps.apple.com/app/id6757834180)
- [Skinote](https://apps.apple.com/app/id6782466803)
- [Eczema Flare & Itch Tracker](https://apps.apple.com/app/id6766493728)
- [Eczema Tracker゜](https://apps.apple.com/app/id6745561801)
