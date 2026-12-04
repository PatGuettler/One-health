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


# Why a vet said "not related". Each one, with the vet's comment, is kept as a
# labelled example for the side-effect detector (see feedback_summary/examples).
REASONS = {
    "not_happened": "Didn't happen (the record was misread)",
    "other_cause": "Another cause (illness, diet, existing condition)",
    "wrong_drug": "Happened, but not linked to this medicine",
    "too_vague": "Not enough information",
    "duplicate": "Already reported",
}


def _redact_comment(vault: Vault, case: dict, comment: str | None) -> str | None:
    """Vet comments may name the pet or owner: strip identities before they
    reach the analytics store."""
    comment = (comment or "").strip()[:500]
    if not comment:
        return None
    from .deid import redact
    from .pipeline import Lookup
    src = vault.source(case["visit_token"])
    if src is None:
        return comment
    look = Lookup(vault)
    p = look.patient(src["clinic_id"], src["local_patient_id"])
    return redact(comment, look.known(p, look.clinic(src["clinic_id"])), p["date_shift_days"])[0]


def _decide(db, vault: Vault, case: dict, decision: str, outcome: str | None,
            reason: str | None, comment: str | None, ts: str) -> None:
    if decision not in ("confirmed", "dismissed", "suspected"):
        raise ValueError("decision must be confirmed, dismissed or suspected")
    if outcome is not None and outcome not in OUTCOMES:
        raise ValueError(f"outcome must be one of {OUTCOMES}")
    if decision == "dismissed" and reason not in REASONS:
        raise ValueError(f"a dismissal needs a reason: one of {list(REASONS)}")
    db.execute("UPDATE cases SET status=?, outcome=?, reviewed_at=? WHERE case_id=?",
               (decision, outcome if decision == "confirmed" else None, ts, case["case_id"]))
    key = (case["visit_token"], case["product"], case["lot"], case["preferred"])
    if decision == "dismissed":
        db.execute("INSERT OR REPLACE INTO feedback VALUES (?,?,?,?,?,?,?,?,?)",
                   (*key, case["source"] or "note", case["sentence"], reason,
                    _redact_comment(vault, case, comment), ts))
    else:
        db.execute("DELETE FROM feedback WHERE visit_token=? AND product=? AND lot=? AND preferred=?", key)


def review_episode(db, vault: Vault, episode: str, decisions: list[dict], outcome: str | None,
                   actor: str = "vet") -> dict:
    """The vet's decision on one animal's day: for each medicine-reaction pair,
    related (confirmed) or not (dismissed, with a reason). Every confirmed pair
    goes out in ONE report naming all the medicines and reactions; if none is
    confirmed, any unsent report is withdrawn."""
    cases = {r["case_id"]: dict(r) for r in db.execute("SELECT * FROM cases WHERE episode=?", (episode,))}
    if not cases:
        raise KeyError(episode)
    ts = datetime.now(timezone.utc).isoformat()
    for d in decisions:
        c = cases.get(int(d["case_id"]))
        if c is None:
            raise ValueError(f"case {d['case_id']} is not part of this review")
        _decide(db, vault, c, d["decision"], outcome, d.get("reason"), d.get("comment"), ts)
    db.commit()
    vault.audit(actor, "review_episode", {"episode": episode, "decisions": [
        {"case_id": int(d["case_id"]), "decision": d["decision"]} for d in decisions]})
    from . import submit
    key = submit.sync_report(db, vault, episode)
    rows = [dict(r) for r in db.execute("SELECT * FROM cases WHERE episode=? ORDER BY case_id", (episode,))]
    return {"episode": episode, "report_key": key, "cases": rows}


def review_case(db, vault: Vault, case_id: int, decision: str, outcome: str | None,
                actor: str = "vet", reason: str | None = None, comment: str | None = None) -> dict:
    """One pair on its own (same rules as review_episode)."""
    row = db.execute("SELECT episode FROM cases WHERE case_id=?", (case_id,)).fetchone()
    if row is None:
        raise KeyError(case_id)
    review_episode(db, vault, row["episode"], [{"case_id": case_id, "decision": decision,
                                                "reason": reason, "comment": comment}], outcome, actor)
    return dict(db.execute("SELECT * FROM cases WHERE case_id=?", (case_id,)).fetchone())


