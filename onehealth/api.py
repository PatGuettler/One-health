"""Web API and demo UI.

Three audiences, three surfaces (in the live product each is a separate,
authenticated role; the demo has no login):

* /api/pipeline/*  privacy view (demo only: shows raw synthetic notes)
* /api/clinics/*   vet review queue, identities for the vet's OWN clinic only
* /api/sponsor/*   de-identified signals and cases for drug-safety teams
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import analytics, config, evaluate, owner, review, store, synth
from .deid import find_spans
from .vault import Vault

STATIC = Path(__file__).parent / "static"

app = FastAPI(title="One Health Signals (demo)", version="0.1.0")
app.mount("/static", StaticFiles(directory=STATIC), name="static")


@lru_cache(maxsize=1)
def _db():
    if not (config.DATA_DIR / "analytics.db").exists():
        from .__main__ import build
        build(7, 4000)
    return store.connect(config.DATA_DIR / "analytics.db")


@lru_cache(maxsize=1)
def _vault():
    _db()
    return Vault(config.DATA_DIR / "vault.db")


@lru_cache(maxsize=1)
def _quality() -> dict:
    ds = synth.load(config.DATA_DIR / "export")
    return {"extraction": evaluate.extraction_metrics(_db(), _vault(), ds.truth),
            "privacy": evaluate.leak_scan(_db(), _vault())}


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


@app.get("/api/overview")
def overview():
    db = _db()
    one = lambda q: db.execute(q).fetchone()[0]  # noqa: E731
    by_status = {r["status"]: r["n"] for r in
                 db.execute("SELECT status, COUNT(*) n FROM cases GROUP BY status")}
    q = _quality()
    sig = analytics.signals(db)
    return {
        "clinics": one("SELECT COUNT(*) FROM clinics"),
        "patients": one("SELECT COUNT(*) FROM patients"),
        "linked_patients": one("SELECT COUNT(*) FROM patients WHERE n_clinics > 1"),
        "visits": one("SELECT COUNT(*) FROM visits"),
        "doses": one("SELECT COUNT(*) FROM exposures"),
        "redactions": one("SELECT SUM(n_redactions) FROM visits"),
        "cases": by_status,
        "signals": sum(p["n_signals"] for p in sig["products"]),
        "extraction": q["extraction"],
        "leaks": len(q["privacy"]["leaks"]),
        "identifiers_checked": q["privacy"]["identifiers"],
        "audit_chain_valid": _vault().verify_audit_chain(),
    }


@app.get("/api/pipeline/examples")
def pipeline_examples(n: int = 3):
    """DEMO ONLY. Raw notes never leave the vault/clinic in the live product."""
    db, vault = _db(), _vault()
    rows = db.execute("""
        SELECT v.visit_token, v.note_redacted FROM visits v
        WHERE v.visit_token IN (SELECT visit_token FROM cases WHERE confidence='high')
          AND v.n_redactions >= 8 ORDER BY v.visit_token LIMIT ?""", (n,)).fetchall()
    out = []
    for r in rows:
        v = vault.visit(r["visit_token"])
        p = vault.patient_at_clinic(v["clinic_id"], v["local_patient_id"])
        c = vault.clinic(v["clinic_id"])
        o = vault.db.execute("SELECT * FROM owners WHERE owner_id=?", (p["owner_id"],)).fetchone()
        known = {"OWNER": [o["first"], o["last"], f"{o['first']} {o['last']}"], "PET": [p["name"]],
                 "CLINIC": [c["name"]], "ADDRESS": [o["address"], c["address"]],
                 "CITY": [c["city"]], "VET": json.loads(c["vets"]), "ID": [p["local_id"]]}
        spans = find_spans(v["raw_note"], known, p["date_shift_days"])
        out.append({"raw": v["raw_note"], "redacted": r["note_redacted"],
                    "spans": [{"start": s.start, "end": s.end, "label": s.label} for s in spans],
                    "date_shift_days": p["date_shift_days"]})
    return out


@app.get("/api/clinics")
def clinics():
    return review.clinic_list(_vault())


@app.get("/api/clinics/{clinic_id}/queue")
def clinic_queue(clinic_id: str):
    return review.clinic_queue(_db(), _vault(), clinic_id)


class ReviewIn(BaseModel):
    decision: str
    outcome: str | None = None


@app.post("/api/cases/{case_id}/review")
def review_case(case_id: int, body: ReviewIn):
    try:
        return review.review_case(_db(), _vault(), case_id, body.decision, body.outcome)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e


@app.get("/api/cases/{case_id}/report")
def case_report(case_id: int):
    try:
        return review.draft_report(_db(), case_id)
    except KeyError as e:
        raise HTTPException(404, "case not found") from e


@app.get("/api/sponsor/signals")
def sponsor_signals(product: str | None = None):
    return analytics.signals(_db(), product)


@app.get("/api/sponsor/cases")
def sponsor_cases(product: str, event: str | None = None):
    return analytics.sponsor_cases(_db(), product, event)


@app.get("/api/sponsor/lots")
def sponsor_lots(product: str):
    return analytics.lot_breakdown(_db(), product)


@lru_cache(maxsize=1)
def _owner_index() -> dict:
    return owner.owner_index(_db())


@app.get("/api/owner/index")
def owner_lookup_index():
    """Public, aggregated-only data for the pet-owner lookup (cells < 11 suppressed)."""
    return _owner_index()


@app.get("/api/outcomes")
def outcomes():
    return list(review.OUTCOMES)
