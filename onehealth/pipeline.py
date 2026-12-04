"""Ingestion pipeline: PIMS export -> vault + de-identified analytics store.

    export ──► tokenize ──► vault (identities, raw notes)
                 │
                 └─► redact + date-shift ──► extract events ──► link exposures ──► cases

In the live product the same steps run either in the hosted ingestion enclave
or inside the on-site edge agent (see docs/11-architecture-and-deployment.md).
"""

from __future__ import annotations

import hashlib

import json
from dataclasses import asdict
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

from . import config, store
from .deid import redact
from .extract import confidence, extract
from .findings import lab_findings, vital_findings
from .synth import Dataset
from .vault import Vault, date_shift_days, patient_token, token


def _age(birth: str, on: str) -> int:
    b, d = date.fromisoformat(birth), date.fromisoformat(on)
    return d.year - b.year - ((d.month, d.day) < (b.month, b.day))


class Lookup:
    """Clinic-side lookups for a batch: patients, clinics and owners may come
    from this batch or an earlier one."""

    def __init__(self, vault: Vault):
        self.vault = vault
        self.patients: dict[tuple[str, str], dict] = {}
        self.clinics: dict[str, dict] = {}
        self.owners: dict[str, dict] = {}

    def patient(self, cid: str, lid: str) -> dict:
        if (cid, lid) not in self.patients:
            row = self.vault.patient_at_clinic(cid, lid)
            if row is None:
                raise KeyError(f"unknown patient {cid}/{lid}")
            self.patients[(cid, lid)] = dict(row)
        return self.patients[(cid, lid)]

    def clinic(self, cid: str) -> dict:
        if cid not in self.clinics:
            self.clinics[cid] = dict(self.vault.clinic(cid))
        return self.clinics[cid]

    def owner(self, oid: str) -> dict:
        if oid not in self.owners:
            row = self.vault.db.execute("SELECT * FROM owners WHERE owner_id=?", (oid,)).fetchone()
            self.owners[oid] = dict(row) if row else {"first": "", "last": "", "address": ""}
        return self.owners[oid]

    def known(self, p: dict, c: dict, extra: list[str] | None = None) -> dict[str, list[str]]:
        o = self.owner(p["owner_id"])
        return {
            "OWNER": [o["first"], o["last"], f"{o['first']} {o['last']}", *(extra or [])],
            "PET": [p["name"]],
            "CLINIC": [c["name"]],
            "ADDRESS": [o["address"], c["address"]],
            "CITY": [c["city"]],
            "VET": json.loads(c["vets"]),
            "ID": [p["local_id"]],
        }


def _is_num(x) -> bool:
    try:
        float(x)
        return True
    except (TypeError, ValueError):
        return False


def _store_record(vault: Vault, look: Lookup, kind: str, record_id: str, cid: str, lid: str,
                  day: str, raw: str, user_id: str | None) -> tuple[str, dict, dict, str]:
    p, c = look.patient(cid, lid), look.clinic(cid)
    rtok = token("record", f"{cid}:{kind}:{record_id}")
    vault.db.execute("INSERT OR REPLACE INTO records VALUES (?,?,?,?,?,?,?,?)",
                     (rtok, kind, record_id, cid, lid, day, raw, user_id))
    shifted = (date.fromisoformat(day) + timedelta(days=p["date_shift_days"])).isoformat()
    return rtok, p, c, shifted


def add_findings(vault: Vault, db, look: Lookup, kind: str, record_id: str, cid: str, lid: str,
                 day: str, raw: str, found: list, user_id: str | None = None,
                 source: str | None = None, measurable: bool = True) -> int:
    """Store a structured record clinic-side and its coded findings (identity-free)."""
    rtok, p, c, shifted = _store_record(vault, look, kind, record_id, cid, lid, day, raw, user_id)
    db.execute("DELETE FROM findings WHERE record_token=?", (rtok,))
    # denominators for rates: clinic-measured only, and only readings that could
    # show the finding (a weigh-in needs an earlier weight to show loss)
    if measurable and (kind == "lab" or kind.startswith("vital:")):
        db.execute("INSERT OR REPLACE INTO observations VALUES (?,?,?,?,?)",
                   (rtok, p["patient_token"], c["clinic_token"], shifted, kind))
    age = _age(p["birthdate"], day)
    for f in found:
        db.execute("INSERT OR IGNORE INTO findings VALUES (?,?,?,?,?,?,?,?,?)",
                   (rtok, p["patient_token"], c["clinic_token"], shifted,
                    source or kind.split(":")[0], f.preferred, f.soc, f.detail, age))
    return len(found)


