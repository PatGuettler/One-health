# 15 · Business plan: how this makes money

**One line:** veterinary organizations connect once and change nothing. Their records produce drug-safety signals that drug makers pay for. Their clients pay for a pet-health add-on, and the organization keeps most of that. A free public product-safety search builds trust and brings in owners.

Visual version: [site/how](../site/how/index.html) (Data, Money and People views). Earlier sizing: [09](09-market-sizing.md). Architecture: [11](11-architecture-and-deployment.md). Reporting: [14](14-clinic-agent-and-reporting.md).

> **Every number below is an assumption to test, not a finding.** The validation plan in section 7 says how each one gets checked.

---

## 1. What we sell, and to whom

| Customer | What they get | Who pays | Notes |
| :--- | :--- | :--- | :--- |
| **Veterinary organization** (independent clinic, group, corporate network) | Private hosted space, connections to its existing systems, the vet review queue, reports filed for its vets, user management, the owner add-on | **Nobody: free to the organization** | They earn money instead (sections 2b and 2c) |
| **Pet owners and caregivers** of that organization | "Pet Health Watch": their pet's medicines and reactions, alerts when a product their pet takes gets a new official notice, a way to report problems, sharing with a sitter | Owner, monthly or yearly | Sold under the organization's name; the organization sets the price |
| **Drug makers** (pharmacovigilance and safety teams) | De-identified signals and rates for their products and competitors, vet-confirmed reports, co-medication-adjusted rates | Maker, annual subscription | Main revenue |
| **Anyone** | Product safety search: FDA approval status, EPA registration, label warnings, official notices, FDA report counts | **Free, no ads** | Trust and owner acquisition |
| **Later:** insurers, researchers, regulators | Studies and aggregate data | Per study | Not before we have enough data |

## 2. Revenue streams

### a. Drug-maker subscriptions (main revenue)
- About **$100k–$500k a year per sponsor**: ongoing monitoring of 1–3 products, plus one-off safety studies (see [09](09-market-sizing.md)).
- Why makers pay: they must monitor safety after approval, and today they get spontaneous reports with no denominator. We give them reactions **per 1,000 animals treated**, adjusted for co-medication, from records, along with reports a vet has already checked.
- What they never get: pet names, owner names, contact details, clinic-level free text. See [privacy](../site/privacy/index.html).

### b. Owner add-on, "Pet Health Watch" (vets earn from this)
- The organization sets the price; the default is **$4.99 a month per pet** (or **$49 a year**).
- **70% goes to the organization, 30% to us.** We handle billing, receipts, refunds and support.
- Payments run through **Stripe Connect**:
  - Each organization is a connected account.
  - We charge the owner and send the organization its 70% automatically.
  - Stripe Tax handles sales tax.
  - Organizations never handle card data.
- Card fees are high on small charges: about $0.44 on $4.99. **Push yearly billing**, and bill one household for all its pets in one charge.
- Practice-act guardrail: the add-on shows the pet's own record and official public data. It does not give diagnoses or treatment advice, and it sends owners back to their vet.

### c. Data share to organizations (vets earn from this too)
- When an organization opts in to sharing de-identified data with makers, it gets **a share of data revenue**: for example **$15 per vet-approved report**.
- It is paid from sponsor revenue and shown on the organization's dashboard.
- This pays the vet for the one tap of review we ask for, and keeps the review queue worth doing.
- Organizations can switch it off at any time. FDA reporting stays on either way.

### d. Setup (optional)
- **Pilot organizations: free.**
- Later: about **$1,500 per location**, one time, waived with a yearly add-on or data-sharing commitment.
- Corporate groups with 50+ locations get custom pricing; their IT usually wants SSO, audit exports and their own data region.

### e. Public search: free on purpose
- No ads, no sponsored results, no affiliate links. The moment a maker can pay to change what owners see, the product loses its value.
- It brings owners in: "Check a product" → "Your vet offers Pet Health Watch" → the owner signs up through their own organization.

## 3. How an organization joins (little to no overhead for vets)

