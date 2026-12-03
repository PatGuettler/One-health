"""Verified outside users linked to an animal: owners and the people they trust.

Anyone can register, but they only see or add to an animal's record once the
link is verified. No clinic staff time is needed:

    Owner      asks to link by clinic + patient ID, or by microchip. We send a
               one-time code to the phone or email *the clinic has on file*,
               never to whatever was typed. Entering it links the owner.
    Caregiver  (sitter, breeder, groomer, trainer, another vet) is invited by a
               verified owner. The code goes to the invitee; the link records
               who vouched for them. The owner can remove it any time.

A linked user can report what they see ("vomiting since the injection",
a weight, a temperature). Reports are stored clinic-side with the user's
identity; only the redacted, coded findings reach analytics, and the vet
sees them in the same one-click queue, marked as owner- or caregiver-reported.

Codes are stored only as keyed hashes, expire after 15 minutes and lock
after 5 wrong tries. Every step is written to the audit log. Responses to a
link request don't reveal whether the animal or contact exists.
"""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Callable

from . import config
from .findings import vital_findings
from .pipeline import Lookup, add_findings, add_text_record, build_cases
from .records import Vital
from .vault import Vault, token

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
  user_id TEXT PRIMARY KEY, contact TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS links (
  user_id TEXT, clinic_id TEXT, local_patient_id TEXT, role TEXT, method TEXT,
  vouched_by TEXT, verified_at TEXT, revoked_at TEXT,
  PRIMARY KEY (user_id, clinic_id, local_patient_id));
CREATE TABLE IF NOT EXISTS link_requests (
  request_id TEXT PRIMARY KEY, contact TEXT, targets TEXT, role TEXT, vouched_by TEXT,
  code_hash TEXT, expires_at TEXT, attempts INTEGER DEFAULT 0, used_at TEXT);
"""
CODE_MINUTES = 15
MAX_TRIES = 5
CAREGIVER_ROLES = ("caregiver", "sitter", "breeder", "groomer", "trainer", "other_vet")
Sender = Callable[[str, str], None]   # (contact, message)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def ensure(vault: Vault) -> None:
    vault.db.executescript(SCHEMA)


def normalize(contact: str) -> str:
    c = contact.strip().lower()
    if "@" in c:
        return c
    digits = re.sub(r"\D", "", c)
    return digits[-10:] if len(digits) >= 10 else digits


def _hash(code: str, request_id: str) -> str:
    return hmac.new(config.NETWORK_KEY.encode(), f"{request_id}:{code}".encode(),
                    hashlib.sha256).hexdigest()


def _new_request(vault: Vault, contact: str, targets: list[tuple[str, str]], role: str,
                 vouched_by: str | None, send: Sender, now: datetime) -> str:
    rid = secrets.token_urlsafe(12)
    code = f"{secrets.randbelow(10**6):06d}"
    vault.db.execute("INSERT INTO link_requests VALUES (?,?,?,?,?,?,?,0,NULL)",
                     (rid, contact, ";".join(f"{c}/{p}" for c, p in targets), role, vouched_by,
                      _hash(code, rid), (now + timedelta(minutes=CODE_MINUTES)).isoformat()))
    vault.db.commit()
    send(contact, f"Your One Health code is {code}. It expires in {CODE_MINUTES} minutes.")
    return rid


def request_owner_link(vault: Vault, contact: str, send: Sender, clinic_id: str | None = None,
                       local_patient_id: str | None = None, microchip: str | None = None,
                       now: datetime | None = None) -> str:
    """Start linking an owner. The code is sent only if ``contact`` matches the
    owner's phone or email on file; the return value looks the same either way."""
    ensure(vault)
    now = now or _now()
    want = normalize(contact)
    if microchip:
        rows = vault.db.execute("SELECT p.clinic_id, p.local_id, o.phone, o.email FROM patients p "
                                "JOIN owners o ON o.owner_id=p.owner_id WHERE p.microchip=?",
                                (microchip.strip(),)).fetchall()
    else:
        rows = vault.db.execute("SELECT p.clinic_id, p.local_id, o.phone, o.email FROM patients p "
                                "JOIN owners o ON o.owner_id=p.owner_id WHERE p.clinic_id=? "
                                "AND p.local_id=?", (clinic_id, local_patient_id)).fetchall()
    matches = [r for r in rows if want and want in (normalize(r["phone"] or ""), normalize(r["email"] or ""))]
    vault.audit("public", "link_requested", {"matched": bool(matches)})
    if not matches:
        return secrets.token_urlsafe(12)          # indistinguishable, nothing sent
    on_file = next(r["email"] if normalize(r["email"] or "") == want else r["phone"] for r in matches)
    return _new_request(vault, on_file, [(r["clinic_id"], r["local_id"]) for r in matches],
                        "owner", None, send, now)


def invite(vault: Vault, owner_user_id: str, clinic_id: str, local_patient_id: str,
           contact: str, role: str, send: Sender, now: datetime | None = None) -> str:
    """A verified owner invites someone they trust to link to their animal."""
    ensure(vault)
    if role not in CAREGIVER_ROLES:
        raise ValueError(f"role must be one of {CAREGIVER_ROLES}")
    if not _active(vault, owner_user_id, clinic_id, local_patient_id, roles=("owner",)):
        raise PermissionError("only a verified owner can invite")
    return _new_request(vault, contact.strip(), [(clinic_id, local_patient_id)], role,
                        owner_user_id, send, now or _now())


