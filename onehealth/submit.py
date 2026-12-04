"""Send vet-confirmed reports to the drug maker and the FDA.

The vet's "confirm" click is the approval to send. The report is assembled
on the clinic side, next to the vault, because only there are the real dates
known. It carries no owner or pet identity: the FDA and drug makers don't
need them. The reporter is the clinic.

    review_episode ──► one report per animal and day (all confirmed medicines
                       and reactions) ──► outbox (vault DB) ──► each destination,
                       retried until delivered

Payload: the VICH GL42 data elements that FDA CVM uses for animal drug
adverse event reports (GFI #188), as JSON. Destinations:

    FolderSink  writes one file per report: point it at the outbound folder of
                the FDA Electronic Submissions Gateway client (AS2), or an SFTP
                pickup a drug maker provides
    HttpSink    POSTs the JSON to a drug maker's or partner's intake API

The HL7 ICSR (VICH GL35) XML that the Gateway requires is generated from this
payload by a serializer validated against CVM's published schema and
vocabulary files; that step is listed in docs/14 as not yet built.
"""

from __future__ import annotations

import hashlib
import json
import os
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

from .vault import Vault
from .vocab import PRODUCTS_BY_NAME

OUTBOX_SCHEMA = """
CREATE TABLE IF NOT EXISTS outbox (
  report_key TEXT PRIMARY KEY, episode TEXT, created_at TEXT, status TEXT,
  payload TEXT);
CREATE TABLE IF NOT EXISTS deliveries (
  report_key TEXT, destination TEXT, status TEXT, attempts INTEGER DEFAULT 0,
  next_try TEXT, sent_at TEXT, error TEXT, PRIMARY KEY (report_key, destination));
"""
MAX_ATTEMPTS = 8
OUTCOME_GL42 = {"Recovered": "Recovered/Normal", "Recovering": "Ongoing",
                "Ongoing": "Ongoing", "Died/euthanised": "Died", "Unknown": "Unknown"}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def ensure(vault: Vault) -> None:
    vault.db.executescript(OUTBOX_SCHEMA)


def report_key(episode: str) -> str:
    return hashlib.sha256(f"report|{episode}".encode()).hexdigest()[:24]


SOURCE_LABEL = {"note": "Veterinary record", "lab": "Laboratory result", "vital": "Recorded vital sign",
                "diagnosis": "Diagnosis", "document": "Clinical document",
                "linked_user": "Reported by a verified owner or caregiver, confirmed by the veterinarian"}


