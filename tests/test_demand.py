"""Owners asking their vet to join: confirmed, counted once, emailed within limits."""

from datetime import datetime, timedelta, timezone

import pytest

from onehealth import demand
from onehealth.notify import DevInbox

T0 = datetime(2026, 12, 1, 15, tzinfo=timezone.utc)


def _ask(db, inbox, owner, now=T0, **kw):
    args = dict(owner_email=owner, practice_name="Maple Street Animal Hospital", practice_city="Austin",
                practice_email="frontdesk@maplestreetvet.com", owner_name=owner.split("@")[0].title(),
                pet_name="Biscuit", now=now)
    args.update(kw)
    demand.ask(db, inbox, **args)
    return inbox.messages[-1]["text"].split("/confirm/")[1].split()[0]


def test_requests_are_confirmed_counted_once_and_emailed_within_limits(tmp_path):
    db, inbox = demand.connect(tmp_path / "d.db"), DevInbox()

    tok = _ask(db, inbox, "ana@example.com", may_name=True)
    assert demand.count(db, "d:maplestreetvet.com") == 0              # not until confirmed
    r = demand.confirm(db, inbox, tok, now=T0)
    assert r["count"] == 1 and r["emailed"]
    vet = inbox.messages[-1]
    assert vet["to"] == "frontdesk@maplestreetvet.com" and vet["subject"].startswith("A client asked")
    assert "Ana (Biscuit)" in vet["text"] and "opt-out" in vet["text"]
    with pytest.raises(KeyError):                                     # link works once
        demand.confirm(db, inbox, tok, now=T0)

    # same owner again: still one; another owner, same practice by domain: two, but no new email yet
    assert demand.ask(db, inbox, owner_email="ANA@example.com", practice_name="Maple St Vet",
                      practice_email="dr.lee@maplestreetvet.com", now=T0)["status"] == "already_counted"
    before = len(inbox.messages)
    tok = _ask(db, inbox, "ben@example.com", now=T0 + timedelta(days=1))
    assert demand.confirm(db, inbox, tok, now=T0 + timedelta(days=1)) == \
        {"practice": "Maple Street Animal Hospital", "count": 2, "emailed": False, "has_email": True}
    assert len(inbox.messages) == before + 1                          # only Ben's confirm link
    assert inbox.messages[-1]["to"] == "ben@example.com"

    # two weeks later the daily run sends the new total, without Ben's name (he didn't tick it)
    assert demand.send_due(db, inbox, T0 + timedelta(days=10)) == 0
    assert demand.send_due(db, inbox, T0 + timedelta(days=15)) == 1
    assert inbox.messages[-1]["subject"].startswith("2 of your clients")
    assert "Ben" not in inbox.messages[-1]["text"]
    assert demand.send_due(db, inbox, T0 + timedelta(days=40)) == 0  # nothing new, nothing sent

    # opt-out stops everything; a bad token doesn't
    key = "d:maplestreetvet.com"
    with pytest.raises(PermissionError):
        demand.opt_out(db, key, "nope")
    demand.opt_out(db, key, demand.optout_token(key))
    tok = _ask(db, inbox, "cy@example.com", now=T0 + timedelta(days=60))
    assert demand.confirm(db, inbox, tok, now=T0 + timedelta(days=60))["emailed"] is False

    # joining tells every owner who asked
    assert demand.mark_joined(db, key, inbox) == 3
    assert [p["requests"] for p in demand.top(db)] == [3]


def test_practice_keys():
    assert demand.practice_key("X", "", "Front@MapleVet.com") == "d:maplevet.com"
    assert demand.practice_key("X", "", "maplevet@gmail.com") == "e:maplevet@gmail.com"
    assert demand.practice_key("The Maple Vet Clinic", "Austin", "") == \
        demand.practice_key("maple veterinary hospital", "austin", "")
    with pytest.raises(ValueError):
        demand.practice_key("", "", "")


def test_api_flow(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from onehealth import api, config, notify
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    api._demand.cache_clear()
    c = TestClient(api.app)
    assert c.post("/api/vet-requests", json={"owner_email": "bad", "practice_name": "Y"}).status_code == 400
    r = c.post("/api/vet-requests", json={"owner_email": "dee@example.com", "practice_name": "Oak Vet",
                                          "practice_email": "hi@oakvet.org", "pet_name": "Mo"})
    assert r.json()["status"] == "confirm_sent"
    tok = notify.DEV_INBOX.messages[-1]["text"].split("/confirm/")[1].split()[0]
    page = c.get(f"/api/vet-requests/confirm/{tok}")
    assert "first client" in page.text and "emailed the practice" in page.text
    assert notify.DEV_INBOX.messages[-1]["to"] == "hi@oakvet.org"
    assert c.get("/api/vet-requests/top").json()[0]["requests"] == 1
    api._demand.cache_clear()
