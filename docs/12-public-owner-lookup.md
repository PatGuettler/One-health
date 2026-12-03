# 12 · Public pet-owner lookup

**Question:** Should anyone be able to use the site, search a medicine or describe a problem ("my dog is vomiting and not drinking"), and see what happened to other animals?

**Answer:** Yes, as a free public page with firm limits. It shows **totals only**: no individual records, no clinics, places or dates, and no number under 11. **Warning signs come first.** The detailed, early signal view stays with the paying drug-safety customers and the clinics.

**Live now on real public data:** https://patguettler.github.io/One-health/owners/ uses about 1 million FDA dog adverse-event reports (openFDA). The clinic-data version (rates against comparable dogs) exists as code (`onehealth/owner.py`, `/api/owner/index`) but is no longer shown in the app, because unlabeled synthetic breed statistics could mislead owners. Turn it on once real clinic data flows.

### The live FDA version (what differs)

- **Reports, not rates.** FDA reports have no denominator, so the page compares *shares of reports* (a proportional reporting ratio). Example: a sign's share of a medicine's reports vs its share of reports for all other dog medicines, and a breed's share of reports with a sign vs its share of all dog reports.
- **Flag rule.** At least 1.5× and a 95% lower bound above 1. With a million reports almost any difference is statistically significant, so an effect-size floor is needed.
- **Medicines by active ingredient** (39 common ones), any product containing it. Brand names are search aids only. FDA redacts many brand names in the data.
- **15 owner-level signs** mapped to VeDDRA terms, plus pairs among the 8 most common, for breed patterns.
- Numbers under 11 and breeds with fewer than 500 dog reports overall are not shown.
- Known biases are stated on the page: under-reporting, reporting by popularity and time on market, indication bias (anti-nausea medicine with vomiting), and no proof of causation.
- Built by `scripts/build_fda_owner_data.py` into `site/owners/data/fda.json` (static, no server). Rebuild monthly.

## Why do it

| Benefit | Why it matters to the business |
| :--- | :--- |
| Owners find us | Owners search for things like "dog vomiting after [drug]". A trustworthy answer brings in organic traffic and builds the brand at no cost per user. |
| Clinics get a reason to join | "Your records help answer these questions" is a recruitment message clinics can share with clients. |
| Better visit preparation | The page ends with what to note for the vet: doses, dates and lot numbers. That information is usually missing when an owner calls. |
| Demand data | Search terms show which drugs and signs owners worry about. This is an early-warning feed for sponsors, as aggregate trends only. |
| Mission | Owners are the people the data is ultimately about. |

## Why limit it

| Risk | Guardrail |
| :--- | :--- |
| Re-identification: a rare breed + sign + drug in a small town can point to one animal | Totals across the whole network only. No region, clinic or date. Every published number is ≥ 11 (minimum cell size); smaller cells are removed **on the server** before the file is built, not hidden in the browser. |
| Owner panic or stopping a drug | "More than usual" appears only when the difference is statistically unlikely to be chance. Every medicine view says that most dogs had none of these and that owners shouldn't stop a medicine without their vet. |
| Delayed care | A red-flag check runs **before** any data. It catches signs like not drinking, blood, collapse, bloat, seizure, poisoning, pale gums or breathing trouble, puppies, and anything lasting more than a day, and it says "call your vet now". |
| Practising medicine without a vet–client–patient relationship | No diagnosis, no dosing advice, no "your dog has X". Wording is "vets recorded…", never "causes". Legal review before launch, per state. |
| Misread as causation | A rate after a dose is compared with similar check-ups without one, and the page says this shows what was recorded, not what caused it. |
| Sponsor and clinic relationships | Clinic contracts allow aggregate publication. Sponsor contracts say the public view is coarse and delayed, and that sponsors get the granular, early view. A new signal goes to the sponsor and regulator first. Public display follows confirmation and a fixed delay. |
| Trolls and scraping | A static precomputed file and no free-text storage by default. If search terms are logged, they are logged without IPs. |

## What the owner sees

**1. Medicine search** ("Meloxa")
- For each sign: *about X in 100 visits after a dose* vs *Y in 100 usual*, plus a "More than usual" or "About usual" label.
- Signs with fewer than 11 visits are counted as hidden, not shown.