1. **Sign:** the organization signs a data agreement and names an admin.
2. **Connect** (our team works with their IT or systems admin):
   - Cloud practice software: an API key or a vendor-approved integration, read-only.
   - An office server: a small read-only agent, or a nightly export to a folder we pick up.
   - Labs and pharmacy: existing feeds.
   - Data arrives **every night**. Nothing changes for vets or front desk.
3. **Users:**
   - The admin invites staff or turns on SSO (Microsoft or Google).
   - Roles: admin, IT, vet.
   - Works on any device: laptops, iPads, phones.
4. **Turn on the add-on:** the admin sets a price, and clients are invited through the organization's usual reminders and emails.
5. **Vets** see a short queue: one card per animal per day. They tap Related or Not related for each medicine and reaction, and the report is filed for them.

**The organization owns its space:** it manages users, chooses what is shared, can export everything, and can delete its data (deletion needs two admins to confirm).

**Hosting:** we run it in the cloud, with one isolated space per organization and encryption keys per organization. This works because vets use many devices and much of their software is already in the cloud. Large groups can choose their own region, or run the space in their own cloud account.

## 4. Illustrative unit economics (assumptions)

**One mid-size clinic**
- About 2,500 active patients.
- 5% of patients enrolled in the add-on: **125 pets**.

| Line | Per month | Per year |
| :--- | ---: | ---: |
| Add-on gross (125 × $4.99) | $624 | $7,485 |
| → to the clinic (70%) | **$437** | **$5,240** |
| → to us (30%) | $187 | $2,245 |
| Card fees (monthly billing; less if yearly) | −$55 | −$660 |
| Hosting and support cost to us (estimate) | −$100 | −$1,200 |

So the clinic earns about **$5,000 a year from the add-on, for no new work**. Data share ($15 per approved report, if the clinic opts in) comes on top, but it is not a target: client reports wait in the vet's queue and get looked at when the vet has time. We never set a review quota or plan revenue around one. On the add-on alone, we roughly break even per clinic. **Profit comes from drug makers**, whose data gets better with every clinic that joins.

**Scale scenario (year 3, assumption):** 300 locations, 4 sponsors.

| Stream | Per year |
| :--- | ---: |
| Sponsor subscriptions (4 × ~$250k) | $1.0M |
| Add-on, our 30% net of fees (300 × ~$1.6k) | $0.5M |
| Setup fees (100 new locations × $1.5k) | $0.15M |
| **Revenue** | **~$1.65M** |
| Paid out to organizations: add-on 70% plus data share | ~$2.1M |

Organizations collectively earn more than we keep from them. That's the pitch to vets, and it keeps them connected.

**What makes the data worth paying for:** enough treated animals per product to show a rate. Very roughly, makers start caring at about 100–200 locations, and a common product then has thousands of treated animals a month. **That's the number to reach first.**

## 5a. Phase 1: public data in, reports out (start here)

No clinic setup, no practice software, no clinic records. The site's "How it works" page shows this flow.

1. **Pull:** public FDA data (animal drug reports and labels) and EPA data (pesticide labels such as flea collars and spot-ons).
2. **Link:** one record per product, animal type, breed and reaction.
3. **Search:** anyone, free, no sign-in. Show "reported more often than expected" comparisons, never rates, and always say reports don't prove cause.
4. **Report a problem (built: `site/report/`):** owners and vets answer plain questions; we route by product:
   - animal drugs, compounded or unknown products: we fill in FDA's own Form FDA 1932a in the browser. Signed in with an emailed code, we email it to FDA (CVM1932a@fda.hhs.gov) in their name: the reporter is named in the message, gets a copy, and FDA's replies go to them. Without our server (the static site), they save the filled form and an email to FDA opens, already written, to attach it to;
   - flea collars and spot-ons: the maker or the National Pesticide Information Center for EPA (1-800-858-7378);
   - vaccines: USDA's Center for Veterinary Biologics (online form, 1-800-752-6255);
   - pet food: FDA's Safety Reporting Portal.
   Before switching on sending, confirm with FDA (CVMAESupport@fda.hhs.gov) that they're happy to receive forms sent on reporters' behalf.
