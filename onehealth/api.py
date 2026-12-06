"""Web API and demo UI.

Three audiences, three surfaces (in the live product each is a separate,
authenticated role; the demo has no login):

* /api/pipeline/*  privacy view (demo only: shows raw synthetic notes)
* /api/clinics/*   vet review queue, identities for the vet's OWN clinic only
* /api/sponsor/*   de-identified signals and cases for drug-safety teams
"""

from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path

from datetime import date

from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import analytics, config, demand, evaluate, fda_reports, patients, linked, notify, owner, review, store, synth
from .deid import find_spans
from .vault import Vault

STATIC = Path(__file__).parent / "static"

app = FastAPI(title="One Health Signals (demo)", version="0.1.0")
app.mount("/static", StaticFiles(directory=STATIC), name="static")
if os.environ.get("ONEHEALTH_ALLOWED_ORIGINS"):   # e.g. the public site on another domain
    from fastapi.middleware.cors import CORSMiddleware
    app.add_middleware(CORSMiddleware, allow_origins=os.environ["ONEHEALTH_ALLOWED_ORIGINS"].split(","),
                       allow_methods=["GET", "POST"], allow_headers=["Content-Type", "Authorization"])
SITE = Path(__file__).parent.parent / "site"
if SITE.exists():   # the public pages, so they can reach the API on the same origin
    app.mount("/site", StaticFiles(directory=SITE, html=True), name="site")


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
        "other_records": _vcount("records"),
        "linked_users": _vcount("users"),
    }


def _vcount(table: str) -> int:
    v = _vault().db
    if not v.execute("SELECT 1 FROM sqlite_master WHERE name=?", (table,)).fetchone():
        return 0
    return v.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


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
    reason: str | None = None
    comment: str | None = None


@app.get("/api/clinics/{clinic_id}/patients")
def clinic_patients(clinic_id: str):
    """Every patient at the clinic with its client, for the staff search box. Clinic staff only."""
    return _guard(patients.directory, _vault(), _db(), clinic_id)


@app.get("/api/clinics/{clinic_id}/patients/{patient_id}")
def clinic_patient(clinic_id: str, patient_id: str):
    return _guard(patients.chart, _vault(), _db(), clinic_id, patient_id)


@app.post("/api/cases/{case_id}/review")
def review_case(case_id: int, body: ReviewIn):
    try:
        return review.review_case(_db(), _vault(), case_id, body.decision, body.outcome,
                                  reason=body.reason, comment=body.comment)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    except KeyError as e:
        raise HTTPException(404, "case not found") from e


class PairDecision(BaseModel):
    case_id: int
    decision: str
    reason: str | None = None
    comment: str | None = None


class EpisodeReviewIn(BaseModel):
    decisions: list[PairDecision]
    outcome: str | None = None


@app.post("/api/episodes/{episode}/review")
def review_episode(episode: str, body: EpisodeReviewIn):
    """All of one animal's medicines and reactions for one day, decided together.
    Confirmed pairs go out as one report; each 'not related' needs a reason."""
    try:
        return review.review_episode(_db(), _vault(), episode, [d.model_dump() for d in body.decisions],
                                     body.outcome)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    except KeyError as e:
        raise HTTPException(404, "not found") from e


@app.get("/api/review/reasons")
def review_reasons():
    return [{"reason": k, "label": v} for k, v in review.REASONS.items()]


@app.get("/api/feedback")
def feedback():
    """What vets' 'not related' decisions tell the detector (de-identified)."""
    return review.feedback_summary(_db())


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


# ---- owner and caregiver app ---------------------------------------------------
# Linked, verified outside users. Every route below needs a session except the
# two that create one; every action is checked against the user's own links.

class LinkIn(BaseModel):
    contact: str
    clinic_id: str | None = None
    patient_id: str | None = None
    microchip: str | None = None


class VerifyIn(BaseModel):
    request_id: str
    code: str


class ReportIn(BaseModel):
    text: str = ""
    date: str | None = None
    weight_kg: float | None = None
    temp_c: float | None = None


