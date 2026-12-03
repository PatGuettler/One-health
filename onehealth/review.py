"""Clinic-side review and the re-identification gateway.

A vet may see identities ONLY for their own clinic's patients (it is their
record). Each such lookup goes through this module and is written to the
vault's hash-chained audit log. Sponsors never reach this module: they see
the de-identified cases in ``analytics.sponsor_cases``.

The vet confirms or dismisses each suspected case and records an outcome.
Confirming a case is the vet's approval to report it: the report is filled
from the chart and queued for the drug maker and the FDA (``submit``). Nothing
is sent for a case the vet hasn't confirmed, and dismissing a case withdraws
any report not yet delivered.
"""

from __future__ import annotations

import random
from datetime import datetime, timezone

from .vault import Vault
from .vocab import PRODUCTS_BY_NAME

OUTCOMES = ("Recovered", "Recovering", "Ongoing", "Died/euthanised", "Unknown")


def clinic_list(vault: Vault) -> list[dict]:
    return [{"clinic_id": r["clinic_id"], "clinic_token": r["clinic_token"], "name": r["name"],
             "region": r["region"]}
            for r in vault.db.execute("SELECT * FROM clinics ORDER BY clinic_id")]


def clinic_queue(db, vault: Vault, clinic_id: str, actor: str = "vet") -> list[dict]:
    clinic = vault.clinic(clinic_id)
    if clinic is None:
        return []
    rows = db.execute("SELECT * FROM cases WHERE clinic_token=? "
                      "ORDER BY status='suspected' DESC, source='linked_user' DESC, "
                      "CASE confidence WHEN 'high' THEN 0 WHEN 'medium' THEN 1 ELSE 2 END, case_id",
                      (clinic["clinic_token"],)).fetchall()
    out = []
    for r in rows:
        v = vault.source(r["visit_token"])
        pat = vault.patient_at_clinic(v["clinic_id"], v["local_patient_id"]) if v else None
        out.append({
            **dict(r),
            "patient_name": pat["name"] if pat else None,
            "patient_id": pat["local_id"] if pat else None,
            "owner": f"{pat['owner_first']} {pat['owner_last']}" if pat else None,
            "visit_date": v["date"] if v else None,
            "raw_note": v["text"] if v else None,
            "record_kind": v["kind"] if v else None,
        })
    vault.audit(actor, "view_clinic_queue", {"clinic_id": clinic_id, "cases": len(out)})
    return out


def review_case(db, vault: Vault, case_id: int, decision: str, outcome: str | None,
                actor: str = "vet") -> dict:
    if decision not in ("confirmed", "dismissed", "suspected"):
        raise ValueError("decision must be confirmed, dismissed or suspected")
    if outcome is not None and outcome not in OUTCOMES:
        raise ValueError(f"outcome must be one of {OUTCOMES}")
    ts = datetime.now(timezone.utc).isoformat()
    db.execute("UPDATE cases SET status=?, outcome=?, reviewed_at=? WHERE case_id=?",
               (decision, outcome, ts, case_id))
    db.commit()
    vault.audit(actor, "review_case", {"case_id": case_id, "decision": decision})
    from . import submit
    if decision == "confirmed":
        submit.enqueue(db, vault, case_id)
    else:
        submit.withdraw(vault, submit.report_key(dict(db.execute(
            "SELECT * FROM cases WHERE case_id=?", (case_id,)).fetchone())))
    return dict(db.execute("SELECT * FROM cases WHERE case_id=?", (case_id,)).fetchone())


def draft_report(db, case_id: int) -> dict:
    """De-identified draft; the vet adds identifying details only when submitting."""
    c = db.execute("""
        SELECT c.*, p.breed, p.sex, p.species, COALESCE(v.age_years, f.age_years) AS age_years
        FROM cases c JOIN patients p ON p.patient_token = c.patient_token
        LEFT JOIN visits v ON v.visit_token = c.visit_token
        LEFT JOIN findings f ON f.record_token = c.visit_token AND f.preferred = c.preferred WHERE c.case_id=?""",
                   (case_id,)).fetchone()
    if c is None:
        raise KeyError(case_id)
    prod = PRODUCTS_BY_NAME[c["product"].lower()]
    return {
        "title": "DRAFT suspected adverse drug event report",
        "status": "Draft - to be reviewed and submitted by the attending veterinarian",
        "product": {"name": c["product"], "class": prod.drug_class, "route": prod.route,
                    "lot": c["lot"], "indication": prod.indication},
        "animal": {"species": c["species"], "breed": c["breed"], "sex": c["sex"],
                   "age_years": c["age_years"]},
        "event": {"preferred_term": c["preferred"], "system_organ_class": c["soc"],
                  "days_since_dose": c["days_since_dose"], "onset_days": c["onset_days"],
                  "outcome": c["outcome"] or "Not yet recorded"},
        "narrative_source": c["sentence"],
        "submit_to": ["Manufacturer (per label contact)", "FDA CVM (Form FDA 1932a)"],
    }


def simulate_reviews(db, vault: Vault, truth: dict[str, list[str]], skip_clinic_ids: set[str],
                     seed: int = 11) -> int:
    """Demo only: stand-in for vets reviewing cases at the other clinics.
    True events are confirmed 95% of the time, false ones dismissed 90%."""
    r = random.Random(seed)
    skip = {vault.clinic(c)["clinic_token"] for c in skip_clinic_ids}
    n = 0
    for row in db.execute("SELECT case_id, visit_token, clinic_token, preferred, source FROM cases"):
        if row["clinic_token"] in skip:
            continue
        v = vault.visit(row["visit_token"])
        if v is None:   # labs, vitals, documents, owner reports: mostly real, measured or described
            real = r.random() < (0.9 if row["source"] in ("lab", "vital") else 0.75)
        else:
            real = row["preferred"] in truth.get(v["visit_id"], [])
        if real:
            decision = "confirmed" if r.random() < 0.95 else "dismissed"
        else:
            decision = "dismissed" if r.random() < 0.9 else "confirmed"
        outcome = r.choice(OUTCOMES[:3]) if decision == "confirmed" else None
        db.execute("UPDATE cases SET status=?, outcome=?, reviewed_at='simulated' "
                   "WHERE case_id=?", (decision, outcome, row["case_id"]))
        n += 1
    db.commit()
    vault.audit("simulator", "simulate_reviews", {"cases": n})
    return n