def add_text_record(vault: Vault, db, look: Lookup, kind: str, record_id: str, cid: str, lid: str,
                    day: str, text: str, user_id: str | None = None,
                    extra_known: list[str] | None = None, source: str | None = None) -> list[str]:
    """Free text from any area (diagnosis, document, a linked user's report):
    redact like a note, find events, store only the redacted sentence."""
    rtok, p, c, shifted = _store_record(vault, look, kind, record_id, cid, lid, day, text, user_id)
    red, _ = redact(text, look.known(p, c, extra_known), p["date_shift_days"])
    db.execute("DELETE FROM findings WHERE record_token=?", (rtok,))
    terms = []
    age = _age(p["birthdate"], day)
    for m in extract(red):
        db.execute("INSERT OR IGNORE INTO findings VALUES (?,?,?,?,?,?,?,?,?)",
                   (rtok, p["patient_token"], c["clinic_token"], shifted,
                    source or kind.split(":")[0], m.preferred, m.soc, m.sentence, age))
        terms.append(m.preferred)
    return terms


def run(ds: Dataset, data_dir: Path) -> dict:
    """Full rebuild from one export (demo and first load)."""
    data_dir.mkdir(parents=True, exist_ok=True)
    for f in ("vault.db", "analytics.db"):
        (data_dir / f).unlink(missing_ok=True)
    vault = Vault(data_dir / "vault.db")
    db = store.connect(data_dir / "analytics.db")
    stats = ingest(ds, vault, db)
    stats["cases"] = build_cases(db)
    vault.audit("ingestion", "ingest_export", {"visits": stats["visits"], "cases": stats["cases"]})
    return stats


