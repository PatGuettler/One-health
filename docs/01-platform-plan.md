# Unified "One Health" Clinical Data-Prep & Longitudinal Discovery Platform

## 1. Mission Statement

> To accelerate medical discovery across both human and companion-animal healthcare by giving independent clinics and research teams a turnkey way to ingest, sanitize, vault PII, and search longitudinal patient histories—unlocking cross-institutional and cross-species disease patterns without compromising privacy.

---

## 2. Executive Concept & Strategic Wedge

### The Problem
Clinical histories are trapped in siloed practices, legacy software, and unstructured free-text notes. Subtle, lifelong correlations—such as decades of intermittent headaches preceding a dementia diagnosis in humans, or early chronic inflammation preceding canine cognitive decline or cancer in pets—remain invisible inside individual clinic records.

### Why Combining Veterinary & Mid-Market Human Medicine Wins
* **Start Fast in Veterinary (Blue Ocean / Zero HIPAA):** Outside corporate chains, tens of thousands of independent veterinary clinics operate on fragmented software with zero cross-clinic longitudinal research networks. Launching here bypasses 18-to-24-month hospital procurement cycles and upfront HIPAA overhead, while surfacing multi-year disease patterns 5x faster due to shorter companion-animal lifespans.
* **Expand Up into Mid-Market Human Specialties:** Major health systems are already locked into enterprise consortiums, leaving independent specialty practices (10–200 clinicians in neurology, dermatology, allergy/immunology, GI, or fertility) and academic research teams without engineering resources to scrub messy records for research or AI training.
* **90% Shared Engineering Core:** Messy PDF/SOAP note parsing, entity redaction, cryptographic identity linking, isolated PII vaulting, and longitudinal search are virtually identical across both domains. Only the compliance wrapper (HIPAA/BAA/IRB controls) and clinical schema mappings differ.
* **A Defensible "One Health" Moat:** Companion animals share human homes and environmental exposures while developing naturally occurring analogs of human diseases. Combining sanitized longitudinal data across species creates a translational research dataset that human-only incumbents cannot easily replicate.

---

## 3. High-Level Product & Business Goals

* **One Core Ingestion Engine, Two Markets:** Build a self-service web portal, REST API, and lightweight edge container supporting both human EHR exports (HL7 FHIR, CSVs, PDFs) and independent veterinary practice management systems (cloud/hybrid PIMS and emerging FHIR-V standards).
* **Automated Sanitization & Isolated PII Vault:** Strip all identifying details—patient or pet-owner names, exact birthdates, addresses, clinic locations, and attending doctors/vets—replace them with persistent cryptographic tokens to preserve multi-year history across clinics, and isolate raw PII inside a locked-down vault database (hosted at the clinic edge or in a segregated cloud enclave).
* **AI-Powered Unstructured Note Extraction:** Parse messy free-text SOAP notes, referral packets, and lab PDFs during ingestion so subtle, uncoded complaints (like recurring headaches or behavioral shifts) become structured, searchable timeline events.
* **Tiered, Permission-Gated Re-Identification:** Run an auditable re-contact gateway tailored to each regulatory tier—routing human requests through legal verification, IRB approval, and patient consent, while routing veterinary study invitations through the originating clinic and pet-owner opt-in.
* **Cross-Clinic & Cross-Species Pattern Discovery:** Allow researchers to query temporal sequences across participating organizations to uncover early disease precursors, cross-checking faster-emerging veterinary signals against multi-decade human specialty histories.
* **Immediate Day-1 Clinic Utility (Solving Cold Start):** Deliver clean, de-identified, study-ready datasets, longitudinal chart timelines, and practice-level trend benchmarks back to contributing clinics immediately—removing the need to wait for network scale before delivering value, while offering opt-in revenue sharing on licensed cohorts and trial matching.

---

## 4. Competitive Landscape & Market Whitespace

### Enterprise Human Incumbents (Avoid Fighting Head-On)