def build_payload(db, vault: Vault, episode: str, reporter_name: str | None = None) -> dict | None:
    """One report for one animal's day: every medicine and every reaction the
    vet confirmed, plus which medicine the vet linked to which reaction.
    None if the vet confirmed nothing."""
    cs = db.execute("""
        SELECT c.*, p.species, p.breed, p.sex, v.age_years
        FROM cases c JOIN patients p ON p.patient_token = c.patient_token
        LEFT JOIN visits v ON v.visit_token = c.visit_token
        WHERE c.episode=? AND c.status='confirmed' ORDER BY c.case_id""", (episode,)).fetchall()
    if not cs:
        return None
    c0 = cs[0]
    src = vault.source(c0["visit_token"])            # real date, clinic side only
    clinic = vault.clinic(src["clinic_id"])
    seen = date.fromisoformat(src["date"])
    age = next((c["age_years"] for c in cs if c["age_years"] is not None), None)
    if age is None:                                  # non-visit record: work it out clinic-side
        b = date.fromisoformat(vault.patient_at_clinic(src["clinic_id"], src["local_patient_id"])["birthdate"])
        age = seen.year - b.year - ((seen.month, seen.day) < (b.month, b.day))
    products: dict[tuple, dict] = {}
    events: dict[str, dict] = {}
    pairs, narrative, sources = [], [], []
    for c in cs:
        exposed = (seen - timedelta(days=c["days_since_dose"])).isoformat()
        prod = PRODUCTS_BY_NAME.get(c["product"].lower())
        pr = products.setdefault((c["product"], c["lot"]), {
            "name": c["product"], "lot": c["lot"], "route": prod.route if prod else None,
            "first_exposure": exposed, "last_exposure": exposed})
        pr["first_exposure"], pr["last_exposure"] = min(pr["first_exposure"], exposed), max(pr["last_exposure"], exposed)
        onset = (date.fromisoformat(exposed) + timedelta(days=c["onset_days"])).isoformat() \
            if c["onset_days"] is not None else seen.isoformat()
        ev = events.setdefault(c["preferred"], {
            "term": c["preferred"], "terminology": "VeDDRA preferred term",
            "system_organ_class": c["soc"], "onset": onset, "seen": seen.isoformat()})
        ev["onset"] = min(ev["onset"], onset)
        pairs.append({"product": c["product"], "lot": c["lot"], "event": c["preferred"],
                      "assessment": "Related (attending veterinarian)"})
        if c["sentence"] not in narrative:
            narrative.append(c["sentence"])
        lab = SOURCE_LABEL.get(c["source"] or "note", "Veterinary record")
        if lab not in sources:
            sources.append(lab)
    outcome = OUTCOME_GL42.get(c0["outcome"] or "Unknown", "Unknown")
    for ev in events.values():
        ev.update(outcome=outcome, serious=c0["outcome"] == "Died/euthanised")
    key = report_key(episode)
    return {
        "standard": "VICH GL42 data elements (FDA CVM GFI #188), JSON",
        "report": {"unique_id": f"US-OHS-{key}", "type": "Spontaneous",
                   "first_received": _now().date().isoformat(), "country": "US"},
        "reporter": {"type": "Veterinarian", "name": reporter_name or "Attending veterinarian",
                     "organisation": clinic["name"], "state": clinic["state"], "country": "US"},
        "animal": {"species": c0["species"], "breed": c0["breed"], "sex": c0["sex"],
                   "age_years": age, "number_treated": 1, "number_affected": 1},
        "products": list(products.values()),
        "events": list(events.values()),
        "assessments": pairs,
        "narrative": " ".join(narrative),
        "sources": sources,
    }


def sync_report(db, vault: Vault, episode: str, reporter_name: str | None = None) -> str | None:
    """Bring the outbox in line with the vet's decisions for this episode.

    Nothing confirmed: withdraw anything not yet delivered. Otherwise queue the
    report, replacing an unsent one. If it was already delivered and the vet
    has since changed what it says, a follow-up report goes out under the same
    case number (GL42 follow-ups), so nobody gets the same report twice."""
    ensure(vault)
    base = report_key(episode)
    payload = build_payload(db, vault, episode, reporter_name)
    rows = vault.db.execute("SELECT * FROM outbox WHERE report_key=? OR report_key LIKE ? "
                            "ORDER BY created_at", (base, base + "-fu%")).fetchall()
    latest = rows[-1] if rows else None
    if payload is None:
        if latest is not None:
            withdraw(vault, latest["report_key"])
        return None
    def gist(p):
        return (p["products"], [{k: v for k, v in e.items() if k != "seen"} for e in p["events"]],
                p["assessments"])
    delivered = [r for r in rows if r["status"] == "done"]
    if delivered and gist(json.loads(delivered[-1]["payload"])) == gist(payload):
        if latest["status"] == "queued":      # changed, then changed back before it went out
            withdraw(vault, latest["report_key"])
        return delivered[-1]["report_key"]
    body = json.dumps(payload)
    if latest is None or latest["status"] in ("queued", "withdrawn"):
        key = latest["report_key"] if latest else base
        if latest and key != base:
            payload["report"]["follow_up_to"] = f"US-OHS-{base}"
            body = json.dumps(payload)
        vault.db.execute("INSERT INTO outbox VALUES (?,?,?,?,?) ON CONFLICT(report_key) DO UPDATE "
                         "SET payload=excluded.payload, status='queued'",
                         (key, episode, _now().isoformat(), "queued", body))
        vault.db.execute("DELETE FROM deliveries WHERE report_key=? AND status='withdrawn'", (key,))
    else:   # already delivered, and the vet has changed what it says
        key = f"{base}-fu{len(rows)}"
        payload["report"]["follow_up_to"] = f"US-OHS-{base}"
        vault.db.execute("INSERT INTO outbox VALUES (?,?,?,?,?)",
                         (key, episode, _now().isoformat(), "queued", json.dumps(payload)))
    vault.db.commit()
    return key


