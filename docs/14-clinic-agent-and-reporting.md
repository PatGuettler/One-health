# 14 · Clinic agent: every record area, verified owners, reports out

**Goal:** read what clinics already record and send vet-confirmed reports to the drug maker and the FDA, with no new work for staff and no noticeable load on their systems. Privacy summary for clinics: [site/privacy](../site/privacy/index.html).

```
Verified owners & caregivers ──(code to contact on file)──┐
                                                          ▼
Practice software ──read-only──► agent (at the clinic)
                                   ├─ vault: names, contacts, raw notes, real dates (never leaves)
                                   ├─ de-identified analytics ──────────────► drug-safety analytics
                                   └─ outbox: vet-confirmed reports ────────► drug maker, FDA
```

## What we read

Every area the clinic gives us access to, not just notes:

| Area | How events are found |
| :--- | :--- |
| Visit notes | Rule-based extractor with negation, hypothetical and history handling |
| Doses, prescriptions, dispenses, vaccines (with lots) | The exposures every event is linked to |
| Lab results | Outside the lab's own reference range, by test family: liver enzymes, kidney values, platelets, neutrophils, red cells, glucose (`findings.py`) |
| Weights and vitals | Weight down 10% or more within 60 days; temperature 39.7 °C or higher |
| Diagnoses and problem lists | Same extractor as notes, after redaction |
| Documents (referrals, discharge summaries, imaging and lab reports, callbacks) | Same extractor as notes, after redaction |
| Verified owners and caregivers | What they report, plus weights and temperatures; same redaction and extractor |

Findings from non-note areas become cases like note mentions. If one repeats a note case for the same animal, dose and event, it's not added again, so there is one report per reaction. Rates in the sponsor view still use visits only; adding the other areas to the rate maths is the next analytics step.

## Verified outside users (`onehealth/linked.py`)

- **Owner:** enters the clinic and patient ID, or a microchip (which links that animal at every clinic). A 6-digit code goes to the phone or email **the clinic has on file**, never to what was typed. The response is the same whether or not anything matched.
- **Caregiver** (sitter, breeder, groomer, trainer, another vet): invited by a verified owner; the code goes to the invitee. The link records who vouched. The owner can remove it.
- Codes are keyed hashes, expire after 15 minutes and lock after 5 tries. Every request, link, removal and report is in the audit log.
- Reports are stored clinic-side with who sent them; analytics gets only the redacted, coded finding. Cases from linked users are marked low confidence and owner- or caregiver-reported in the vet's queue. A report the vet confirms goes out with the vet as reporter.
- No clinic staff time: verification uses the contact details already on file.

## Code

| Piece | File | What it does |
| :--- | :--- | :--- |
| Connectors | `onehealth/connectors.py` | `ExportFolderConnector` reads scheduled exports (CSV/JSON) the software already writes, each file once. `RestConnector` reads a vendor API with GET only, by `updated_since` cursor and pages, with field mapping in config. |
| Politeness | `connectors.Politeness`, `Throttle` | Requests per minute cap, small pages, optional hours window (e.g. 8pm–6am), halves its rate when responses are slow, honours `Retry-After` on 429/503, runs at low OS priority. |
| Incremental load | `pipeline.ingest` | Upserts each batch; visits can refer to patients loaded earlier. `build_cases` keeps vets' decisions across rebuilds. |
| Outbox | `onehealth/submit.py` | Confirming a case queues a report; dismissing withdraws it if unsent. Each destination gets it exactly once, with retries (1 min doubling to 1 day, 8 tries). Real dates are restored on the clinic side; no owner or pet identity is included. |
| Agent | `onehealth/agent.py`, `python -m onehealth agent config.json [--every 60]` | Window check → pull → ingest → cases → send. State saved only after a batch is stored. |
| Tests | `tests/test_agent.py` | Two daily exports equal one full load; nothing re-read; GET-only with back-off against a fake API; reports delivered once per destination through a failure; no identities in reports; dismiss withdraws; reviews survive new batches. |

## Getting reports to the FDA