| Company | Core Focus | Relation to This Concept | Market Gap |
| :--- | :--- | :--- | :--- |
| **TriNetX** | Global federated health research network | Connects hospitals to researchers, de-identifies longitudinal histories, supports gated re-ID via originating hospitals. | Focused on large academic medical centers and enterprise pharma; heavy onboarding. |
| **Datavant** | Healthcare tokenization & linkage | Industry standard for PII tokenization and privacy-preserving record linkage. | Infrastructure/plumbing layer rather than an end-to-end extraction and discovery platform. |
| **Truveta** | Health-system-owned clinical data platform | Consortium of major U.S. health systems aggregating daily normalized EHR data. | Closed to member enterprise health systems; high governance overhead. |
| **Epic Cosmos** | Native EHR longitudinal database | Cross-institutional pattern search across participating Epic hospitals. | Locked exclusively to Epic customers; misses non-Epic and independent clinics. |
| **nference** | Federated clinical AI ("Data Under Glass") | Keeps patient data inside hospital environments and extracts structured timelines from unstructured text. | Multi-year enterprise health system partnerships; out of reach for SMB clinics and small labs. |
| **PicnicHealth / Citizen Health** | Patient-mediated longitudinal registries | Collects patient records directly via right-of-access laws to license Natural History datasets to biopharma. | Heavily concentrated in high-margin rare diseases and oncology pipelines. |
| **Abstractive Health / Corti / Hathr.AI** | Clinical chart-prep & summary assistants | Turn scattered charts and PDFs into cited longitudinal summaries for clinicians. | Single-clinic productivity tools that do not pool opt-in cross-clinic research cohorts. |

### Open Market Lanes Targeted by This Platform

| Factor | Mid-Market Human Specialty & Research Data-Prep | Independent Veterinary Longitudinal Network | Adjacent Future Silos (Dental / Memory Care) |
| :--- | :--- | :--- | :--- |
| **Competition** | Low-Medium (fragmented, early-stage) | Very Low (virtually untouched outside corporate chains) | Low (vendors focus on imaging/ops, not longitudinal research) |
| **Regulatory Friction** | High (HIPAA, BAAs, Expert Determination, IRB) | Very Low (no HIPAA; standard privacy & clinic contracts) | High (HIPAA + fragmented local ownership) |
| **Primary Buyers** | Specialty groups, academic labs, biotech, medical AI labs | Animal pharma (Zoetis, Elanco), diagnostics (IDEXX), pet insurers, One Health researchers | Translational neurology/cardiology researchers, payers |

---

## 5. Core Architectural Principles

1. **One Engine, Two Isolated Data Planes:** Share ~90% of the application code, extraction models, and canonical schema across verticals, but deploy **Veterinary** and **Human HIPAA** workloads into completely separate cloud accounts, VPCs, KMS encryption keys, and databases from day one.
2. **Zero Raw PII in the Analytics Plane:** Raw identifiers are stripped at ingestion (or locally at the clinic edge) and written exclusively to a hardened **PII Vault** with zero network route to the search/analytics tier.
3. **Privacy-Preserving Record Linkage (PPRL):** Before stripping PII, generate salted cryptographic linkage tokens so a patient's decade-old primary care record links seamlessly to a specialist visit years later without exposing identity.
4. **Canonical Longitudinal Schema:** Normalize both human EHR exports and veterinary PIMS records into a unified time-series clinical model (modeled on OMOP CDM, extended with species, breed, and environmental metadata).

---

## 6. Phased Development Roadmap

### Phase 0: Synthetic Sandbox & Extraction Proof-of-Concept (Weeks 1–4)
Prove the hardest technical problem—turning messy clinical documents into clean, redacted symptom timelines—using zero real patient data.
* **Synthetic datasets:** Generate realistic human longitudinal records with Synthea and build 200–500 synthetic veterinary SOAP notes and lab PDFs.
* **Sanitization pipeline v0:** Wire an OCR + entity-redaction pipeline (Microsoft Presidio + local LLM contextual scrubbing) to strip direct/quasi-identifiers while applying a consistent per-patient random date shift to preserve exact time intervals.
* **Symptom extraction v0:** Output structured JSON event timelines (symptom, onset window, severity, diagnosis, medication) from unstructured text.
* **Exit Gate:** Greater than 99% PII redaction recall on canary test sets, a working demo converting raw PDFs into a searchable symptom timeline, and discovery validation with 5–10 independent veterinary clinic owners and clinical research coordinators.

