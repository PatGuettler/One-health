"""Patient and client search for a clinic's own staff.

Identities stay at the clinic: these reads come from the vault, for one clinic
at a time, and every read is written to the audit log. Nothing here goes to
analytics, sponsors or the public site.

``directory`` lists every patient at the clinic with its client, small enough
for the page to filter as the vet types. ``chart`` is one animal's record:
client, medicines, flagged reactions, visits, vitals, labs out of range,
documents, and who is linked through the owner app.
"""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import date, timedelta

from .vault import Vault

KIND = {"diagnosis": "Diagnosis", "document:callback": "Callback", "document:referral": "Referral",
        "linked_user:owner": "Owner report", "linked_user:sitter": "Sitter report",
        "linked_user:caregiver": "Caregiver report", "linked_vital:weight_kg": "Weight from owner"}


def _species(db) -> dict[str, dict]:
    return {r["patient_token"]: dict(r) for r in db.execute("SELECT patient_token, species, breed, sex FROM patients")}


def directory(vault: Vault, db, clinic_id: str, actor: str = "vet") -> list[dict]:
    """Every patient at one clinic, with its client: what the search box filters."""
    sp = _species(db)
    c = vault.clinic(clinic_id)
    if c is None:
        raise KeyError(clinic_id)
    open_cases = defaultdict(int)
    for r in db.execute("SELECT patient_token, COUNT(DISTINCT episode) n FROM cases WHERE clinic_token=? "
                        "AND status='suspected' GROUP BY patient_token", (c["clinic_token"],)):
        open_cases[r["patient_token"]] = r["n"]
    last = {r[0]: r[1] for r in vault.db.execute(
        "SELECT local_patient_id, MAX(visit_date) FROM visits WHERE clinic_id=? GROUP BY 1", (clinic_id,))}
    out = []
    for r in vault.db.execute("""SELECT p.local_id, p.name, p.microchip, p.patient_token,
                                        o.first, o.last, o.phone, o.email
                                 FROM patients p JOIN owners o ON o.owner_id = p.owner_id
                                 WHERE p.clinic_id=? ORDER BY p.name, o.last""", (clinic_id,)):
        a = sp.get(r["patient_token"], {})
        out.append({"id": r["local_id"], "name": r["name"], "species": a.get("species"), "breed": a.get("breed"),
                    "owner": f"{r['first']} {r['last']}", "phone": r["phone"], "email": r["email"],
                    "chip": r["microchip"] or "", "last_visit": last.get(r["local_id"]),
                    "to_review": open_cases.get(r["patient_token"], 0)})
    vault.audit(actor, "view_patient_directory", {"clinic_id": clinic_id, "patients": len(out)})
    return out


def chart(vault: Vault, db, clinic_id: str, patient_id: str, actor: str = "vet") -> dict:
    p = vault.db.execute("""SELECT p.*, o.first, o.last, o.phone, o.email, o.address FROM patients p
                            JOIN owners o ON o.owner_id = p.owner_id WHERE p.clinic_id=? AND p.local_id=?""",
                         (clinic_id, patient_id)).fetchone()
    if p is None:
        raise KeyError(patient_id)
    shift = p["date_shift_days"]
    real = lambda d: (date.fromisoformat(d[:10]) - timedelta(days=shift)).isoformat()  # noqa: E731
    a = db.execute("SELECT species, breed, sex FROM patients WHERE patient_token=?", (p["patient_token"],)).fetchone()
    meds = [{"product": r["product"], "lot": r["lot"], "date": real(r["admin_date"])}
            for r in db.execute("SELECT product, lot, admin_date FROM exposures WHERE patient_token=? "
                                "ORDER BY admin_date DESC", (p["patient_token"],))]
    flagged = [{"case_id": r["case_id"], "episode": r["episode"], "product": r["product"], "event": r["preferred"],
                "status": r["status"], "date": real(r["event_date"]) if r["event_date"] else None}
               for r in db.execute("SELECT * FROM cases WHERE patient_token=? ORDER BY event_date DESC, case_id",
                                   (p["patient_token"],))]
    visits = [{"date": r["visit_date"], "note": r["raw_note"]}
              for r in vault.db.execute("SELECT visit_date, raw_note FROM visits WHERE clinic_id=? AND local_patient_id=? "
                                        "ORDER BY visit_date DESC", (clinic_id, patient_id))]
    vitals, labs, notes = {}, [], []
    for r in vault.db.execute("SELECT kind, record_date, raw FROM records WHERE clinic_id=? AND local_patient_id=? "
                              "ORDER BY record_date DESC", (clinic_id, patient_id)):
        k = r["kind"]
        if k.startswith("vital:"):
            vitals.setdefault(k[6:], {"value": r["raw"], "date": r["record_date"]})
        elif k == "lab":
            x = json.loads(r["raw"])
            try:
                v, lo, hi = float(x["value"]), float(x["low"]), float(x["high"])
            except (KeyError, TypeError, ValueError):
                continue
            if not lo <= v <= hi:
                labs.append({"date": x["date"], "test": x["test"], "value": x["value"], "unit": x.get("unit", ""),
                             "range": f"{x['low']}–{x['high']}", "flag": "high" if v > hi else "low"})
        else:
            notes.append({"date": r["record_date"], "kind": KIND.get(k, k.split(":")[-1].title()), "text": r["raw"]})
    people = []
    if vault.db.execute("SELECT 1 FROM sqlite_master WHERE name='links'").fetchone():
        people = [{"role": r["role"], "contact": r["contact"], "since": (r["verified_at"] or "")[:10]}
                  for r in vault.db.execute("""SELECT l.role, l.verified_at, u.contact FROM links l
                        JOIN users u ON u.user_id=l.user_id WHERE l.clinic_id=? AND l.local_patient_id=?
                        AND l.revoked_at IS NULL ORDER BY l.role != 'owner'""", (clinic_id, patient_id))]
    vault.audit(actor, "view_patient_chart", {"clinic_id": clinic_id, "patient_id": patient_id})
    return {"id": patient_id, "clinic": vault.clinic(clinic_id)["name"], "name": p["name"],
            "species": a["species"] if a else None, "breed": a["breed"] if a else None, "sex": a["sex"] if a else None,
            "born": p["birthdate"], "chip": p["microchip"] or "",
            "client": {"name": f"{p['first']} {p['last']}", "phone": p["phone"], "email": p["email"],
                       "address": p["address"]},
            "medicines": meds, "flagged": flagged, "visits": visits, "vitals": vitals,
            "labs_out_of_range": labs[:20], "notes": notes[:30], "linked": people}
