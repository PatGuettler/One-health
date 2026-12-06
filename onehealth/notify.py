"""Sending one-time codes and invites to owners and caregivers.

Codes go to email or to a phone by text message:

    email  SMTP (ONEHEALTH_SMTP_HOST, _PORT, _USER, _PASSWORD_ENV, _FROM)
    text   an SMS provider's HTTPS endpoint (ONEHEALTH_SMS_URL, token in the
           variable named by ONEHEALTH_SMS_TOKEN_ENV), posted as {"to", "text"}

Without that configuration (development), messages are kept in an in-memory
inbox the app can show, and nothing leaves the machine. Production refuses to
start in that mode.
"""

from __future__ import annotations

import json
import os
import smtplib
import urllib.request
from collections import deque
from email.message import EmailMessage
from typing import Callable

from . import config


class DevInbox:
    def __init__(self, size: int = 50):
        self.messages: deque[dict] = deque(maxlen=size)
        self.seq = 0

    def __call__(self, contact: str, text: str, subject: str | None = None) -> None:
        self.seq += 1
        self.messages.append({"id": self.seq, "to": contact, "text": text, "subject": subject})

    def since(self, after: int = 0) -> list[dict]:
        return [m for m in self.messages if m["id"] > after]


def smtp_sender() -> Callable[[str, str], None]:
    host, port = os.environ["ONEHEALTH_SMTP_HOST"], int(os.environ.get("ONEHEALTH_SMTP_PORT", "587"))
    user = os.environ.get("ONEHEALTH_SMTP_USER")
    pw_env = os.environ.get("ONEHEALTH_SMTP_PASSWORD_ENV", "ONEHEALTH_SMTP_PASSWORD")
    sender = os.environ.get("ONEHEALTH_SMTP_FROM", "no-reply@onehealthsignals.example")

    def send(contact: str, text: str, subject: str | None = None) -> None:
        msg = EmailMessage()
        msg["From"], msg["To"], msg["Subject"] = sender, contact, subject or "Your One Health code"
        msg.set_content(text)
        with smtplib.SMTP(host, port, timeout=30) as s:
            s.starttls()
            if user:
                s.login(user, os.environ[pw_env])
            s.send_message(msg)
    return send


def smtp_message_sender() -> Callable[[EmailMessage], None]:
    """Send a ready-made message (with attachments) through the same SMTP settings."""
    host, port = os.environ["ONEHEALTH_SMTP_HOST"], int(os.environ.get("ONEHEALTH_SMTP_PORT", "587"))
    user = os.environ.get("ONEHEALTH_SMTP_USER")
    pw_env = os.environ.get("ONEHEALTH_SMTP_PASSWORD_ENV", "ONEHEALTH_SMTP_PASSWORD")

    def send(msg: EmailMessage) -> None:
        with smtplib.SMTP(host, port, timeout=60) as s:
            s.starttls()
            if user:
                s.login(user, os.environ[pw_env])
            s.send_message(msg)
    return send


def sms_sender(opener=urllib.request.urlopen) -> Callable[[str, str], None]:
    url = os.environ["ONEHEALTH_SMS_URL"]
    tok_env = os.environ.get("ONEHEALTH_SMS_TOKEN_ENV", "ONEHEALTH_SMS_TOKEN")

    def send(contact: str, text: str, subject: str | None = None) -> None:
        req = urllib.request.Request(url, data=json.dumps({"to": contact, "text": text}).encode(),
                                     method="POST", headers={"Content-Type": "application/json"})
        if os.environ.get(tok_env):
            req.add_header("Authorization", "Bearer " + os.environ[tok_env])
        with opener(req, timeout=30):
            pass
    return send


class Router:
    """Email addresses go by email, everything else by text message."""

    def __init__(self, email: Callable[[str, str], None], sms: Callable[[str, str], None]):
        self.email, self.sms = email, sms

    def __call__(self, contact: str, text: str, subject: str | None = None) -> None:
        if "@" in contact:
            self.email(contact, text, subject=subject)
        else:
            self.sms(contact, text)


DEV_INBOX = DevInbox()


def from_env() -> Callable[[str, str], None]:
    has_email, has_sms = bool(os.environ.get("ONEHEALTH_SMTP_HOST")), bool(os.environ.get("ONEHEALTH_SMS_URL"))
    if not (has_email or has_sms):
        if config.is_production():
            raise RuntimeError("Set ONEHEALTH_SMTP_HOST and/or ONEHEALTH_SMS_URL to send codes.")
        return DEV_INBOX
    return Router(smtp_sender() if has_email else DEV_INBOX, sms_sender() if has_sms else DEV_INBOX)


def dev_mode() -> bool:
    return from_env() is DEV_INBOX