5. **Keep a structured copy, with consent:** breed, weight, dose, timing, outcome and follow-up. This becomes our own dataset.
6. **Open API:** the linked data, free, for practice software, insurers and pet apps.

**Money in phase 1:** paid API tiers for heavy use, makers paying for complete, followed-up reports, and grants (USDA NIFA SBIR, FDA CVM). Search and reporting stay free.

**Phase 2** is everything below: clinics connect their records, with the owner add-on and data share. Phase 1 users and reports are how we reach clinics.

## 5. Go-to-market order (phase 2: clinics)

1. **5–10 pilot clinics.** Free setup; we do all the IT work. Goal: the nightly connection runs without anyone at the clinic noticing.
2. **One design-partner sponsor**, at a discount, on 1–2 products: prove the rate reports are useful.
3. **The add-on in pilot clinics:** measure enrollment and churn.
4. **One regional group (20–50 locations):** one IT team and one contract for many locations.
5. **Practice-software partnerships:** become a listed integration in the large cloud systems, so setup is a click.
6. **Corporate networks** once security reviews pass (SOC 2).

## 5b. Owner-led demand: owners ask their vet (built)

Owners care more about their pets than practices care about new software. So we market to owners, and owners bring in their vets.

1. An owner finds us through the free product search (for example, "is this flea collar safe?").
2. On any product, **"Ask your vet"** opens `site/ask/`. The owner names their practice, and we write the message for them, three ways:
   - **Email it yourself:** an editable message that opens in their own email app.
   - **Call:** a three-line script for the front desk.
   - **Let us email them:**
     - We confirm the owner's email first, so nobody can send requests in other people's names.
     - Then we email the practice from us, saying how many of its clients asked.
     - The practice sees an owner's name only if that owner ticks "you can tell my vet it's me".
3. The practice lands on `site/vets/`: $0 to set up, no new work, 70% of the add-on, FDA reports filed for them, and an earnings calculator.
4. When the practice joins, every owner who asked is emailed automatically. That's the add-on's first subscribers.

**Rules that keep this from being spam** (`onehealth/demand.py`):
- One request per owner per practice, and it counts only once confirmed.
- The first request is emailed straight away. After that, at most one email every 14 days with the new total, and no more than 6 emails ever.
- Every email has a one-click opt-out. A practice that joins or opts out gets no more emails.
- CAN-SPAM needs a postal address in each email: set `ONEHEALTH_POSTAL_ADDRESS`.

**Sales pipeline:**
- `python -m onehealth demand` lists practices by number of requests, so sales calls the hottest ones first.
- `--send` runs the daily email batch, and `--joined KEY` tells a practice's owners that it joined.
- A practice with 10 asking clients is a warm lead and already has 10 add-on subscribers waiting.

**Email, on a free stack:**
- **Static site (GitHub Pages): FormSubmit.** It's free, with no account and no keys; `site/config.js` sets `formEndpoint`. "Let us email them" requests from `/ask/` and setup requests from `/vets/` arrive in the contact inbox as tables, with reply-to set to the sender. You then email the practice; the owner's message is included, ready to forward.
  - The first submission sends FormSubmit's activation email to that inbox: click it once.
  - Afterwards, FormSubmit offers a random alias you can put in `formEndpoint` instead, so the address isn't in the page source.
  - Requests pass through FormSubmit, a third party. Fine for a pilot; move to our server before volume grows.
- **Our server: Gmail SMTP.** Also free, up to about 500 emails a day. It sends owner confirmations, practice emails with counts and "your vet joined" notes, all automatically:
  ```
  ONEHEALTH_SMTP_HOST=smtp.gmail.com  ONEHEALTH_SMTP_PORT=587
  ONEHEALTH_SMTP_USER=<the Gmail address>  ONEHEALTH_SMTP_FROM=<the Gmail address>
  ONEHEALTH_SMTP_PASSWORD=<a Google app password: Google Account → Security → 2-Step Verification → App passwords>
  ONEHEALTH_PUBLIC_URL=<site URL>  ONEHEALTH_API_URL=<server URL>  ONEHEALTH_POSTAL_ADDRESS=<mailing address, required by CAN-SPAM>
  ```
  Run `python -m onehealth demand --send` once a day, using cron or a scheduled job.
