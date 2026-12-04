"""Owners asking their vet to join.

A pet owner names their vet practice and asks it to connect. We count requests
per practice and, if the owner asks us to, email the practice for them:

* The owner confirms their own email first (a link we send), so nobody can
  flood a practice with requests in other people's names.
* One request per owner per practice. Only confirmed requests count.
* The first confirmed request is emailed straight away. After that, at most
  one email every 14 days with the new total, and never more than 6 in all.
* Every email has a one-click opt-out. A practice that joins or opts out gets
  no more emails.
* The practice sees an owner's name only if that owner ticked "you can tell my
  vet it's me". Otherwise it sees a count.
* When the practice joins, every owner who asked is told.

This is the sales pipeline: ``top()`` ranks practices by how many of their
clients asked.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import re
import secrets
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

from . import config

Sender = Callable[..., None]

EMAIL_GAP = timedelta(days=14)
MAX_EMAILS = 6
FREEMAIL = {"gmail.com", "googlemail.com", "yahoo.com", "outlook.com", "hotmail.com", "live.com", "msn.com",
            "aol.com", "icloud.com", "me.com", "mac.com", "comcast.net", "att.net", "verizon.net",
            "proton.me", "protonmail.com", "gmx.com", "mail.com", "ymail.com", "sbcglobal.net"}
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[a-z]{2,}$", re.I)

SCHEMA = """
CREATE TABLE IF NOT EXISTS practices (
  key TEXT PRIMARY KEY, name TEXT, city TEXT, email TEXT, phone TEXT,
  status TEXT NOT NULL DEFAULT 'asked',          -- asked | joined | opted_out
  emails_sent INTEGER NOT NULL DEFAULT 0, last_emailed TEXT, emailed_count INTEGER NOT NULL DEFAULT 0,
  first_asked TEXT);
CREATE TABLE IF NOT EXISTS requests (
  id INTEGER PRIMARY KEY, practice TEXT NOT NULL, owner_hash TEXT NOT NULL, owner_email TEXT NOT NULL,
  owner_name TEXT, pet_name TEXT, species TEXT, may_name INTEGER NOT NULL DEFAULT 0,
  send_for_me INTEGER NOT NULL DEFAULT 0, token TEXT UNIQUE, confirmed_at TEXT, created_at TEXT NOT NULL,
  told_joined INTEGER NOT NULL DEFAULT 0,
  UNIQUE (practice, owner_hash));