### Phase 1: Veterinary Core Platform & Ingestion MVP (Months 2–4)
Launch the production ingestion engine, isolated PII vault, and clinic portal in the zero-HIPAA veterinary plane to onboard initial design partners.
* **Multi-channel ingestion:** Ship the web portal for batch CSV/PDF uploads alongside a REST API and initial PIMS connectors (targeting cloud-friendly platforms such as ezyVet, Shepherd, or Covetrus Pulse).
* **Vault & tokenization service:** Deploy the isolated PII Vault with envelope encryption (per-tenant KMS keys), deterministic PPRL tokens, and immutable audit logging.
* **Day-1 clinic utility:** Deliver a clinic-facing dashboard showing structured patient timelines, symptom trends, and practice benchmarks.
* **Exit Gate:** 3–5 independent veterinary clinics actively pushing historical and recurring data syncs.

### Phase 2: Cross-Clinic Search & Gated Re-Contact Workflow (Months 5–7)
Activate the multi-clinic longitudinal research engine and validate external commercial demand.
* **Longitudinal pattern search:** Launch the temporal cohort-query engine (e.g., searching recurring early-life symptoms or medications occurring 2–5 years prior to a target diagnosis across breeds and geographies).
* **Permission-gated re-identification gateway:** Implement the request approval workflow—researchers submit a cohort query ID, the gateway maps anonymous tokens back to originating clinics, and clinics approve/forward study invitations to pet owners without exposing raw PII to the requester.
* **Commercial pilot:** Execute initial de-identified cohort reports or clinical study recruitment pilots with animal diagnostics labs, pet insurers, or veterinary research universities.
* **Exit Gate:** 15–25 contributing vet clinics, verified cross-clinic identity linking, and first paid research or cohort-licensing engagement.

### Phase 3: HIPAA Hardening & Edge Sanitization Agent (Months 8–11)
Stand up the isolated human healthcare compliance plane using operational lessons learned from live veterinary data.
* **Dedicated HIPAA AWS account:** Provision a separate Infrastructure-as-Code environment under an AWS BAA with private subnets, strict IAM boundaries, encryption at rest and in transit, automated vulnerability scanning, and SOC 2 Type I / HIPAA controls.
* **Edge sanitization container:** Package ingestion, OCR, local-LLM redaction, and tokenization into a lightweight Docker/Kubernetes container deployable *inside* a clinic's or university lab's own VPC—keeping raw PII strictly on-premise while transmitting only sanitized, tokenized timelines.
* **FHIR R4 & Expert Determination:** Add HL7 FHIR R4 bulk-export ingestion and engage a certified statistician for HIPAA Expert Determination so date-shifted longitudinal timelines preserve maximum analytical value.
* **Exit Gate:** Passed third-party penetration test, finalized BAA templates, and validated edge-agent deployment in a staging EHR environment.

### Phase 4: Mid-Market Human Specialty Launch & Unified One Health Engine (Months 12–16)
Enter one focused human specialty vertical (e.g., independent neurology or allergy/immunology groups) and unlock cross-species discovery.
* **Turnkey human data-prep SaaS:** Onboard independent specialty clinics and academic research teams paying for automated chart sanitization and study-ready dataset generation.
* **IRB & legal re-identification workflow:** Extend the re-contact gateway to enforce multi-party sign-off (IRB protocol upload, legal verification, and originating-clinic consent) prior to any vault lookup.
* **Unified One Health analytics:** Enable cross-species cohort comparisons across shared geographic/environmental populations (e.g., cognitive decline, autoimmune, and oncology precursors).
* **Exit Gate:** 5–10 paying human specialty practices or research labs running alongside an expanding veterinary clinic network feeding a unified discovery engine.

---

## 7. System Architecture & Pragmatic Tech Stack

