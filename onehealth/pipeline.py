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
    data_dir.mkdir(parents=True, exist_ok=True)
    for f in ("vault.db", "analytics.db"):
        (data_dir / f).unlink(missing_ok=True)
    vault = Vault(data_dir / "vault.db")
    db = store.connect(data_dir / "analytics.db")

    clinics = {c.clinic_id: c for c in ds.clinics}
    owners = {o.owner_id: o for o in ds.owners}
    clinic_tok = {c.clinic_id: token("clinic", c.clinic_id) for c in ds.clinics}

    for c in ds.clinics:
        vault.db.execute("INSERT INTO clinics VALUES (?,?,?,?,?,?,?,?)",
                         (clinic_tok[c.clinic_id], c.clinic_id, c.name, c.address, c.city,
                          c.state, c.region, json.dumps(c.vets)))
        db.execute("INSERT INTO clinics VALUES (?,?)", (clinic_tok[c.clinic_id], c.region))
    for o in ds.owners:
        vault.db.execute("INSERT INTO owners VALUES (?,?,?,?,?,?)",
                         (o.owner_id, o.first, o.last, o.phone, o.email, o.address))

    # ---- patients: tokenize (cross-clinic linkage via hashed microchip) -------
    pmap: dict[tuple[str, str], dict] = {}
    clinics_per_token: dict[str, set[str]] = defaultdict(set)
    for p in ds.patients:
        tok = patient_token(p.clinic_id, p.local_id, p.microchip)
        shift = date_shift_days(tok)
        pmap[(p.clinic_id, p.local_id)] = {"token": tok, "shift": shift, "p": p}
        clinics_per_token[tok].add(p.clinic_id)
        vault.db.execute("INSERT INTO patients VALUES (?,?,?,?,?,?,?,?)",
                         (p.clinic_id, p.local_id, tok, p.owner_id, p.name, p.microchip,
                          p.birthdate, shift))
    for (_cid, _lid), info in pmap.items():
        p = info["p"]
        db.execute("INSERT OR IGNORE INTO patients VALUES (?,?,?,?,?)",
                   (info["token"], p.species, p.breed, p.sex,
                    len(clinics_per_token[info["token"]])))

    # ---- visits: redact, shift, extract --------------------------------------
    n_redactions = 0
    for v in ds.visits:
        info = pmap[(v.clinic_id, v.local_patient_id)]
        p, c, o = info["p"], clinics[v.clinic_id], owners[info["p"].owner_id]
        known = {
            "OWNER": [o.first, o.last, f"{o.first} {o.last}"],
            "PET": [p.name],
            "CLINIC": [c.name],
            "ADDRESS": [o.address, c.address],
            "CITY": [c.city],
            "VET": c.vets,
            "ID": [p.local_id],
        }
        red, spans = redact(v.note, known, info["shift"])
        n_redactions += len(spans)
        vtok = token("visit", f"{v.clinic_id}:{v.visit_id}")
        shifted = (date.fromisoformat(v.visit_date) + timedelta(days=info["shift"])).isoformat()
        vault.db.execute("INSERT INTO visits VALUES (?,?,?,?,?,?)",
                         (vtok, v.visit_id, v.clinic_id, v.local_patient_id, v.visit_date, v.note))
        db.execute("INSERT INTO visits VALUES (?,?,?,?,?,?,?)",
                   (vtok, info["token"], clinic_tok[v.clinic_id], shifted,
                    _age(p.birthdate, v.visit_date), red, len(spans)))
        for m in extract(red):
            db.execute("INSERT INTO mentions VALUES (?,?,?,?,?,?,?,?)",
                       (vtok, m.preferred, m.soc, m.term, m.sentence, m.product_in_sentence,
                        int(m.temporal_cue), m.onset_days))

    for a in ds.administrations:
        info = pmap[(a.clinic_id, a.local_patient_id)]
        shifted = (date.fromisoformat(a.admin_date) + timedelta(days=info["shift"])).isoformat()
        db.execute("INSERT INTO exposures (patient_token, clinic_token, visit_token, product, "
                   "lot, admin_date) VALUES (?,?,?,?,?,?)",
                   (info["token"], clinic_tok[a.clinic_id],
                    token("visit", f"{a.clinic_id}:{a.visit_id}"), a.product, a.lot, shifted))
    db.commit()
    vault.db.commit()

    n_cases = build_cases(db)
    vault.audit("ingestion", "ingest_export", {"visits": len(ds.visits), "cases": n_cases})
    return {"visits": len(ds.visits), "redactions": n_redactions, "cases": n_cases,
            "linked_patients": sum(1 for s in clinics_per_token.values() if len(s) > 1)}


def build_cases(db) -> int:
    """A suspected case = an affirmed event in a visit 1..N days after a dose."""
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
    db.commit()
    return len(rows)