"""


def _now() -> datetime:
    return datetime.now(timezone.utc)


def public_url() -> str:
    return os.environ.get("ONEHEALTH_PUBLIC_URL", "https://patguettler.github.io/One-health/").rstrip("/") + "/"


def api_url() -> str:
    return os.environ.get("ONEHEALTH_API_URL", "http://localhost:8777").rstrip("/")


def connect(path: Path | None = None) -> sqlite3.Connection:
    db = sqlite3.connect(path or config.DATA_DIR / "demand.db", check_same_thread=False)
    db.row_factory = sqlite3.Row
    db.executescript(SCHEMA)
    return db


def _slug(s: str | None) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()


def practice_key(name: str | None, city: str | None, email: str | None) -> str:
    """Same practice, same key: by its own email domain when it has one."""
    email = (email or "").strip().lower()
    if email:
        domain = email.rsplit("@", 1)[-1]
        return f"e:{email}" if domain in FREEMAIL else f"d:{domain}"
    name, city = _slug(name), _slug(city)
    if not name:
        raise ValueError("name the practice")
    name = re.sub(r"\b(the|veterinary|vet|animal|pet|clinic|hospital|center|centre|inc|llc|pc)\b", " ", name)
    return "n:" + " ".join(name.split()) + "|" + city


def _owner_hash(email: str) -> str:
    return hmac.new(config.SESSION_KEY.encode(), b"owner|" + email.lower().encode(), hashlib.sha256).hexdigest()[:24]


def optout_token(key: str) -> str:
    return hmac.new(config.SESSION_KEY.encode(), b"optout|" + key.encode(), hashlib.sha256).hexdigest()[:20]


def ask(db, send: Sender, *, owner_email: str, practice_name: str, practice_city: str = "",
        practice_email: str = "", practice_phone: str = "", owner_name: str = "", pet_name: str = "",
        species: str = "", may_name: bool = False, send_for_me: bool = True, now: datetime | None = None) -> dict:
    """Record a request and email the owner a confirm link. Nothing counts until they click it."""
    now = now or _now()
    owner_email = owner_email.strip().lower()
    if not EMAIL_RE.match(owner_email):
        raise ValueError("enter your email so we can confirm it's you")
    if practice_email and not EMAIL_RE.match(practice_email.strip()):
        raise ValueError("that practice email doesn't look right")
    key = practice_key(practice_name, practice_city, practice_email)
    db.execute("""INSERT INTO practices (key, name, city, email, phone, first_asked) VALUES (?,?,?,?,?,?)
                  ON CONFLICT(key) DO UPDATE SET email = COALESCE(NULLIF(practices.email, ''), excluded.email),
                  phone = COALESCE(NULLIF(practices.phone, ''), excluded.phone)""",
               (key, practice_name.strip(), practice_city.strip(), practice_email.strip().lower(),
                practice_phone.strip(), now.isoformat()))
    oh = _owner_hash(owner_email)
    row = db.execute("SELECT * FROM requests WHERE practice=? AND owner_hash=?", (key, oh)).fetchone()
    if row and row["confirmed_at"]:
        db.commit()
        return {"practice": key, "status": "already_counted", "count": count(db, key)}
    token = secrets.token_urlsafe(18)
    if row:
        db.execute("""UPDATE requests SET token=?, may_name=?, send_for_me=?, owner_name=?, pet_name=?, species=?
                      WHERE id=?""", (token, int(may_name), int(send_for_me), owner_name, pet_name, species, row["id"]))
    else:
        db.execute("""INSERT INTO requests (practice, owner_hash, owner_email, owner_name, pet_name, species,
                      may_name, send_for_me, token, created_at) VALUES (?,?,?,?,?,?,?,?,?,?)""",
                   (key, oh, owner_email, owner_name.strip(), pet_name.strip(), species, int(may_name),
                    int(send_for_me), token, now.isoformat()))
    db.commit()
    send(owner_email,
         f"Confirm your request to {practice_name.strip()}:\n\n{api_url()}/api/vet-requests/confirm/{token}\n\n"
         "If you didn't ask for this, ignore this email and nothing happens.",
         subject=f"Confirm: ask {practice_name.strip()} to connect")
    return {"practice": key, "status": "confirm_sent", "count": count(db, key)}


def confirm(db, send: Sender, token: str, now: datetime | None = None) -> dict:
    now = now or _now()
    row = db.execute("SELECT * FROM requests WHERE token=?", (token,)).fetchone()
    if not row:
        raise KeyError("this link has already been used or has expired")
    db.execute("UPDATE requests SET confirmed_at=?, token=NULL WHERE id=?", (now.isoformat(), row["id"]))
    db.commit()
    emailed = send_due(db, send, now, only=row["practice"]) if row["send_for_me"] else 0
    p = db.execute("SELECT * FROM practices WHERE key=?", (row["practice"],)).fetchone()
    return {"practice": p["name"], "count": count(db, row["practice"]), "emailed": bool(emailed),
            "has_email": bool(p["email"])}


def count(db, key: str) -> int:
    return db.execute("SELECT COUNT(*) FROM requests WHERE practice=? AND confirmed_at IS NOT NULL",
                      (key,)).fetchone()[0]


def vet_email(p: sqlite3.Row, n: int, named: list[sqlite3.Row]) -> tuple[str, str]:
    who = "A client" if n == 1 else f"{n} of your clients"
    subject = f"{who} asked to follow their pet's health with {p['name']} on One Health Signals"
    names = ""
    if named:
        shown = [f"  - {r['owner_name'] or 'A client'}" + (f" ({r['pet_name']})" if r["pet_name"] else "")
                 for r in named[:10]]
        names = "\n\nClients who asked to be named:\n" + "\n".join(shown)
    vets = public_url() + "vets/"
    optout = f"{api_url()}/api/vet-requests/opt-out?c={p['key']}&t={optout_token(p['key'])}"
    body = f"""Hello {p['name']} team,

