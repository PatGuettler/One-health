"""The owner and caregiver app, end to end through the API."""

import re
from datetime import date, timedelta

from fastapi.testclient import TestClient


def _client():
    from onehealth import api
    api._db.cache_clear(); api._vault.cache_clear(); api._quality.cache_clear()
    api._owner_index.cache_clear()
    return TestClient(api.app)


def _last_code(c, to):
    msgs = [m for m in c.get("/api/dev/messages").json() if m["to"] == to]
    m = re.search(r"code is (\d{6})", msgs[-1]["text"])
    inv = re.search(r"Invite: (\S+)", msgs[-1]["text"])
    return m.group(1), (inv.group(1) if inv else None)


def test_owner_links_reports_invites_and_removes_a_sitter(built):
    c = _client()
    vault, ds = built["vault"], built["ds"]
    a = next(x for x in ds.administrations if x.clinic_id == "C1")
    pet = vault.patient_at_clinic("C1", a.local_patient_id)
    owner = vault.db.execute("SELECT * FROM owners WHERE owner_id=?", (pet["owner_id"],)).fetchone()

    # no session: nothing
    assert c.get("/api/me/animals").status_code == 401
    # a contact not on file gets the same answer and no message
    before = len(c.get("/api/dev/messages").json())
    r = c.post("/api/link/request", json={"contact": "who@example.org", "clinic_id": "C1",
                                          "patient_id": a.local_patient_id})
    assert r.status_code == 200 and len(c.get("/api/dev/messages").json()) == before
    assert c.post("/api/link/verify", json={"request_id": r.json()["request_id"], "code": "123456"}).status_code == 403

    rid = c.post("/api/link/request", json={"contact": owner["email"].upper(), "clinic_id": "C1",
                                            "patient_id": a.local_patient_id}).json()["request_id"]
    code, _ = _last_code(c, owner["email"])
    tok = c.post("/api/link/verify", json={"request_id": rid, "code": code}).json()["token"]
    H = {"Authorization": f"Bearer {tok}"}
    animals = c.get("/api/me/animals", headers=H).json()
    assert any(x["local_patient_id"] == a.local_patient_id for x in animals)

    d = c.get(f"/api/me/animals/C1/{a.local_patient_id}", headers=H).json()
    assert d["name"] == pet["name"] and d["role"] == "owner" and d["medicines"]
    assert d["people"][0]["you"] and "•••" in d["people"][0]["contact"]

    day = (date.fromisoformat(a.admin_date) + timedelta(days=3)).isoformat()
    rep = c.post(f"/api/me/animals/C1/{a.local_patient_id}/reports", headers=H,
                 json={"text": f"{pet['name']} has been vomiting since the dose", "date": day}).json()
    assert rep["findings"] == ["Vomiting"]
    q = c.get("/api/clinics/C1/queue").json()
    mine = [x for x in q if x["source"] == "linked_user" and x["patient_id"] == a.local_patient_id]
    assert mine and mine[0]["record_kind"] == "linked_user:owner"

    # owner invites a sitter, sitter accepts with the code sent to them
    inv = c.post(f"/api/me/animals/C1/{a.local_patient_id}/invite", headers=H,
                 json={"contact": "sam.sitter@example.net", "role": "sitter"})
    assert inv.status_code == 200
    code, rid2 = _last_code(c, "sam.sitter@example.net")
    assert rid2 == inv.json()["request_id"]
    stok = c.post("/api/link/verify", json={"request_id": rid2, "code": code}).json()["token"]
    S = {"Authorization": f"Bearer {stok}"}
    sd = c.get(f"/api/me/animals/C1/{a.local_patient_id}", headers=S).json()
    assert sd["role"] == "sitter" and "people" not in sd          # only owners see who's linked
    assert c.post(f"/api/me/animals/C1/{a.local_patient_id}/invite", headers=S,
                  json={"contact": "x@example.net", "role": "sitter"}).status_code == 403

    sitter_id = next(p["user_id"] for p in c.get(f"/api/me/animals/C1/{a.local_patient_id}",
                                                  headers=H).json()["people"] if p["role"] == "sitter")
    assert c.delete(f"/api/me/animals/C1/{a.local_patient_id}/people/{sitter_id}", headers=H).status_code == 200
    assert c.get(f"/api/me/animals/C1/{a.local_patient_id}", headers=S).status_code == 403

    # someone else's animal is off limits
    other = next(x for x in ds.patients if x.clinic_id == "C1" and x.local_id != a.local_patient_id)
    assert c.get(f"/api/me/animals/C1/{other.local_id}", headers=H).status_code == 403
    assert c.get("/api/me/animals", headers={"Authorization": "Bearer forged.1.abc"}).status_code == 401