**2. Symptom search** ("my dog is vomiting and not drinking")
- **Warning panel first.** "Not drinking" is a red flag, so the page says "Call your vet now" before showing any data.
- **How common it is:** *307 follow-up visits recorded vomiting: about 4.3 in 100 check-ups.*
- **Breed trends:** the breeds where it's recorded **more often than average**, with bars and a line marking the all-dog average. The rest sit in an "about average" group. If no breed passes the test, the page says so: *"No breed stands out: the differences are within what chance would give."* This matters because raw differences between breeds are mostly noise at these sizes, and sorting by raw rate would mislead.
- **Your breed (optional):** one line saying whether it's higher or about average.
- **Medicines given in the month before:** the share of these visits that came within 30 days of each medicine, vs that medicine's share of all check-ups, labelled "More than usual" when significant.
- **Combinations:** "vomiting + diarrhea" uses visits recording both. If fewer than 11 exist, the page says so and shows each sign on its own.
- **What to note for your vet:** onset, frequency, drinking/eating/peeing, every product in the last month with dose, date and lot, anything new, age, weight and breed, and photos.

**Understood phrases.** The page maps owner wording to the event vocabulary ("throwing up" → vomiting, "wobbly" → ataxia, "licking paws" → itching). It handles simple negation ("limping, not vomiting"), and the parsed terms are shown back as chips so the owner can see what was understood. Phrases with no network data ("not drinking") still trigger red flags.

## How "higher than average" is decided

- Population: follow-up visits (a prior visit 1–30 days earlier). This is the same comparator the signal analytics uses, so the numbers agree across views.
- **Breed:** the rate ratio of that breed vs all other breeds, with a 95% CI on the log scale. Shown as "more often than average" only if the lower bound is above 1 and both cells are ≥ 11.
- **Medicine before a sign:** the rate of the sign in visits 1–30 days after a dose vs visits without one, using the same test.
- **Medicine view:** reuses the sponsor signal flag (lower CI > 1, ≥ 3 cases), and shows only rows with ≥ 11 cases.
- With 12 breeds × 9 signs, some chance flags are expected. In production, add a false-discovery-rate correction and require the pattern to hold over two consecutive data refreshes before it shows publicly.

In the synthetic demo (4,000 dogs, 7,221 follow-up visits), the planted breed tendencies are flagged and the rest show as about average. The planted tendencies are French Bulldog and Labrador itching, Golden Retriever and German Shepherd limping, Dachshund wobbliness, German Shepherd diarrhea and Cavalier low energy. Seizures (74 visits) show no breed row because no breed reaches 11. That is the suppression working, and it is why a real network needs scale before this page is useful.

## How it fits the business (staged)

| Stage | What's public | Who pays |
| :--- | :--- | :--- |
| Now (pre-launch) | Concept page on synthetic data. Optionally, real public data: FDA CVM adverse-event reports via openFDA (counts, no denominator). | No one; marketing |
| Pilot | Aggregates from pilot clinics, refreshed monthly, delayed, coarse. An owner side-effect report form that goes to the owner's vet for confirmation. | Sponsors pay for the granular, early view |
| Scale | Breed × sign × medicine trends with FDR control; "share with my vet" export of the notes checklist | Sponsors and data licensing; owner page stays free |

The owner page is a **channel, not the product**. Don't sell owner data and don't show ads on symptom pages.

## Competition and alternatives

- **openFDA animal and veterinary adverse events:** public, free, has drug names and reactions, but counts only, no denominators, heavy reporting bias. Our difference: rates against comparable dogs, and breed context.
- **Symptom checkers, tele-vet services and AI chat:** answer "what could it be". They don't have network outcome data. Our difference: "what was recorded in thousands of real visits", and we send people to their vet rather than replacing them.
- **Animal poison control lines:** the right place for ingestion. The red-flag panel should link to them.
- **Breed clubs and owner forums:** rich but anecdotal.

## Metrics

- Share of searches that trigger a red flag, and click-through to "find a vet" or poison control.
- Owner → clinic referrals ("ask your vet if they're part of the network").
- Owner reports submitted, and the share confirmed by a vet.
- Zero re-identification incidents. Run quarterly small-cell and differencing audits on published files.
- Sponsor feedback: did owner-search trends lead or match a signal?

## Before going live

1. Legal review: veterinary practice act and telehealth rules, consumer-protection wording, clinic data-use terms.
2. A veterinary advisor signs off on every red-flag rule and every plain-language label.
3. A differencing check: two published files must not reveal a small cell by subtraction (fixed refresh schedule, rounding).
4. An accessibility and reading-level pass (aim for grade 6–8).
5. Clear labelling: "not a diagnosis", "patterns are what was recorded, not what caused it".

## Code

- `onehealth/owner.py`: `owner_index()` builds the single public JSON (aggregation, suppression, significance flags).
- `GET /api/owner/index`, exported to `site/app/data/owner.json`.
- UI: the `owners` tab in `onehealth/static/app.js` (query parsing, red flags, panels).
- Tests: `tests/test_owner.py`. They check that no number under 11 is published, that no identifiers appear, and that the planted breed and drug patterns are found.