class InviteIn(BaseModel):
    contact: str
    role: str


def _user(authorization: str | None) -> str:
    try:
        return linked.user_from_token((authorization or "").removeprefix("Bearer ").strip())
    except PermissionError as e:
        raise HTTPException(401, str(e)) from e


def _guard(fn, *a, **kw):
    try:
        return fn(*a, **kw)
    except PermissionError as e:
        raise HTTPException(403, str(e)) from e
    except (KeyError, ValueError) as e:
        raise HTTPException(400, str(e)) from e


@app.get("/api/app/clinics")
def app_clinics():
    return [{"clinic_id": c["clinic_id"], "name": c["name"]} for c in review.clinic_list(_vault())]


@app.post("/api/link/request")
def link_request(body: LinkIn):
    if not (body.microchip or (body.clinic_id and body.patient_id)):
        raise HTTPException(400, "give a microchip, or a clinic and patient ID")
    rid = linked.request_owner_link(_vault(), body.contact, notify.from_env(), body.clinic_id,
                                    body.patient_id, body.microchip)
    return {"request_id": rid, "sent_to": "the phone or email your clinic has on file"}


@app.post("/api/link/verify")
def link_verify(body: VerifyIn):
    uid = _guard(linked.verify, _vault(), body.request_id, body.code)
    return {"token": linked.session_token(uid), "user_id": uid}


@app.get("/api/me/animals")
def me_animals(authorization: str | None = Header(None)):
    return linked.my_animals(_vault(), _user(authorization))


@app.get("/api/me/animals/{clinic_id}/{patient_id}")
def me_animal(clinic_id: str, patient_id: str, authorization: str | None = Header(None)):
    return _guard(linked.animal_detail, _vault(), _db(), _user(authorization), clinic_id, patient_id)


@app.post("/api/me/animals/{clinic_id}/{patient_id}/reports")
def me_report(clinic_id: str, patient_id: str, body: ReportIn, authorization: str | None = Header(None)):
    if not (body.text.strip() or body.weight_kg or body.temp_c):
        raise HTTPException(400, "tell us what you're seeing")
    res = _guard(linked.submit_report, _vault(), _db(), _user(authorization), clinic_id, patient_id,
                 body.date or date.today().isoformat(), body.text, body.weight_kg, body.temp_c)
    _owner_index.cache_clear()
    return {**res, "sent_to": _vault().clinic(clinic_id)["name"]}


@app.post("/api/me/animals/{clinic_id}/{patient_id}/invite")
def me_invite(clinic_id: str, patient_id: str, body: InviteIn, authorization: str | None = Header(None)):
    rid = _guard(linked.invite, _vault(), _user(authorization), clinic_id, patient_id, body.contact,
                 body.role, notify.from_env())
    return {"request_id": rid}


@app.delete("/api/me/animals/{clinic_id}/{patient_id}/people/{user_id}")
def me_remove(clinic_id: str, patient_id: str, user_id: str, authorization: str | None = Header(None)):
    _guard(linked.revoke, _vault(), _user(authorization), user_id, clinic_id, patient_id)
    return {"removed": user_id}


# ---- reporting to FDA in the reporter's name (site/report/) -------------------

@lru_cache(maxsize=1)
def _fda_db():
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    return fda_reports.connect()


class FdaCodeIn(BaseModel):
    email: str


class FdaVerifyIn(BaseModel):
    request_id: str
    code: str
    email: str


class FdaReportIn(BaseModel):
    pdf_base64: str
    file_name: str = ""
    consent: bool = False
    reporter: dict
    summary: dict = {}


@app.get("/api/fda-reports/status")
def fda_status():
    return fda_reports.status()


@app.post("/api/fda-reports/code")
def fda_code(body: FdaCodeIn):
    rid, code = _guard(fda_reports.request_code, _fda_db(), body.email)
    out = {"request_id": rid}
    if notify.dev_mode() and not config.is_production():
        out["dev_code"] = code   # development only: there is no real inbox to read it from
    return out