def verify(vault: Vault, request_id: str, code: str, now: datetime | None = None) -> str:
    """Check the code; on success create the user (if new) and the link(s)."""
    ensure(vault)
    now = now or _now()
    r = vault.db.execute("SELECT * FROM link_requests WHERE request_id=?", (request_id,)).fetchone()
    if (r is None or r["used_at"] or r["attempts"] >= MAX_TRIES
            or datetime.fromisoformat(r["expires_at"]) < now):
        raise PermissionError("code expired or not valid; request a new one")
    if not hmac.compare_digest(r["code_hash"], _hash(code.strip(), request_id)):
        vault.db.execute("UPDATE link_requests SET attempts=attempts+1 WHERE request_id=?", (request_id,))
        vault.db.commit()
        raise PermissionError("wrong code")
    uid = token("user", normalize(r["contact"]))
    vault.db.execute("INSERT OR IGNORE INTO users VALUES (?,?,?)", (uid, r["contact"], now.isoformat()))
    for t in r["targets"].split(";"):
        cid, lid = t.split("/", 1)
        vault.db.execute("INSERT OR REPLACE INTO links VALUES (?,?,?,?,?,?,?,NULL)",
                         (uid, cid, lid, r["role"],
                          "code to contact on file" if r["role"] == "owner" else "invited by owner",
                          r["vouched_by"], now.isoformat()))
    vault.db.execute("UPDATE link_requests SET used_at=? WHERE request_id=?", (now.isoformat(), request_id))
    vault.db.commit()
    vault.audit(uid, "link_verified", {"role": r["role"], "animals": len(r["targets"].split(";"))})
    return uid


def _active(vault: Vault, uid: str, cid: str, lid: str, roles: tuple[str, ...] | None = None):
    ensure(vault)
    row = vault.db.execute("SELECT * FROM links WHERE user_id=? AND clinic_id=? AND local_patient_id=? "
                           "AND revoked_at IS NULL", (uid, cid, lid)).fetchone()
    return row if row and (roles is None or row["role"] in roles) else None


def revoke(vault: Vault, owner_user_id: str, user_id: str, clinic_id: str, local_patient_id: str) -> None:
    """An owner removes someone (or themselves) from their animal."""
    if owner_user_id != user_id and not _active(vault, owner_user_id, clinic_id, local_patient_id, ("owner",)):
        raise PermissionError("only the owner can remove a link")
    vault.db.execute("UPDATE links SET revoked_at=? WHERE user_id=? AND clinic_id=? AND local_patient_id=?",
                     (_now().isoformat(), user_id, clinic_id, local_patient_id))
    vault.db.commit()
    vault.audit(owner_user_id, "link_revoked", {"role_removed_by_owner": owner_user_id != user_id})


def my_animals(vault: Vault, user_id: str) -> list[dict]:
    ensure(vault)
    return [dict(r) for r in vault.db.execute(
        "SELECT l.clinic_id, l.local_patient_id, l.role, p.name FROM links l "
        "JOIN patients p ON p.clinic_id=l.clinic_id AND p.local_id=l.local_patient_id "
        "WHERE l.user_id=? AND l.revoked_at IS NULL", (user_id,))]


def submit_report(vault: Vault, db, user_id: str, clinic_id: str, local_patient_id: str, day: str,
                  text: str = "", weight_kg: float | None = None, temp_c: float | None = None) -> dict:
    """A linked user tells us what they see. Stored clinic-side with who said it;
    analytics gets only the redacted, coded findings."""
    link = _active(vault, user_id, clinic_id, local_patient_id)
    if link is None:
        raise PermissionError("not linked to this animal")
    look = Lookup(vault)
    contact = vault.db.execute("SELECT contact FROM users WHERE user_id=?", (user_id,)).fetchone()[0]
    rid = hashlib.sha256(f"{user_id}:{day}:{text}:{weight_kg}:{temp_c}".encode()).hexdigest()[:16]
    found: list[str] = []
    if text.strip():
        found += add_text_record(vault, db, look, f"linked_user:{link['role']}", rid, clinic_id,
                                 local_patient_id, day, text, user_id=user_id,
                                 extra_known=[contact], source="linked_user")
    for kind, val in (("weight_kg", weight_kg), ("temp_c", temp_c)):
        if val is None:
            continue
        prev = [(r["record_date"], float(r["raw"])) for r in vault.db.execute(
            "SELECT record_date, raw FROM records WHERE kind IN ('vital:weight_kg','linked_vital:weight_kg') "
            "AND clinic_id=? AND local_patient_id=? AND record_date < ?", (clinic_id, local_patient_id, day))]
        fs = vital_findings(Vital(clinic_id, local_patient_id, rid, day, kind, str(val)), prev)
        add_findings(vault, db, look, f"linked_vital:{kind}", f"{rid}:{kind}", clinic_id,
                     local_patient_id, day, str(val), fs, user_id=user_id, source="linked_user")
        found += [f.preferred for f in fs]
    db.commit()
    vault.db.commit()
    build_cases(db)
    vault.audit(user_id, "linked_report", {"role": link["role"], "findings": len(found)})
    return {"findings": found}

