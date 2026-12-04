"""Clinic staff can find any pet or client at their clinic and open the record; each read is audited."""


def test_directory_and_chart(built):
    from fastapi.testclient import TestClient

    from onehealth import api
    api._db.cache_clear(); api._vault.cache_clear()
    c = TestClient(api.app)
    d = c.get("/api/clinics/C1/patients").json()
    assert len(d) > 100 and {"id", "name", "owner", "phone", "email", "chip", "to_review"} <= set(d[0])
    flagged = next(p for p in d if p["to_review"])
    ch = c.get(f"/api/clinics/C1/patients/{flagged['id']}").json()
    assert ch["name"] == flagged["name"] and ch["client"]["phone"] == flagged["phone"]
    assert any(f["status"] == "suspected" for f in ch["flagged"]) and ch["visits"] and ch["medicines"]
    assert c.get("/api/clinics/C1/patients/nope").status_code == 400
    v = built["vault"]
    actions = [r[0] for r in v.db.execute("SELECT action FROM audit_log ORDER BY seq DESC LIMIT 5")]
    assert "view_patient_chart" in actions
