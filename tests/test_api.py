from fastapi.testclient import TestClient


def test_end_to_end_review_flow(built):
    from onehealth import api
    api._db.cache_clear(); api._vault.cache_clear(); api._quality.cache_clear()
    api._owner_index.cache_clear()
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


def test_server_serves_ui_assets(built):
    from onehealth import api
    c = TestClient(api.app)
    html = c.get("/").text
    assert 'src="static/app.js"' in html
    assert c.get("/static/app.js").status_code == 200


def test_static_export_has_every_file_the_ui_needs(built, tmp_path):
    import json

    from onehealth.export_static import export
    from onehealth.vocab import PRODUCTS
    out = tmp_path / "demo"
    export(out)
    assert 'data-static-base="data/"' in (out / "index.html").read_text()
    for f in ["overview.json", "examples.json", "clinics.json", "outcomes.json", "signals.json",
              "owner.json"]:
        assert (out / "data" / f).exists(), f
    for cl in json.loads((out / "data" / "clinics.json").read_text()):
        queue = json.loads((out / "data" / "queue" / f"{cl['clinic_id']}.json").read_text())
        assert all("report" in c for c in queue)
    for p in PRODUCTS:
        slug = p.name.lower()
        assert (out / "data" / "cases" / f"{slug}.json").exists()
        assert (out / "data" / "lots" / f"{slug}.json").exists()