def feedback_summary(db, recent: int = 8) -> dict:
    """What vets are telling the detector, network-wide, de-identified."""
    total = db.execute("SELECT COUNT(*) FROM cases WHERE status != 'suspected'").fetchone()[0]
    rows = db.execute("SELECT * FROM feedback").fetchall()
    by_reason = {k: 0 for k in REASONS}
    by_term: dict[str, list[int]] = {}
    for r in rows:
        by_reason[r["reason"]] = by_reason.get(r["reason"], 0) + 1
    for r in db.execute("SELECT preferred, source, status FROM cases WHERE status != 'suspected'"):
        t = by_term.setdefault(f'{r["preferred"]}|{r["source"] or "note"}', [0, 0])
        t[0] += 1
        t[1] += r["status"] == "dismissed"
    flagged = sorted(([k.split("|")[0], k.split("|")[1], n, d] for k, (n, d) in by_term.items()
                      if n >= 10 and d / n >= 0.3), key=lambda x: -x[3] / x[2])
    return {
        "reviewed": total, "not_related": len(rows),
        "reasons": [{"reason": k, "label": REASONS.get(k, k), "n": n} for k, n in by_reason.items()],
        "flagged": [{"event": e, "source": s, "reviewed": n, "not_related": d} for e, s, n, d in flagged[:6]],
        "comments": [{"event": r["preferred"], "product": r["product"], "source": r["source"],
                      "reason": REASONS.get(r["reason"], r["reason"]), "comment": r["comment"]}
                     for r in db.execute("SELECT * FROM feedback WHERE comment IS NOT NULL "
                                         "ORDER BY rowid DESC LIMIT ?", (recent,))],
    }


def feedback_examples(db):
    """Labelled, de-identified examples for tuning the detector: every
    reviewed pair, with the vet's reason and comment when it was rejected."""
    for r in db.execute("""SELECT c.preferred, c.product, c.source, c.sentence, c.status,
                                  f.reason, f.comment
                           FROM cases c LEFT JOIN feedback f ON f.visit_token=c.visit_token
                             AND f.product=c.product AND f.lot=c.lot AND f.preferred=c.preferred
                           WHERE c.status != 'suspected' ORDER BY c.case_id"""):
        yield {"text": r["sentence"], "event": r["preferred"], "product": r["product"],
               "source": r["source"] or "note", "label": "related" if r["status"] == "confirmed" else "not_related",
               "reason": r["reason"], "comment": r["comment"]}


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


SIM_COMMENTS = {   # demo only: the kind of thing vets write
    "not_happened": ["Note says it did NOT vomit.", "That was a question to the owner, not a finding.",
                     "Picked up the history section, not today's exam.", "Owner was asked to watch for it; it never happened."],
    "other_cause": ["Known kidney disease, values stable for a year.", "Ate something in the yard the day before.",
                    "Diet change the same week.", "Post-op, expected after surgery."],
    "wrong_drug": ["Started before this dose.", "Other medicine more likely: started the same week.",
                   "Dose was for a different animal in the household."],
    "too_vague": ["Owner unsure when it started."],
    "duplicate": ["Called the maker about this one already."],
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
        if decision == "dismissed":
            reason = r.choices(list(SIM_COMMENTS), weights=[40, 30, 20, 8, 2])[0]
            comment = r.choice(SIM_COMMENTS[reason]) if r.random() < 0.25 else None
            c = db.execute("SELECT * FROM cases WHERE case_id=?", (row["case_id"],)).fetchone()
            db.execute("INSERT OR REPLACE INTO feedback VALUES (?,?,?,?,?,?,?,?,?)",
                       (c["visit_token"], c["product"], c["lot"], c["preferred"], c["source"] or "note",
                        c["sentence"], reason, comment, f"simulated-{n:06d}"))
        n += 1
    db.commit()
    vault.audit("simulator", "simulate_reviews", {"cases": n})
    return n
