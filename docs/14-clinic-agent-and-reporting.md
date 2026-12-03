# 14 · Clinic agent: pull data, send reports, stay out of the way

**Goal:** read what clinics already record and send vet-confirmed reports to the drug maker and the FDA, with no new work for staff and no noticeable load on their systems. Privacy summary for clinics: [site/privacy](../site/privacy/index.html).

```
Practice software ──read-only──► agent (at the clinic)
                                   ├─ vault: names, contacts, raw notes, real dates (never leaves)
                                   ├─ de-identified analytics ──────────────► drug-safety analytics
                                   └─ outbox: vet-confirmed reports ────────► drug maker, FDA
```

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

- **HL7 ICSR XML serializer** for the Gateway, validated against CVM's published schema and vocabulary files and tested on the FDA test gateway. Today the payload is GL42-shaped JSON.
- **Official VeDDRA codes and dose.** Event terms are VeDDRA-style names; dose isn't in the demo data.
- **Vendor-specific connector configs** for the main practice systems (field maps and auth for each API), and a read-only database connector for server-based systems.
- **Packaging:** Windows service or small preconfigured box, auto-update, and disk encryption for the vault.
- **Duplicate check** with reports the maker received by phone for the same case.
