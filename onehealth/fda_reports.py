"""Send a filled-in Form FDA 1932a to FDA in the reporter's name.

The report page (site/report/) fills FDA's own form in the browser. When this
server is running, the reporter can have us send it instead of attaching it to
an email themselves:

  1. They confirm their email address with a 6-digit code (15 minutes, 5 tries).
  2. We email the form to FDA from our address, with the reporter named in the
     message, a copy (Cc) to them, and Reply-To set to them, so FDA's questions
     go straight to the reporter. We never claim to be them in the From line,
     which keeps the message deliverable (SPF/DKIM) and honest.

Where it goes is set only by ONEHEALTH_FDA_REPORT_TO (FDA asks for
CVM1932a@fda.hhs.gov). Without it, development keeps messages in the in-memory
dev inbox and production refuses to send; nothing reaches FDA by accident.

We keep a record of each send (when, a keyed hash of the email, product and
species). Only with the reporter's consent do we also keep a copy without
names, contact details or their own words: product, animal, signs, outcome.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from email.utils import formataddr

from . import config, notify

SCHEMA = """
CREATE TABLE IF NOT EXISTS fda_codes (
  request_id TEXT PRIMARY KEY, email TEXT, code_hash TEXT, created_at TEXT, expires_at TEXT,
  attempts INTEGER DEFAULT 0, used_at TEXT);
CREATE TABLE IF NOT EXISTS fda_reports (
  id TEXT PRIMARY KEY, sent_at TEXT, reporter_hash TEXT, sent_to TEXT, product TEXT, species TEXT,
  consent INTEGER, shared TEXT);