def ingest(ds: Dataset, vault: Vault, db) -> dict:
    """Add one batch of records. Safe to call repeatedly with overlapping or
    partial batches (the agent pulls only what changed): every write is an
    upsert, and visits may refer to patients, owners or clinics loaded in an
    earlier batch."""
    for c in ds.clinics:
        ctok = token("clinic", c.clinic_id)
        vault.db.execute("INSERT OR REPLACE INTO clinics VALUES (?,?,?,?,?,?,?,?)",
                         (ctok, c.clinic_id, c.name, c.address, c.city,
                          c.state, c.region, json.dumps(c.vets)))
        db.execute("INSERT OR REPLACE INTO clinics VALUES (?,?)", (ctok, c.region))
    for o in ds.owners:
        vault.db.execute("INSERT OR REPLACE INTO owners VALUES (?,?,?,?,?,?)",
                         (o.owner_id, o.first, o.last, o.phone, o.email, o.address))

    # ---- patients: tokenize (cross-clinic linkage via hashed microchip) -------
    for p in ds.patients:
        tok = patient_token(p.clinic_id, p.local_id, p.microchip)
        vault.db.execute("INSERT OR REPLACE INTO patients VALUES (?,?,?,?,?,?,?,?)",
                         (p.clinic_id, p.local_id, tok, p.owner_id, p.name, p.microchip,
                          p.birthdate, date_shift_days(tok)))
        db.execute("INSERT OR IGNORE INTO patients VALUES (?,?,?,?,0)",
                   (tok, p.species, p.breed, p.sex))
    links = vault.db.execute("SELECT patient_token, COUNT(DISTINCT clinic_id) n FROM patients "
                             "GROUP BY patient_token").fetchall()
    db.executemany("UPDATE patients SET n_clinics=? WHERE patient_token=?",
                   [(r["n"], r["patient_token"]) for r in links])

    look = Lookup(vault)
    patient, clinic = look.patient, look.clinic

    # ---- visits: redact, shift, extract --------------------------------------
    n_redactions = 0
    for v in ds.visits:
        p, c = patient(v.clinic_id, v.local_patient_id), clinic(v.clinic_id)
        known = look.known(p, c)
        shift = p["date_shift_days"]
        red, spans = redact(v.note, known, shift)
        n_redactions += len(spans)
        vtok = token("visit", f"{v.clinic_id}:{v.visit_id}")
        shifted = (date.fromisoformat(v.visit_date) + timedelta(days=shift)).isoformat()
        vault.db.execute("INSERT OR REPLACE INTO visits VALUES (?,?,?,?,?,?)",
                         (vtok, v.visit_id, v.clinic_id, v.local_patient_id, v.visit_date, v.note))
        db.execute("INSERT OR REPLACE INTO visits VALUES (?,?,?,?,?,?,?)",
                   (vtok, p["patient_token"], c["clinic_token"], shifted,
                    _age(p["birthdate"], v.visit_date), red, len(spans)))
        db.execute("DELETE FROM mentions WHERE visit_token=?", (vtok,))
        for m in extract(red):
            db.execute("INSERT OR IGNORE INTO mentions VALUES (?,?,?,?,?,?,?,?)",
                       (vtok, m.preferred, m.soc, m.term, m.sentence, m.product_in_sentence,
                        int(m.temporal_cue), m.onset_days))

    for a in ds.administrations:
        p, c = patient(a.clinic_id, a.local_patient_id), clinic(a.clinic_id)
        shifted = (date.fromisoformat(a.admin_date) + timedelta(days=p["date_shift_days"])).isoformat()
        db.execute("INSERT OR IGNORE INTO exposures (patient_token, clinic_token, visit_token, "
                   "product, lot, admin_date) VALUES (?,?,?,?,?,?)",
                   (p["patient_token"], c["clinic_token"],
                    token("visit", f"{a.clinic_id}:{a.visit_id}"), a.product, a.lot, shifted))
    # ---- every other area of the record --------------------------------------
    for r in ds.labs:
        add_findings(vault, db, look, "lab", r.result_id, r.clinic_id, r.local_patient_id, r.date,
                     json.dumps(asdict(r)), lab_findings(r))
    weights: dict[tuple[str, str], list[tuple[str, float]]] = {}
    if any(v.kind == "weight_kg" for v in ds.vitals):
        for row in vault.db.execute("SELECT clinic_id, local_patient_id, record_date, raw FROM records "
                                    "WHERE kind='vital:weight_kg'"):
            if _is_num(row["raw"]):
                weights.setdefault((row["clinic_id"], row["local_patient_id"]), []).append(
                    (row["record_date"], float(row["raw"])))
    for v in sorted(ds.vitals, key=lambda x: x.date):
        hist = weights.setdefault((v.clinic_id, v.local_patient_id), [])
        prev = [(d, w) for d, w in hist if d < v.date] if v.kind == "weight_kg" else []
        if v.kind == "weight_kg" and _is_num(v.value):
            hist.append((v.date, float(v.value)))
        recent = any(0 < (date.fromisoformat(v.date) - date.fromisoformat(d)).days <= 60 for d, _ in prev)
        add_findings(vault, db, look, f"vital:{v.kind}", v.vital_id, v.clinic_id, v.local_patient_id,
                     v.date, v.value, vital_findings(v, prev),
                     measurable=v.kind != "weight_kg" or recent)
    for d in ds.diagnoses:
        add_text_record(vault, db, look, "diagnosis", d.diagnosis_id, d.clinic_id, d.local_patient_id,
                        d.date, d.text)
    for d in ds.documents:
        add_text_record(vault, db, look, f"document:{d.kind}", d.doc_id, d.clinic_id,
                        d.local_patient_id, d.date, d.text)
    db.commit()
    vault.db.commit()
    return {"visits": len(ds.visits), "doses": len(ds.administrations),
            "other_records": len(ds.labs) + len(ds.vitals) + len(ds.diagnoses) + len(ds.documents),
            "redactions": n_redactions,
            "linked_patients": sum(1 for r in links if r["n"] > 1)}


def episode_key(patient_token: str, event_date: str) -> str:
    """One animal, one day: every drug and reaction seen together is reviewed
    and reported together (a single report can name several of each)."""
    return hashlib.sha256(f"{patient_token}|{event_date}".encode()).hexdigest()[:16]