def withdraw(vault: Vault, key: str) -> None:
    """Vet changed their mind: stop anything not yet delivered."""
    ensure(vault)
    vault.db.execute("UPDATE outbox SET status='withdrawn' WHERE report_key=?", (key,))
    vault.db.execute("UPDATE deliveries SET status='withdrawn' WHERE report_key=? "
                     "AND status != 'sent'", (key,))
    vault.db.commit()


# ---- destinations -----------------------------------------------------------

class FolderSink:
    def __init__(self, folder: Path, name: str = "folder"):
        self.folder, self.name = Path(folder), name

    def send(self, key: str, payload: dict) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        tmp = self.folder / f".{key}.json.part"
        tmp.write_text(json.dumps(payload, indent=1))
        tmp.replace(self.folder / f"{key}.json")      # atomic: pickers never see half a file


class HttpSink:
    def __init__(self, url: str, name: str = "http", auth_env: str | None = None,
                 opener: Callable[..., object] = urllib.request.urlopen):
        self.url, self.name, self.auth_env, self.open = url, name, auth_env, opener

    def send(self, key: str, payload: dict) -> None:
        req = urllib.request.Request(self.url, data=json.dumps(payload).encode(), method="POST",
                                     headers={"Content-Type": "application/json",
                                              "Idempotency-Key": key})
        if self.auth_env:
            req.add_header("Authorization", "Bearer " + os.environ[self.auth_env])
        with self.open(req, timeout=60):
            pass


def send_pending(vault: Vault, sinks: list, now: datetime | None = None, limit: int = 50) -> dict:
    """Deliver queued reports to every destination, once each. Failures retry
    with growing gaps (1, 2, 4 ... minutes, at most a day) up to MAX_ATTEMPTS."""
    ensure(vault)
    now = now or _now()
    sent = failed = 0
    for row in vault.db.execute("SELECT report_key, payload FROM outbox WHERE status='queued' "
                                "ORDER BY created_at LIMIT ?", (limit,)).fetchall():
        key, payload = row["report_key"], json.loads(row["payload"])
        done = 0
        for sink in sinks:
            d = vault.db.execute("SELECT * FROM deliveries WHERE report_key=? AND destination=?",
                                 (key, sink.name)).fetchone()
            if d and d["status"] in ("sent", "failed", "withdrawn"):
                done += d["status"] != "withdrawn"
                continue
            if d and d["next_try"] and datetime.fromisoformat(d["next_try"]) > now:
                continue
            attempts = (d["attempts"] if d else 0) + 1
            try:
                sink.send(key, payload)
                status, nxt, err, at = "sent", None, None, now.isoformat()
                sent += 1
                done += 1
            except Exception as e:  # noqa: BLE001 - any failure is retried
                gave_up = attempts >= MAX_ATTEMPTS
                status = "failed" if gave_up else "retry"
                nxt = None if gave_up else (now + timedelta(minutes=min(1440, 2 ** (attempts - 1)))).isoformat()
                err, at = f"{type(e).__name__}: {e}"[:300], None
                failed += 1
                done += gave_up
            vault.db.execute("INSERT OR REPLACE INTO deliveries VALUES (?,?,?,?,?,?,?)",
                             (key, sink.name, status, attempts, nxt, at, err))
        if done == len(sinks):
            vault.db.execute("UPDATE outbox SET status='done' WHERE report_key=?", (key,))
    vault.db.commit()
    if sent or failed:
        vault.audit("agent", "send_reports", {"sent": sent, "failed": failed})
    return {"sent": sent, "failed": failed}


def status(vault: Vault) -> dict:
    ensure(vault)
    out = {r["status"]: r["n"] for r in vault.db.execute(
        "SELECT status, COUNT(*) n FROM outbox GROUP BY status")}
    out["deliveries"] = {f'{r["destination"]}:{r["status"]}': r["n"] for r in vault.db.execute(
        "SELECT destination, status, COUNT(*) n FROM deliveries GROUP BY destination, status")}
    return out