"""
CODE_MINUTES = 15
MAX_TRIES = 5
CODES_PER_HOUR = 5
REPORTS_PER_DAY = 10
TOKEN_HOURS = 2
MAX_PDF_BYTES = 4 * 1024 * 1024
EMAIL = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,255}\.[A-Za-z]{2,}$")
ROLES = {"own": "the animal's owner", "vet": "a veterinarian", "othHC": "veterinary staff", "oth": "someone caring for the animal"}
SHARED_FIELDS = ("product", "maker", "kind", "species", "breed", "sex", "age", "weight_lb", "signs", "outcome", "route")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def connect(path=None) -> sqlite3.Connection:
    path = path or config.DATA_DIR / "fda_reports.db"
    db = sqlite3.connect(path, check_same_thread=False)
    db.executescript(SCHEMA)
    return db


def destination() -> str | None:
    """Where reports go: ONEHEALTH_FDA_REPORT_TO, the dev inbox, or nowhere (production without it)."""
    to = os.environ.get("ONEHEALTH_FDA_REPORT_TO", "").strip()
    if to:
        return to
    return None if config.is_production() else "dev-inbox"


def status() -> dict:
    to = destination()
    return {"ready": to is not None, "sends_to": None if to is None else ("test inbox" if to == "dev-inbox" else to)}


def _clean(s: object, n: int = 120) -> str:
    return re.sub(r"[\r\n\t]+", " ", str(s or "")).strip()[:n]


def _key(*parts: str) -> str:
    return hmac.new(config.SESSION_KEY.encode(), "|".join(parts).encode(), hashlib.sha256).hexdigest()


def normalize_email(email: str) -> str:
    e = _clean(email, 320).lower()
    if not EMAIL.match(e):
        raise ValueError("enter a valid email address")
    return e


# ---- confirming the reporter's email ------------------------------------------

def request_code(db: sqlite3.Connection, email: str, send=None, now: datetime | None = None) -> tuple[str, str]:
    """Email a 6-digit code. Returns (request_id, code); callers never show the code outside development."""
    now, e = now or _now(), normalize_email(email)
    recent = db.execute("SELECT COUNT(*) FROM fda_codes WHERE email = ? AND created_at > ?",
                        (_key("e", e), (now - timedelta(hours=1)).isoformat())).fetchone()[0]
    if recent >= CODES_PER_HOUR:
        raise PermissionError("too many codes requested; try again in an hour")
    rid, code = secrets.token_urlsafe(12), f"{secrets.randbelow(10**6):06d}"
    db.execute("INSERT INTO fda_codes (request_id, email, code_hash, created_at, expires_at) VALUES (?,?,?,?,?)",
               (rid, _key("e", e), _key("c", rid, code), now.isoformat(), (now + timedelta(minutes=CODE_MINUTES)).isoformat()))
    db.commit()
    (send or notify.from_env())(e, f"Your One Health Signals code is {code}. It confirms your email so we can send "
                                   f"your report to FDA in your name. It expires in {CODE_MINUTES} minutes.",
                                subject=f"{code} is your code to send your FDA report")
    return rid, code


def verify(db: sqlite3.Connection, request_id: str, code: str, email: str, now: datetime | None = None) -> str:
    """Check the code; returns a short-lived token for sending reports from this email."""
    now, e = now or _now(), normalize_email(email)
    row = db.execute("SELECT email, code_hash, expires_at, attempts, used_at FROM fda_codes WHERE request_id = ?",
                     (_clean(request_id, 64),)).fetchone()
    if not row or row[0] != _key("e", e) or row[4] or row[2] < now.isoformat() or row[3] >= MAX_TRIES:
        raise PermissionError("that code has expired; ask for a new one")
    if not hmac.compare_digest(row[1], _key("c", request_id, re.sub(r"\D", "", code or ""))):
        db.execute("UPDATE fda_codes SET attempts = attempts + 1 WHERE request_id = ?", (request_id,))
        db.commit()
        raise PermissionError("that code isn't right")
    db.execute("UPDATE fda_codes SET used_at = ? WHERE request_id = ?", (now.isoformat(), request_id))
    db.commit()
    return token_for(e, now)


def token_for(email: str, now: datetime | None = None) -> str:
    exp = int(((now or _now()) + timedelta(hours=TOKEN_HOURS)).timestamp())
    body = base64.urlsafe_b64encode(email.encode()).decode().rstrip("=") + f".{exp}"
    return f"{body}.{_key('t', body)[:32]}"


def email_from_token(tok: str, now: datetime | None = None) -> str:
    try:
        b64, exp, sig = (tok or "").removeprefix("Bearer ").strip().split(".")
        good = hmac.compare_digest(sig, _key("t", f"{b64}.{exp}")[:32])
        email = base64.urlsafe_b64decode(b64 + "=" * (-len(b64) % 4)).decode()
    except (ValueError, binascii.Error, UnicodeDecodeError):
        raise PermissionError("confirm your email again") from None
    if not good or int(exp) < (now or _now()).timestamp():
        raise PermissionError("confirm your email again")
    return email


# ---- sending ----------------------------------------------------------------

def build_message(to: str, reporter: dict, summary: dict, pdf: bytes, file_name: str, rid: str) -> EmailMessage:
    name = _clean(f"{reporter.get('first', '')} {reporter.get('last', '')}", 80) or reporter["email"]
    product, species = _clean(summary.get("product")) or "an animal drug", _clean(summary.get("species"), 40) or "animal"
    role = ROLES.get(reporter.get("role"), "the reporter")
    phone = _clean(reporter.get("phone"), 40)
    sender = os.environ.get("ONEHEALTH_SMTP_FROM", "reports@onehealthsignals.example")
    msg = EmailMessage()
    msg["From"] = formataddr((f"{name} via One Health Signals", sender))
    msg["To"] = to
    msg["Cc"] = reporter["email"]
    msg["Reply-To"] = formataddr((name, reporter["email"]))
    msg["Subject"] = f"Form FDA 1932a: {product} - {species}"
    msg.set_content(
        f"Attached is a completed Form FDA 1932a from {name}, {role}.\n\n"
        f"{name} filled in the form on One Health Signals and asked us to send it to FDA for them. "
        f"They confirmed this email address ({reporter['email']}) before sending. "
        f"Please reply to them directly: replying to this message reaches them.\n\n"
        f"Reporter: {name}, {reporter['email']}" + (f", {phone}" if phone else "") + "\n"
        f"Product: {product}" + (f" ({_clean(summary.get('maker'))})" if summary.get("maker") else "") + "\n"
        f"Animal: {species}\n"
        f"Our reference: {rid}\n")
    safe = re.sub(r"[^\w.-]+", "-", file_name or "")[:80].strip("-")
    msg.add_attachment(pdf, maintype="application", subtype="pdf",
                       filename=safe if safe.lower().endswith(".pdf") else "FDA-1932a.pdf")
    return msg


def submit(db: sqlite3.Connection, token: str, reporter: dict, summary: dict, pdf_base64: str,
           file_name: str = "", consent: bool = False, deliver=None, now: datetime | None = None) -> dict:
    now = now or _now()
    email = email_from_token(token, now)
    if normalize_email(reporter.get("email", "")) != email:
        raise PermissionError("the email on the form must be the one you confirmed")
    to = destination()
    if to is None:
        raise RuntimeError("sending to FDA isn't set up on this server")
    try:
        pdf = base64.b64decode(pdf_base64 or "", validate=True)
    except (binascii.Error, ValueError):
        raise ValueError("the form didn't come through; try again") from None
    if not pdf.startswith(b"%PDF-") or len(pdf) > MAX_PDF_BYTES:
        raise ValueError("the form didn't come through; try again")
    who = _key("e", email)
    sent = db.execute("SELECT COUNT(*) FROM fda_reports WHERE reporter_hash = ? AND sent_at > ?",
                      (who, (now - timedelta(days=1)).isoformat())).fetchone()[0]
    if sent >= REPORTS_PER_DAY:
        raise PermissionError("you've sent a lot of reports today; email the rest to CVM1932a@fda.hhs.gov yourself")
    rid = f"OH-{now:%Y%m%d}-{secrets.token_hex(3).upper()}"
    msg = build_message(to, {**reporter, "email": email}, summary, pdf, file_name, rid)
    (deliver or deliverer(to))(msg)
    shared = None
    if consent:
        keep = {k: summary.get(k) for k in SHARED_FIELDS if summary.get(k)}
        keep["signs"] = [_clean(s, 40) for s in (summary.get("signs") or [])][:20]
        keep["month"] = str(summary.get("event_date") or now.date().isoformat())[:7]
        shared = json.dumps({k: v if isinstance(v, list) else _clean(v) for k, v in keep.items()})
    db.execute("INSERT INTO fda_reports VALUES (?,?,?,?,?,?,?,?)",
               (rid, now.isoformat(), who, to, _clean(summary.get("product")), _clean(summary.get("species"), 40),
                int(bool(consent)), shared))
    db.commit()
    return {"id": rid, "to": "a test inbox (not FDA)" if to == "dev-inbox" else to, "cc": email}


def deliverer(to: str):
    """SMTP when configured and a real destination is set; otherwise the dev inbox."""
    if to == "dev-inbox" or not os.environ.get("ONEHEALTH_SMTP_HOST"):
        if config.is_production():
            raise RuntimeError("set ONEHEALTH_SMTP_HOST to send reports")
        return lambda m: notify.DEV_INBOX(m["To"], m.get_body(("plain",)).get_content(), subject=m["Subject"])
    return notify.smtp_message_sender()