def build_cases(db) -> int:
    """A suspected case = an affirmed event 1..N days after a dose, found in a
    visit note or any other record area (labs, vitals, diagnoses, documents,
    a verified owner's or caregiver's report).
    Rebuilt after every batch; vets' decisions are carried over by case key."""
    kept = {(r["visit_token"], r["product"], r["lot"], r["preferred"]): r for r in db.execute(
        "SELECT visit_token, product, lot, preferred, status, outcome, reviewed_at FROM cases "
        "WHERE status != 'suspected'")}
    db.execute("DELETE FROM cases")
    rows = db.execute("""
        SELECT v.visit_token, v.patient_token, v.clinic_token, v.visit_date,
               e.product, e.lot, e.admin_date,
               m.preferred, m.soc, m.sentence, m.product_in_sentence, m.temporal_cue,
               m.onset_days, m.term
        FROM visits v
        JOIN exposures e ON e.patient_token = v.patient_token
             AND julianday(v.visit_date) - julianday(e.admin_date) BETWEEN 1 AND ?
        JOIN mentions m ON m.visit_token = v.visit_token
    """, (config.EXPOSURE_WINDOW_DAYS,)).fetchall()
    from .extract import Mention
    for r in rows:
        m = Mention(r["preferred"], r["soc"], r["term"], r["sentence"],
                    r["product_in_sentence"], bool(r["temporal_cue"]), r["onset_days"])
        days = int(round(date.fromisoformat(r["visit_date"]).toordinal()
                         - date.fromisoformat(r["admin_date"]).toordinal()))
        db.execute("INSERT INTO cases (visit_token, patient_token, clinic_token, product, lot, "
                   "preferred, soc, sentence, days_since_dose, onset_days, confidence, event_date, episode) "
                   "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                   (r["visit_token"], r["patient_token"], r["clinic_token"], r["product"],
                    r["lot"], r["preferred"], r["soc"], r["sentence"], days, r["onset_days"],
                    confidence(m, r["product"]), r["visit_date"],
                    episode_key(r["patient_token"], r["visit_date"])))
    # Findings from every other record area. Skip one that repeats a note case
    # for the same animal, dose and event: one report per reaction.
    have = {(r["patient_token"], r["product"], r["lot"], r["preferred"]) for r in db.execute(
        "SELECT patient_token, product, lot, preferred FROM cases")}
    rows = db.execute("""
        SELECT f.record_token, f.patient_token, f.clinic_token, f.record_date, f.source,
               f.preferred, f.soc, f.detail, e.product, e.lot, e.admin_date
        FROM findings f
        JOIN exposures e ON e.patient_token = f.patient_token
             AND julianday(f.record_date) - julianday(e.admin_date) BETWEEN 1 AND ?
        ORDER BY f.record_date""", (config.EXPOSURE_WINDOW_DAYS,)).fetchall()
    n_find = 0
    for r in rows:
        k = (r["patient_token"], r["product"], r["lot"], r["preferred"])
        if k in have:
            continue
        have.add(k)
        days = date.fromisoformat(r["record_date"]).toordinal() - date.fromisoformat(r["admin_date"]).toordinal()
        conf = "low" if r["source"] == "linked_user" else "medium"
        db.execute("INSERT INTO cases (visit_token, patient_token, clinic_token, product, lot, "
                   "preferred, soc, sentence, days_since_dose, onset_days, confidence, source, "
                   "event_date, episode) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                   (r["record_token"], r["patient_token"], r["clinic_token"], r["product"], r["lot"],
                    r["preferred"], r["soc"], r["detail"], days, None, conf, r["source"],
                    r["record_date"], episode_key(r["patient_token"], r["record_date"])))
        n_find += 1
    for (vt, prod, lot, pref), k in kept.items():
        db.execute("UPDATE cases SET status=?, outcome=?, reviewed_at=? WHERE visit_token=? "
                   "AND product=? AND lot=? AND preferred=?",
                   (k["status"], k["outcome"], k["reviewed_at"], vt, prod, lot, pref))
    db.commit()
    return db.execute("SELECT COUNT(*) FROM cases").fetchone()[0]
