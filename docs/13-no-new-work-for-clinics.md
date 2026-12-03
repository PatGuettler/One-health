# 13 · No new work for clinics

**Rule:** a clinic keeps its software, its notes and its routine. If a feature needs the clinic to change how it works, it doesn't ship.

| When | Clinic does | We do |
| :--- | :--- | :--- |
| Once | Says yes and approves read-only access | Connect to the practice software (vendor API or scheduled export), map fields, test. About an hour of their time, at most. |
| Every day | Nothing | Pull new visits, doses and notes; strip identities; find side effects; link them to doses. |
| A few times a month | One click per flagged case: confirm or dismiss | Pre-fill the report (weight, dose, dates, other medicines, outcome) and send it on confirmation. |

## Design rules

1. **No new login.** Flagged cases arrive where the vet already is: a message in the practice software where the vendor allows it, otherwise one short email digest a week with one-click links.
2. **Skipping is fine.** Unreviewed cases still count, as unconfirmed, in rates. No reminders beyond the weekly digest.
3. **Nothing to type.** Every report field comes from the chart. The vet can edit, but never has to.
4. **We do the setup and the support.** No IT work at the clinic. The connection is read-only, so it can't change their records.
5. **Easy to leave.** One email turns it off and deletes their copy of the data.
6. **Measure the cost.** Track clinic minutes per month (target: under 10) and the share of flagged cases reviewed. If minutes grow, fix the product, not the clinic.

## What this means for the build

- Connectors for the main practice-management systems are the top engineering priority. The current code ingests exports; that is the fallback.
- The review queue in the app is the vet's view; in production the same one-click actions also work from the digest email and from inside the practice software.
- Report drafting must fill every field the FDA and drug makers ask for, so the vet never adds anything.