| Layer | Responsibility | Recommended Stack |
| :--- | :--- | :--- |
| **Infrastructure & IaC** | Reproducible isolated cloud planes and compliance guardrails | Terraform + AWS (separate Organization accounts for Vet vs. Human HIPAA) + Docker/Kubernetes for edge agents |
| **Ingestion & Portal** | Batch PDF/CSV uploads, FHIR R4 / PIMS webhooks, API key auth | React/TypeScript web portal + FastAPI (Python) or Go ingestion gateway + AWS SQS/event queues |
| **OCR & Note Extraction** | Convert scanned faxes/PDFs and free-text SOAP notes into structured timelines | Document OCR (AWS Textract / local PaddleOCR) + domain-tuned local/private open-weights LLMs (zero external data retention) |
| **Sanitization & Tokenization** | Strip direct/quasi-identifiers, shift dates, generate PPRL linkage tokens | Microsoft Presidio + custom clinical NER + HMAC-SHA256 / Bloom-filter linkage service |
| **Isolated PII Vault** | Store encrypted identity-to-token mappings and re-contact routing metadata | Hardened PostgreSQL in an air-gapped private subnet (or clinic-hosted edge DB) + AWS KMS envelope encryption |
| **Longitudinal Search Engine** | Temporal pattern queries across millions of sanitized clinical events | PostgreSQL (structured OMOP-style core) + ClickHouse or DuckDB (fast cohort analytics) + OpenSearch/pgvector (semantic symptom search) |
| **Audit & Re-ID Gateway** | Immutable logs, IRB/legal approval states, clinic notification routing | Append-only audit ledger (AWS CloudTrail + cryptographic hash-chained DB table) + RBAC/MFA approval service |

---

## 8. Security & Privacy Boundary Checklist

* **Hard Network Separation:** The PII Vault accepts writes exclusively from the ingestion tokenizer and reads exclusively from the gated Re-Identification Gateway; the search/analytics tier holds zero credentials or network paths to the vault.
* **Two-Key Re-Identification:** Compromising the research database alone cannot expose patient identities—reversing tokens requires both the isolated vault secret and clinic-specific cryptographic salts.
* **Zero-Retention AI Inference:** Never transmit unsanitized clinical notes to public third-party LLM APIs. Run open-weights extraction and redaction models inside your own private VPC or inside the clinic's local edge container.
* **Automated CI/CD Redaction QA:** Inject synthetic canary PII (fake patient names, SSNs, phone numbers, physician names, clinic addresses) into test notes on every build and fail the pipeline if any canary leaks past the sanitizer.

---

## 9. Critical Risks & Mitigations

| Risk | Why It Matters | Early Mitigation |
| :--- | :--- | :--- |
| **PIMS / EHR integration drag** | Legacy desktop vet and medical software often lacks clean APIs. | Lead with **batch export uploads + PDF/CSV ingestion** via the web portal; build automated API connectors only for the top 2–3 systems pilot clinics actively run. |
| **PII leakage inside free text** | Clinicians bury identifying context inside narrative notes (employers, family names, local landmarks). | Run a **three-pass scrubber** (regex/rules + clinical NER via Presidio + local LLM contextual redaction) and quarantine low-confidence notes for manual review. |
| **Inconsistent clinical terminology** | Variations like "migraine," "tension HA," and "cephalgia" fragment pattern search. | Map extracted terms to standardized ontologies (SNOMED CT, ICD-10, VeNom codes) during ingestion so queries match normalized concepts. |
| **Overbuilding HIPAA too early** | Legal, compliance audits, and BAAs burn runway before product-market fit. | Keep Phases 0–2 strictly on synthetic data and non-HIPAA veterinary records; trigger Phase 3 HIPAA spend only after validating retention and extraction accuracy. |

---

## 10. Immediate Next Actions (Week 1 Kickoff)

1. Generate a baseline synthetic human dataset (Synthea) and draft 50 synthetic veterinary SOAP notes containing embedded canary PII and recurring early symptoms.
2. Build a minimal local Python script chaining OCR, Microsoft Presidio, and a local LLM to verify PII redaction accuracy and structured JSON timeline output.
3. Schedule 5–10 short discovery interviews with independent veterinary clinic owners and university clinical research coordinators to validate pain points and willingness to pilot.