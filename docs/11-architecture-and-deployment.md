# Architecture, Stack and Deployment: From Demo to Live

## 1. Hosting model: centrally hosted or at the vet?

**Both, chosen per clinic. Hosted centrally by default, with an on-site agent where it's needed.** The analytics, sponsor dashboard and vet review app are always hosted centrally. What varies is **where identities are stripped**.

| Clinic situation | How data gets in | Where identities are stripped | Software at the clinic |
| :--- | :--- | :--- | :--- |
| **Pilot / any clinic** | Vet or practice manager uploads a practice-software export through the portal | Central **ingest enclave**: isolated account, raw files deleted after processing | None |
| **Cloud practice software** (e.g. ezyVet, Shepherd, Covetrus Pulse, Digitail, Vetspire) | API connector, with the clinic's authorization | Central ingest enclave | None |
| **On-premise / server practice software** (e.g. AVImark, Cornerstone, ImproMed) or privacy-sensitive clinics | **Edge agent** on the clinic's server reads the database or exports | **At the clinic.** Only de-identified, tokenized data leaves | Small agent (Windows service or Docker container), outbound HTTPS only |

Why not "everything at the vet"? Most independent clinics have no IT staff, and many already use cloud practice software, so on-site software adds support burden without adding privacy. Why not "everything central"? Legacy server-based systems often have no API, and some clinics or groups will insist raw data never leaves the building. The edge agent covers both cases. **It's the same code:** the `deid` → `vault` → `extract` pipeline packaged two ways.

### Vet review and identities
Vets need to see *their own* patients' names to review cases.
- **Default:** identities sit in the central **PII vault**, which is a separate cloud account with per-clinic encryption keys. The review app reads from it through the re-identification gateway, scoped to the logged-in vet's clinic and audit-logged.
- **Edge mode:** identities never leave the clinic. The hosted review page shows tokens, and the vet's browser fills in names from the local agent on the clinic network ("split rendering"). Nothing identifying reaches our servers.

## 2. Architecture

```
 CLINIC                               PLATFORM (cloud)
 ──────                               ─────────────────────────────────────────────────────────
 Practice software ──export/API──►  ┌ Ingest enclave (isolated account) ┐
   or                                │ tokenize ─► redact + date-shift   │── identities ──► PII VAULT
 Edge agent (on-site) ── de-id ────► │ (skipped if done at the edge)     │                  (separate account,
   only                              └──────────────┬────────────────────┘                   KMS keys per clinic,
                                                    │ de-identified                          hash-chained audit)
                                                    ▼                                          ▲
                                     ANALYTICS STORE (no identities)                            │ clinic-scoped,
                                      extract events ─► link doses ─► cases ─► rates            │ logged lookups
                                                    │                                          │
                         ┌──────────────────────────┴───────────┐                ┌─────────────┴──────────┐
                         │ Sponsor dashboard (de-identified)    │                │ Vet review app         │
                         │ signals, rates, cases, lots          │                │ confirm, outcome, draft│
                         └──────────────────────────────────────┘                └────────────────────────┘
```

**Hard rules:**
- The analytics tier has no network route to, and no credentials for, the vault.
- Sponsors never reach the re-identification gateway.
- Every release runs the canary leak test (`tests/test_privacy.py`) and fails on any leak.

## 3. Stack

| Layer | Demo (this repo) | Live |
| :--- | :--- | :--- |
| Language / API | Python 3.11+, FastAPI | Same |
| UI | Static HTML/JS served by FastAPI | React + TypeScript (when the UI grows), same API |
| Analytics store | SQLite | PostgreSQL (core) + DuckDB/ClickHouse (cohort analytics) |
| PII vault | Separate SQLite file | Hardened PostgreSQL in a **separate AWS account** and private subnet; KMS envelope encryption with per-clinic keys |
| De-identification | Known-identifier matching + patterns + date shift | Adds clinical NER (Presidio + custom) and a **local open-weights LLM** pass; low-confidence notes quarantined for human review |
| Event extraction | Rule-based lexicon with negation/hypothetical/history handling | Adds a local LLM pass for unusual phrasings and other-animal mentions; official **VeDDRA** coding |
| Linkage | HMAC-SHA256 tokens; microchip-based cross-clinic linking | Same, keys in KMS/Secrets Manager; adds probabilistic linkage where chips are missing |
| Statistics | Rate ratio with 95% CI vs undosed rechecks | Adds stratification (breed/age/indication), multiple-testing control (e.g. false discovery rate), disproportionality measures (PRR/ROR), time-to-onset analysis |
| Audit | Hash-chained table | Same + CloudTrail; append-only storage |
| Auth | None (demo) | OIDC (e.g. Cognito/Auth0) + MFA; roles: clinic vet, clinic admin, sponsor, internal |
| Infra | `python -m onehealth serve` | Terraform; AWS ECS Fargate, RDS, S3, KMS, SQS; separate accounts for ingest, vault and analytics |
| Edge agent | n/a | Same pipeline packaged as a Windows service / Docker image, auto-updating, outbound-only |
| CI/CD | `pytest` | GitHub Actions: tests + canary leak gate + extraction-accuracy gate + image scanning |

## 4. Turning the demo into a live app

### Stage 0: Demo (now)
- Synthetic data, single laptop or server, no login.
- **Purpose:** sell the pilot and pass the week-6 gate in doc 08.

### Stage 1: Pilot (months 2–4; 5–10 clinics, 1–2 sponsors)
| Area | Change |
| :--- | :--- |
| Data in | Portal upload of real practice-software exports (CSV/JSON/PDF). One export format per pilot clinic's software |
| Hosting | One AWS region. Ingest enclave + **vault in a separate account** + analytics account. Encrypted S3 for uploads, deleted after processing |
| Security | Login + MFA, role-based access, per-clinic KMS keys, real secrets (`config.require_production_secrets()` enforced), TLS everywhere, backups |
| Privacy | Add NER + local LLM redaction passes. Quarantine queue for low-confidence notes. Canary leak gate in CI |
| Accuracy | Vet advisor labels ~500 real notes; measure precision/recall; add the LLM extraction pass |
| Remove demo-only code | `/api/pipeline/examples` (shows raw notes) and `simulate_reviews` |
| Legal | Clinic data-partner agreement (data use, de-identification, opt-out, the vet's role in reporting), sponsor pilot contract, privacy policy, legal review of report drafting |
| Ops | Error monitoring, uptime alerts, manual onboarding runbook |

### Stage 2: Production (months 5–9; 25–50 clinics, 2–3 sponsors)
| Area | Change |
| :--- | :--- |
| Data in | API connectors for the 2 most common cloud practice systems; **edge agent** for server-based systems |
| Platform | Multi-tenant hardening, infrastructure as code (Terraform), staging environment, disaster recovery |
| Quality | Drug-safety quality system: SOPs, computer-system validation docs, data lineage; e-signature on vet confirmations; audit-trail controls in the style of 21 CFR Part 11 if sponsors use outputs in regulatory work |
| Security | Third-party penetration test, SOC 2 Type I path, vulnerability scanning |
| Product | Sponsor alerts, scheduled reports, clinic benchmarks, signal-review workflow |

## 5. Running the demo

```bash
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
python -m onehealth build     # synthetic export -> pipeline -> simulated reviews
python -m onehealth eval      # extraction accuracy + privacy leak scan + audit-chain check
python -m onehealth serve     # http://127.0.0.1:8000
pytest                        # privacy, extraction, signal and API tests
```

The demo leaves **Cedar Hollow Animal Clinic** unreviewed so a presenter can confirm cases live. Reviews at the other clinics are simulated.