FDA CVM takes animal drug adverse event reports electronically as HL7 ICSR messages (VICH GL35 format) carrying VICH GL42 data elements (CVM GFI #188, #214). They come in through the FDA Electronic Submissions Gateway, single or batched, or one at a time through the Safety Reporting Portal. [CVM: reporting for manufacturers](https://www.fda.gov/animal-veterinary/report-problem/veterinary-adverse-event-reporting-manufacturers)

Two routes, both supported by the outbox:

1. **Through the drug maker (default).** Makers must report to the FDA and already run Gateway submissions. `HttpSink` posts our GL42-shaped JSON to their safety intake (or `FolderSink` to an SFTP pickup). This is also what they pay for.
2. **Direct to the FDA.** Requires our own Gateway account and an AS2 client. `FolderSink` drops each report into the client's outbound folder.

## Not built yet

- **Interaction signals** for specific medicine combinations.
- **Owner app as a native mobile app** (today it's a web app) and push notifications.
- **Vault encryption at rest** inside the database file (today: disk encryption on the box).
- **Vet sign-off on the lab and vital rules** (reference ranges, weight-drop and fever thresholds).
## Vet review: one decision per animal and day

The queue groups every suspected medicine-reaction pair for one animal on one day (notes, labs, vitals, documents, owner reports). For each pair the vet picks **Related** or **Not related**; "not related" needs a reason (didn't happen, another cause, not this medicine, not enough information, already reported) and takes an optional comment.

- **One report out** names every confirmed medicine and reaction plus which medicine the vet linked to which reaction (`products`, `events`, `assessments`), as GL42 allows. If the vet changes a report that was already delivered, a follow-up goes out referencing the first; nothing is sent twice.
- **Feedback to the detector:** each "not related" is stored with its reason and the comment, names removed (`feedback` table). `review.feedback_examples` yields labelled examples for tuning the extraction rules or a language model's instructions; events vets reject 30%+ of the time are flagged for a fix. The vet review tab shows the summary.
- **Co-medication:** rates count visits after one monitored medicine alone; visits after two are shown separately, so one drug's side effects aren't blamed on another. (Interaction signals for specific pairs: not built yet.)

## Owner app

Owners and caregivers link to an animal with a one-time code sent to the phone or email the clinic already has (`onehealth/linked.py`, `onehealth/notify.py`). Owners can invite a sitter, groomer or other vet, and remove them. Reports go into the vet's queue with the source shown and a filter by record area; only confirmed cases leave the clinic.

- Server: `/api/link/request`, `/api/link/verify`, `/api/me/animals`, `.../reports`, `.../invite`, `.../people/{id}`.
- Codes are sent by SMTP or an SMS provider's HTTPS endpoint; without them (development) messages stay in an in-memory inbox the app shows. Production refuses to start without a sender and `ONEHEALTH_SESSION_KEY`.
- The static site runs the same screens against data kept in the browser.

- **HL7 ICSR XML serializer** for the Gateway, validated against CVM's published schema and vocabulary files and tested on the FDA test gateway. Today the payload is GL42-shaped JSON.
- **Official VeDDRA codes and dose.** Event terms are VeDDRA-style names; dose isn't in the demo data.
- **Vendor-specific connector configs** for the main practice systems (field maps and auth for each API), and a read-only database connector for server-based systems.
- **Packaging:** Windows service or small preconfigured box, auto-update, and disk encryption for the vault.
- **Duplicate check** with reports the maker received by phone for the same case.

## Organizations own their space

The unit is the **organization** (a clinic, a group or a corporate network), not one machine at one clinic:

- **Hosting:** each organization has its own isolated space, hosted by us, with its own keys. Staff use any device. A large group can choose its region or its own cloud account.
- **Connections:** our team works with the organization's IT once. Cloud practice software connects through a read-only API; an office server uses the small agent above or a nightly export. Data arrives every night.
- **People:** the admin invites staff or turns on SSO and sets roles (admin, IT, vet).
- **Control:** the admin chooses what is shared with makers, the FDA and the public search; exports everything; and can delete all data (with a second admin confirming).
- **Earning:** the owner add-on (the organization sets the price and keeps 70%) and a data share for each vet-approved report. See [15 · Business plan](15-business-plan.md).

In the demo, the Organization tab (`onehealth/static/org.js`) shows all of this. The sign-in page (`site/login/`) has one card per role: vet, practice manager, IT, owner, caregiver, drug-safety team and operator.
