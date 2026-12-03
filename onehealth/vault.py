"""PII vault and tokenization.

The vault is a SEPARATE database from the analytics store. Only two components
may open it:

* the tokenizer/ingestion step (writes), and
* the re-identification gateway used by a clinic to see ITS OWN patients
  (reads, every access written to a hash-chained audit log).

The analytics tier and the sponsor dashboard never import this module.
In production the vault lives in an isolated subnet/account with KMS envelope
encryption; in the demo it is a separate SQLite file.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS clinics (
  clinic_token TEXT PRIMARY KEY, clinic_id TEXT, name TEXT, address TEXT,
  city TEXT, state TEXT, region TEXT, vets TEXT);
CREATE TABLE IF NOT EXISTS owners (
  owner_id TEXT PRIMARY KEY, first TEXT, last TEXT, phone TEXT, email TEXT, address TEXT);
CREATE TABLE IF NOT EXISTS patients (
  clinic_id TEXT, local_id TEXT, patient_token TEXT, owner_id TEXT, name TEXT,
  microchip TEXT, birthdate TEXT, date_shift_days INTEGER,
  PRIMARY KEY (clinic_id, local_id));
CREATE TABLE IF NOT EXISTS visits (
  visit_token TEXT PRIMARY KEY, visit_id TEXT, clinic_id TEXT, local_patient_id TEXT,
  visit_date TEXT, raw_note TEXT);
CREATE TABLE IF NOT EXISTS records (
  record_token TEXT PRIMARY KEY, kind TEXT, record_id TEXT, clinic_id TEXT,
  local_patient_id TEXT, record_date TEXT, raw TEXT, user_id TEXT);
CREATE TABLE IF NOT EXISTS audit_log (
  seq INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, actor TEXT, action TEXT,
  detail TEXT, prev_hash TEXT, hash TEXT);
"""


def token(kind: str, value: str) -> str:
    digest = hmac.new(config.NETWORK_KEY.encode(), f"{kind}:{value}".encode(),
                      hashlib.sha256).hexdigest()
    return f"{kind[:3]}_{digest[:16]}"


def patient_token(clinic_id: str, local_id: str, microchip: str | None) -> str:
    """Microchips are national unique IDs, so hashing them links the same animal
    across clinics without revealing the number. Without a chip, the token is
    clinic-scoped."""
    if microchip:
        return token("pat", f"chip:{microchip}")
    return token("pat", f"local:{clinic_id}:{local_id}")


def date_shift_days(patient_tok: str) -> int:
    digest = hmac.new(config.DATE_SHIFT_KEY.encode(), patient_tok.encode(),
                      hashlib.sha256).digest()
    span = 2 * config.MAX_DATE_SHIFT_DAYS + 1
    shift = int.from_bytes(digest[:4], "big") % span - config.MAX_DATE_SHIFT_DAYS
    return shift or 1  # never zero, so shifted dates never equal real dates


class Vault:
    def __init__(self, path: Path):
        self.path = path
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)

    # ---- audit ---------------------------------------------------------------
    def audit(self, actor: str, action: str, detail: dict) -> None:
        row = self.db.execute("SELECT hash FROM audit_log ORDER BY seq DESC LIMIT 1").fetchone()
        prev = row["hash"] if row else "genesis"
        ts = datetime.now(timezone.utc).isoformat()
        payload = json.dumps({"ts": ts, "actor": actor, "action": action, "detail": detail},
                             sort_keys=True)
        h = hashlib.sha256((prev + payload).encode()).hexdigest()
        self.db.execute("INSERT INTO audit_log (ts, actor, action, detail, prev_hash, hash) "
                        "VALUES (?,?,?,?,?,?)",
                        (ts, actor, action, json.dumps(detail, sort_keys=True), prev, h))
        self.db.commit()

    def verify_audit_chain(self) -> bool:
        prev = "genesis"
        for r in self.db.execute("SELECT * FROM audit_log ORDER BY seq"):
            payload = json.dumps({"ts": r["ts"], "actor": r["actor"], "action": r["action"],
                                  "detail": json.loads(r["detail"])}, sort_keys=True)
            if r["prev_hash"] != prev or \
                    hashlib.sha256((prev + payload).encode()).hexdigest() != r["hash"]:
                return False
            prev = r["hash"]
        return True

    # ---- reads used by the re-identification gateway --------------------------
    def clinic(self, clinic_id: str) -> sqlite3.Row | None:
        return self.db.execute("SELECT * FROM clinics WHERE clinic_id=?", (clinic_id,)).fetchone()

    def clinic_by_token(self, clinic_tok: str) -> sqlite3.Row | None:
        return self.db.execute("SELECT * FROM clinics WHERE clinic_token=?",
                               (clinic_tok,)).fetchone()

    def visit(self, visit_tok: str) -> sqlite3.Row | None:
        return self.db.execute("SELECT * FROM visits WHERE visit_token=?", (visit_tok,)).fetchone()

    def source(self, tok: str) -> dict | None:
        """The real (clinic-side) source of a case: a visit note or any other record."""
        v = self.visit(tok)
        if v is not None:
            return {"kind": "note", "clinic_id": v["clinic_id"], "local_patient_id": v["local_patient_id"],
                    "date": v["visit_date"], "text": v["raw_note"], "user_id": None}
        r = self.db.execute("SELECT * FROM records WHERE record_token=?", (tok,)).fetchone()
        if r is None:
            return None
        return {"kind": r["kind"], "clinic_id": r["clinic_id"], "local_patient_id": r["local_patient_id"],
                "date": r["record_date"], "text": r["raw"], "user_id": r["user_id"]}

    def patient_at_clinic(self, clinic_id: str, local_id: str) -> sqlite3.Row | None:
        return self.db.execute(
            "SELECT p.*, o.first AS owner_first, o.last AS owner_last, o.phone AS owner_phone "
            "FROM patients p JOIN owners o ON o.owner_id = p.owner_id "
            "WHERE p.clinic_id=? AND p.local_id=?", (clinic_id, local_id)).fetchone()

    def all_identifier_strings(self) -> list[str]:
        """Every identifying value held in the vault (used by the leak test)."""
        vals: list[str] = []
        for r in self.db.execute("SELECT name, address, city, vets FROM clinics"):
            vals += [r["name"], r["address"], r["city"], *json.loads(r["vets"])]
        for r in self.db.execute("SELECT first, last, phone, email, address FROM owners"):
            vals += [r["first"], r["last"], r["phone"], r["email"], r["address"]]
        for r in self.db.execute("SELECT name, microchip, local_id FROM patients"):
            vals += [r["name"], r["local_id"]] + ([r["microchip"]] if r["microchip"] else [])
        if self.db.execute("SELECT 1 FROM sqlite_master WHERE name='users'").fetchone():
            vals += [r[0] for r in self.db.execute("SELECT contact FROM users")]
        return sorted({v for v in vals if v})