@app.post("/api/fda-reports/verify")
def fda_verify(body: FdaVerifyIn):
    return {"token": _guard(fda_reports.verify, _fda_db(), body.request_id, body.code, body.email)}


@app.post("/api/fda-reports")
def fda_send(body: FdaReportIn, authorization: str | None = Header(None)):
    try:
        return fda_reports.submit(_fda_db(), authorization or "", body.reporter, body.summary, body.pdf_base64,
                                  body.file_name, body.consent)
    except PermissionError as e:
        raise HTTPException(403, str(e)) from e
    except (KeyError, ValueError) as e:
        raise HTTPException(400, str(e)) from e
    except RuntimeError as e:
        raise HTTPException(503, str(e)) from e


@app.get("/api/dev/messages")
def dev_messages(after: int = 0):
    """Development only: codes that would have been texted or emailed."""
    if not notify.dev_mode():
        raise HTTPException(404, "not found")
    return notify.DEV_INBOX.since(after)


@app.get("/api/app/samples")
def app_samples():
    """Development only: clients on file to try the owner app with."""
    if not notify.dev_mode():
        raise HTTPException(404, "not found")
    return linked.sample_clients(_vault(), _db(), "C1")


@app.get("/api/app/vocab")
def app_vocab():
    """Terms the app can recognise (used by the offline/static app to preview)."""
    from .vocab import EVENTS, HYPOTHETICAL_CUES, NEGATION_CUES
    return {"terms": {e.preferred: list(e.lexicon) for e in EVENTS},
            "soc": {e.preferred: e.soc for e in EVENTS},
            "negation": list(NEGATION_CUES), "hypothetical": list(HYPOTHETICAL_CUES)}



# ---- owners asking their vet to join (onehealth/demand.py) ----

@lru_cache(maxsize=1)
def _demand():
    return demand.connect()


class VetRequestIn(BaseModel):
    owner_email: str
    practice_name: str
    practice_city: str = ""
    practice_email: str = ""
    practice_phone: str = ""
    owner_name: str = ""
    pet_name: str = ""
    species: str = ""
    may_name: bool = False
    send_for_me: bool = True


@app.get("/api/vet-requests/ping")
def vet_requests_ping():
    return {"ok": True}


@app.post("/api/vet-requests")
def vet_request(body: VetRequestIn):
    return _guard(demand.ask, _demand(), notify.from_env(), **body.model_dump())


def _page(title: str, text: str) -> HTMLResponse:
    return HTMLResponse(f"""<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title><style>body{{font:17px/1.5 system-ui,sans-serif;max-width:560px;margin:64px auto;padding:0 16px;
color:#17191c;background:#fff}}@media(prefers-color-scheme:dark){{body{{color:#eef0f2;background:#121416}}a{{color:#6aabf1}}}}</style>
<h1>{title}</h1><p>{text}</p><p><a href="{demand.public_url()}products/">Check a pet product</a></p>""")


@app.get("/api/vet-requests/confirm/{token}")
def vet_request_confirm(token: str):
    try:
        r = demand.confirm(_demand(), notify.from_env(), token)
    except KeyError as e:
        return _page("Link already used", str(e).strip("'").capitalize() + ".")
    who = "You're the first client" if r["count"] == 1 else f"{r['count']} clients have now asked"
    sent = (" We've emailed the practice for you." if r["emailed"] else
            " We'll include you in our next note to the practice." if r["has_email"] else
            " We don't have the practice's email yet, so please send or call with the message we gave you.")
    return _page("Thanks, you're counted", f"{who} to ask {r['practice']} to connect.{sent} "
                 "We'll email you when they join.")


@app.get("/api/vet-requests/opt-out")
def vet_request_opt_out(c: str, t: str):
    try:
        demand.opt_out(_demand(), c, t)
    except PermissionError:
        raise HTTPException(403, "invalid link")
    return _page("Unsubscribed", "Your practice won't get any more of these emails from us.")


@app.get("/api/vet-requests/top")
def vet_requests_top():
    """Operator: practices ranked by how many of their clients asked."""
    if not notify.dev_mode():
        raise HTTPException(404, "not found")
    return demand.top(_demand())