- Later, when volume or deliverability matters, move to a sending domain with a transactional email service. Many have free tiers.

## 5c. The federal route, in parallel

Owner demand builds the network from the bottom up. The federal route builds credibility from the top down. Each helps the other.

The options below are **to verify**: confirm current programs, topics and dates before applying.
- **FDA Center for Veterinary Medicine (CVM):**
  - Offer vet-confirmed reports in FDA's format, plus rates per treated animal, which spontaneous reports lack.
  - Ask about a pilot, a research collaboration, or a contract for post-approval monitoring of specific drug classes.
- **Federal small-business research grants (SBIR/STTR)** at agencies funding animal health or One Health work, such as USDA's.
- **Public-health partners** (state veterinarians, One Health programs): for zoonotic and cross-species signals.

An FDA relationship strengthens every other pitch: makers pay more for data the regulator values, and vets trust a tool the FDA uses.

## 6. Why vets say yes

- **No new work:** the records they already keep, a nightly read-only connection, IT handled by us.
- **New income:** the add-on share plus the data share.
- **Reports filed for them:** the FDA reports they rarely have time to file.
- **Client loyalty:** owners get something useful from *their* vet, branded as the vet's.
- **Control:** they own the space, choose sharing, export and delete.

## 7. Validation: what has to be true

| Assumption | How to check | Pass if |
| :--- | :--- | :--- |
| Makers will pay $100k+ | 2–3 calls with pharmacovigilance leads; show a rate report from the demo | One letter of intent or paid pilot |
| Clinics will connect if it's free and IT is done for them | 5–10 practice-manager interviews, then 3 pilots | Connected and running in under 2 weeks each |
| Owners will pay about $5 a month | Pilot clinics offer it; also a price test ($2.99, $4.99, $49 a year) | 3%+ of active patients enroll; under 5% monthly churn |
| Vets will review a short queue | Pilot usage | Median under 1 minute per card; 70%+ of cards reviewed in a week |
| Practice-software vendors allow read access | Vendor partner programs | At least 2 major cloud systems approve |

## 8. Built so far vs. not yet

**Built (demo, mock data unless noted):**
- Signal detection across every record area.
- Episode review: Related or Not related per pair, reasons for "not related", one combined report, follow-up reports.
- Co-medication-adjusted rates.
- Owner and caregiver verification.
- Organization admin: connections, people, add-on pricing and split, sharing switches, export, delete.
- A sign-in page for every role.
- Owner-led requests to practices, with confirmed requests, rate-limited practice emails, opt-out and a sales pipeline.
- Public product search on **real FDA (DailyMed) and EPA data**.
- Public FDA report lookup on **real openFDA data**.

**Not built yet:**
- Real connectors to practice software. Each vendor's API or export comes first.
- Real billing: Stripe Connect onboarding, payouts and tax.
- Real authentication and SSO.
- Multi-tenant production hosting with per-organization keys.
- Electronic FDA submission. Today reports are written as files ready to submit.
- Sponsor contracts and the data agreement template.
- SOC 2 and security reviews for larger groups.

## 9. Main risks

- **Practice-software gatekeepers** can restrict or charge for access. Mitigation: owner-authorized export, office-server agents, and partner programs.
- **Big corporate networks** could build this themselves. Mitigation: start with independents and regional groups, where the network effect across organizations is the value.
- **Owner willingness to pay** is unproven. Mitigation: the data share alone still pays vets something, and the add-on can become a clinic-paid perk instead.
- **Trust.** A maker paying to influence results would end the product. That's why there are no ads, public search stays free, and the methods are published.
