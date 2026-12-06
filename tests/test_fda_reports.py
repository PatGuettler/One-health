"""Sending a filled Form FDA 1932a in the reporter's name.

These tests never use a real FDA address: the destination comes only from
ONEHEALTH_FDA_REPORT_TO, which they set to a test domain or leave unset.
"""

import base64
from email import message_from_bytes

import pytest
from fastapi.testclient import TestClient

from onehealth import config, fda_reports, notify

PDF = b"%PDF-1.7\n% test form\n"
TEST_TO = "fda-reports@test.example"


@pytest.fixture
def db(tmp_path):
    return fda_reports.connect(tmp_path / "fda.db")


@pytest.fixture(autouse=True)
def no_real_destination(monkeypatch):
    for k in ("ONEHEALTH_FDA_REPORT_TO", "ONEHEALTH_SMTP_HOST", "ONEHEALTH_SMS_URL", "ONEHEALTH_ENV"):
        monkeypatch.delenv(k, raising=False)


def _token(db):
    sent = []
    rid, code = fda_reports.request_code(db, "Elena@Example.com", send=lambda to, text, subject=None: sent.append((to, text)))
    assert sent[0][0] == "elena@example.com" and code in sent[0][1]
    return fda_reports.verify(db, rid, code, "elena@example.com")


def test_code_then_send_in_reporters_name(db, monkeypatch):
    monkeypatch.setenv("ONEHEALTH_FDA_REPORT_TO", TEST_TO)
    tok, out = _token(db), []
    res = fda_reports.submit(db, tok, {"first": "Elena", "last": "Abernathy", "email": "elena@example.com", "role": "own"},
                             {"product": "Bravecto", "species": "Dog", "signs": ["Seizure"], "breed": "Labrador"},
                             base64.b64encode(PDF).decode(), "FDA-1932a-Bravecto.pdf", consent=True, deliver=out.append)
    m = message_from_bytes(out[0].as_bytes())
    assert m["To"] == TEST_TO and m["Cc"] == "elena@example.com"
    assert "elena@example.com" in m["Reply-To"] and "Elena Abernathy via One Health Signals" in m["From"]
    assert "elena@example.com" not in m["From"]          # sent on their behalf, never spoofed
    att = [p for p in m.walk() if p.get_filename()]
    assert att[0].get_filename() == "FDA-1932a-Bravecto.pdf" and att[0].get_payload(decode=True) == PDF
    assert res["to"] == TEST_TO and res["id"].startswith("OH-")
    shared = db.execute("SELECT shared FROM fda_reports").fetchone()[0]
    assert "Labrador" in shared and "Elena" not in shared and "example.com" not in shared


def test_without_consent_nothing_is_shared(db, monkeypatch):
    monkeypatch.setenv("ONEHEALTH_FDA_REPORT_TO", TEST_TO)
    fda_reports.submit(db, _token(db), {"email": "elena@example.com"}, {"product": "X"}, base64.b64encode(PDF).decode(),
                       deliver=lambda m: None)
    assert db.execute("SELECT consent, shared FROM fda_reports").fetchone() == (0, None)


def test_refuses_bad_codes_other_emails_and_non_pdfs(db, monkeypatch):
    monkeypatch.setenv("ONEHEALTH_FDA_REPORT_TO", TEST_TO)
    rid, code = fda_reports.request_code(db, "a@example.com", send=lambda *a, **k: None)
    with pytest.raises(PermissionError):
        fda_reports.verify(db, rid, "000000" if code != "000000" else "111111", "a@example.com")
    with pytest.raises(PermissionError):
        fda_reports.verify(db, rid, code, "b@example.com")
    tok = fda_reports.verify(db, rid, code, "a@example.com")
    with pytest.raises(PermissionError):
        fda_reports.verify(db, rid, code, "a@example.com")      # one use only
    with pytest.raises(PermissionError):
        fda_reports.submit(db, tok, {"email": "someone.else@example.com"}, {}, base64.b64encode(PDF).decode(), deliver=print)
    with pytest.raises(ValueError):
        fda_reports.submit(db, tok, {"email": "a@example.com"}, {}, base64.b64encode(b"<html>").decode(), deliver=print)
    with pytest.raises(PermissionError):
        fda_reports.submit(db, tok + "x", {"email": "a@example.com"}, {}, base64.b64encode(PDF).decode(), deliver=print)


def test_rate_limits_codes(db):
    for _ in range(fda_reports.CODES_PER_HOUR):
        fda_reports.request_code(db, "c@example.com", send=lambda *a, **k: None)
    with pytest.raises(PermissionError):
        fda_reports.request_code(db, "c@example.com", send=lambda *a, **k: None)


def test_destination_only_from_env(db, monkeypatch):
    assert fda_reports.destination() == "dev-inbox"            # development: test inbox, never FDA
    monkeypatch.setenv("ONEHEALTH_ENV", "production")
    assert fda_reports.destination() is None and not fda_reports.status()["ready"]
    with pytest.raises(RuntimeError):
        fda_reports.submit(db, fda_reports.token_for("d@example.com"), {"email": "d@example.com"}, {},
                           base64.b64encode(PDF).decode())


def test_api_flow_goes_to_dev_inbox(built):
    from onehealth import api
    api._fda_db.cache_clear()
    c = TestClient(api.app)
    assert c.get("/api/fda-reports/status").json() == {"ready": True, "sends_to": "test inbox"}
    r = c.post("/api/fda-reports/code", json={"email": "owner@example.com"}).json()
    tok = c.post("/api/fda-reports/verify", json={"request_id": r["request_id"], "code": r["dev_code"],
                                                   "email": "owner@example.com"}).json()["token"]
    before = notify.DEV_INBOX.seq
    res = c.post("/api/fda-reports", headers={"Authorization": "Bearer " + tok}, json={
        "pdf_base64": base64.b64encode(PDF).decode(), "reporter": {"first": "Pat", "last": "Owner", "email": "owner@example.com"},
        "summary": {"product": "Apoquel", "species": "Dog"}})
    assert res.status_code == 200 and "not FDA" in res.json()["to"]
    last = notify.DEV_INBOX.since(before)[-1]
    assert last["to"] == "dev-inbox" and "Apoquel" in last["subject"]
    assert c.post("/api/fda-reports", json={"pdf_base64": "", "reporter": {"email": "x@example.com"}}).status_code == 403
    assert (config.DATA_DIR / "fda_reports.db").exists()
