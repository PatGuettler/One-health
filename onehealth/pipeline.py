"""Ingestion pipeline: PIMS export -> vault + de-identified analytics store.

    export ──► tokenize ──► vault (identities, raw notes)
                 │
                 └─► redact + date-shift ──► extract events ──► link exposures ──► cases

In the live product the same steps run either in the hosted ingestion enclave
or inside the on-site edge agent (see docs/11-architecture-and-deployment.md).
"""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

from . import config, store
from .deid import redact
from .extract import confidence, extract
from .synth import Dataset
from .vault import Vault, date_shift_days, patient_token, token


def _age(birth: str, on: str) -> int:
    b, d = date.fromisoformat(birth), date.fromisoformat(on)
    return d.year - b.year - ((d.month, d.day) < (b.month, b.day))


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

    patients: dict[tuple[str, str], dict] = {}
    clinics: dict[str, dict] = {}
    owners: dict[str, dict] = {}

    def patient(cid: str, lid: str) -> dict:
        if (cid, lid) not in patients:
            row = vault.patient_at_clinic(cid, lid)
            if row is None:
                raise KeyError(f"unknown patient {cid}/{lid}")
            patients[(cid, lid)] = dict(row)
        return patients[(cid, lid)]

    def clinic(cid: str) -> dict:
        if cid not in clinics:
            clinics[cid] = dict(vault.clinic(cid))
        return clinics[cid]

    def owner(oid: str) -> dict:
        if oid not in owners:
            row = vault.db.execute("SELECT * FROM owners WHERE owner_id=?", (oid,)).fetchone()
            owners[oid] = dict(row) if row else {"first": "", "last": "", "address": ""}
        return owners[oid]

    # ---- visits: redact, shift, extract --------------------------------------
    n_redactions = 0
    for v in ds.visits:
        p, c = patient(v.clinic_id, v.local_patient_id), clinic(v.clinic_id)
        o = owner(p["owner_id"])
        known = {
            "OWNER": [o["first"], o["last"], f"{o['first']} {o['last']}"],
            "PET": [p["name"]],
            "CLINIC": [c["name"]],
            "ADDRESS": [o["address"], c["address"]],
            "CITY": [c["city"]],
            "VET": json.loads(c["vets"]),
            "ID": [p["local_id"]],
        }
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
    db.commit()
    vault.db.commit()
    return {"visits": len(ds.visits), "doses": len(ds.administrations),
            "redactions": n_redactions,
            "linked_patients": sum(1 for r in links if r["n"] > 1)}


def build_cases(db) -> int:
    """A suspected case = an affirmed event in a visit 1..N days after a dose.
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
                   "preferred, soc, sentence, days_since_dose, onset_days, confidence) "
                   "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                   (r["visit_token"], r["patient_token"], r["clinic_token"], r["product"],
                    r["lot"], r["preferred"], r["soc"], r["sentence"], days, r["onset_days"],
                    confidence(m, r["product"])))
    for (vt, prod, lot, pref), k in kept.items():
        db.execute("UPDATE cases SET status=?, outcome=?, reviewed_at=? WHERE visit_token=? "
                   "AND product=? AND lot=? AND preferred=?",
                   (k["status"], k["outcome"], k["reviewed_at"], vt, prod, lot, pref))
    db.commit()
    return len(rows)