{who} asked us to let you know they'd like to follow their pet's medicines, reactions and product safety alerts through your practice on One Health Signals.{names}

What it means for your practice:
  - Free to set up. We connect to the practice software you already use, read-only,
    working with whoever handles your IT. Vets and front desk change nothing.
  - Your clients can subscribe to Pet Health Watch under your practice's name.
    You set the price and keep 70%.
  - Reactions your vets confirm are reported to the FDA for you.

See how it works and get set up: {vets}

You're getting this because your clients asked. We write at most once every two weeks.
Stop these emails: {optout}

One Health Signals
{os.environ.get('ONEHEALTH_POSTAL_ADDRESS', '')}""".rstrip() + "\n"
    return subject, body


def send_due(db, send: Sender, now: datetime | None = None, only: str | None = None) -> int:
    """Email each practice whose clients asked since its last email, within the limits."""
    now = now or _now()
    sent = 0
    q = "SELECT * FROM practices WHERE status='asked' AND email <> '' AND emails_sent < ?"
    args: list = [MAX_EMAILS]
    if only:
        q += " AND key=?"
        args.append(only)
    for p in db.execute(q, args).fetchall():
        if p["last_emailed"] and now - datetime.fromisoformat(p["last_emailed"]) < EMAIL_GAP:
            continue
        rows = db.execute("""SELECT * FROM requests WHERE practice=? AND confirmed_at IS NOT NULL
                             ORDER BY confirmed_at""", (p["key"],)).fetchall()
        n = len(rows)
        if n <= p["emailed_count"] or not any(r["send_for_me"] for r in rows):
            continue
        subject, body = vet_email(p, n, [r for r in rows if r["may_name"]])
        send(p["email"], body, subject=subject)
        db.execute("UPDATE practices SET emails_sent=emails_sent+1, last_emailed=?, emailed_count=? WHERE key=?",
                   (now.isoformat(), n, p["key"]))
        sent += 1
    db.commit()
    return sent


def opt_out(db, key: str, token: str) -> None:
    if not hmac.compare_digest(token, optout_token(key)):
        raise PermissionError("this link isn't valid")
    db.execute("UPDATE practices SET status='opted_out' WHERE key=?", (key,))
    db.commit()


def mark_joined(db, key: str, send: Sender) -> int:
    """The practice signed up: tell every owner who asked."""
    p = db.execute("SELECT * FROM practices WHERE key=?", (key,)).fetchone()
    if not p:
        raise KeyError(key)
    db.execute("UPDATE practices SET status='joined' WHERE key=?", (key,))
    told = 0
    for r in db.execute("""SELECT * FROM requests WHERE practice=? AND confirmed_at IS NOT NULL
                           AND told_joined=0""", (key,)).fetchall():
        pet = r["pet_name"] or "your pet"
        send(r["owner_email"], f"Good news: {p['name']} is now on One Health Signals.\n\n"
             f"Sign in to see {pet}'s medicines and safety alerts: {public_url()}login/",
             subject=f"{p['name']} joined One Health Signals")
        db.execute("UPDATE requests SET told_joined=1 WHERE id=?", (r["id"],))
        told += 1
    db.commit()
    return told


def top(db, limit: int = 50) -> list[dict]:
    """Practices ranked by how many clients asked: who to call first."""
    return [dict(r) for r in db.execute("""
        SELECT p.key, p.name, p.city, p.status, p.emails_sent, p.last_emailed,
               (p.email <> '') AS has_email, (p.phone <> '') AS has_phone,
               COUNT(r.id) AS requests, MAX(r.confirmed_at) AS latest
        FROM practices p JOIN requests r ON r.practice = p.key AND r.confirmed_at IS NOT NULL
        GROUP BY p.key ORDER BY requests DESC, latest DESC LIMIT ?""", (limit,))]
