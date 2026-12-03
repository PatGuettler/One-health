from fastapi.testclient import TestClient


def test_end_to_end_review_flow(built):
    from onehealth import api
    api._db.cache_clear(); api._vault.cache_clear(); api._quality.cache_clear()
    c = TestClient(api.app)

    o = c.get("/api/overview").json()
    assert o["leaks"] == 0 and o["signals"] > 0

    q = c.get("/api/clinics/C1/queue").json()
    pending = [x for x in q if x["status"] == "suspected"]
    assert pending and pending[0]["patient_name"]  # vet sees own patient's name

    cid = pending[0]["case_id"]
    r = c.post(f"/api/cases/{cid}/review", json={"decision": "confirmed", "outcome": "Recovering"})
    assert r.status_code == 200 and r.json()["status"] == "confirmed"
    assert c.post(f"/api/cases/{cid}/review", json={"decision": "maybe"}).status_code == 400

    rep = c.get(f"/api/cases/{cid}/report").json()
    assert rep["status"].startswith("Draft")

    # Sponsor views are de-identified: no names from the clinic queue appear.
    product = pending[0]["product"]
    cases = c.get("/api/sponsor/cases", params={"product": product}).text
    assert pending[0]["patient_name"] not in cases
    assert pending[0]["owner"].split()[-1] not in cases
