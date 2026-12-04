"""The vet decides on one animal's day at a time: every medicine and reaction
together, one report out, and a reason for each 'not related'."""

import json

import pytest

from onehealth import pipeline, store, submit, synth
from onehealth.review import REASONS, feedback_examples, feedback_summary, review_episode
from onehealth.vault import Vault


@pytest.fixture()
def world(tmp_path):
    pipeline.run(synth.generate(seed=3, n_patients=400), tmp_path)
    return store.connect(tmp_path / "analytics.db"), Vault(tmp_path / "vault.db"), tmp_path


def _combo(db):
    """An episode with two medicines, preferring one with two reactions as well."""
    return db.execute("""SELECT episode FROM cases GROUP BY episode
                         HAVING COUNT(DISTINCT product) > 1
                         ORDER BY COUNT(DISTINCT preferred) DESC LIMIT 1""").fetchone()["episode"]


def test_one_report_names_every_confirmed_medicine_and_reaction(world, tmp_path):
    db, vault, _ = world
    ep = _combo(db)
    cases = [dict(r) for r in db.execute("SELECT * FROM cases WHERE episode=? ORDER BY case_id", (ep,))]
    assert len({c["product"] for c in cases}) > 1
    keep, drop = cases[:-1], cases[-1]
    src = vault.source(drop["visit_token"])
    pet = vault.patient_at_clinic(src["clinic_id"], src["local_patient_id"])["name"]

    with pytest.raises(ValueError):          # 'not related' needs a reason
        review_episode(db, vault, ep, [{"case_id": drop["case_id"], "decision": "dismissed"}], None)

    review_episode(db, vault, ep,
                   [{"case_id": c["case_id"], "decision": "confirmed"} for c in keep]
                   + [{"case_id": drop["case_id"], "decision": "dismissed", "reason": "wrong_drug",
                       "comment": f"{pet} started this one a week before."}], "Recovering")

    sink = submit.FolderSink(tmp_path / "fda")
    assert submit.send_pending(vault, [sink]) == {"sent": 1, "failed": 0}
    files = list((tmp_path / "fda").glob("*.json"))
    assert len(files) == 1
    p = json.loads(files[0].read_text())
    assert {x["name"] for x in p["products"]} == {c["product"] for c in keep}
    assert {e["term"] for e in p["events"]} == {c["preferred"] for c in keep}
    assert {(a["product"], a["event"]) for a in p["assessments"]} == \
        {(c["product"], c["preferred"]) for c in keep}

    # the vet's comment reaches the detector, without the pet's name
    fb = feedback_summary(db)
    assert fb["not_related"] == 1 and fb["comments"][0]["comment"] == "[PET] started this one a week before."
    assert {r["reason"] for r in fb["reasons"]} == set(REASONS)
    ex = list(feedback_examples(db))
    assert {e["label"] for e in ex} == {"related", "not_related"}
    assert all(pet not in json.dumps(e) for e in ex)

    # vet changes their mind after it went out: a follow-up, not a duplicate
    review_episode(db, vault, ep, [{"case_id": drop["case_id"], "decision": "confirmed"}], "Recovering")
    assert submit.send_pending(vault, [sink]) == {"sent": 1, "failed": 0}
    fu = [f for f in (tmp_path / "fda").glob("*.json") if "-fu" in f.name]
    assert len(fu) == 1
    p2 = json.loads(fu[0].read_text())
    assert p2["report"]["follow_up_to"] == p["report"]["unique_id"]
    assert len(p2["assessments"]) == len(cases)
    assert feedback_summary(db)["not_related"] == 0
    # nothing changed: nothing more is sent
    review_episode(db, vault, ep, [{"case_id": drop["case_id"], "decision": "confirmed"}], "Recovering")
    assert submit.send_pending(vault, [sink]) == {"sent": 0, "failed": 0}


def test_rejecting_everything_withdraws_the_unsent_report(world, tmp_path):
    db, vault, _ = world
    ep = _combo(db)
    ids = [r[0] for r in db.execute("SELECT case_id FROM cases WHERE episode=?", (ep,))]
    review_episode(db, vault, ep, [{"case_id": i, "decision": "confirmed"} for i in ids], None)
    review_episode(db, vault, ep, [{"case_id": i, "decision": "dismissed", "reason": "other_cause"}
                                   for i in ids], None)
    assert submit.send_pending(vault, [submit.FolderSink(tmp_path / "out")]) == {"sent": 0, "failed": 0}


def test_api_reviews_an_episode(built):
    from fastapi.testclient import TestClient

    from onehealth import api
    api._db.cache_clear(); api._vault.cache_clear()
    c = TestClient(api.app)
    q = c.get("/api/clinics/C1/queue").json()
    ep = next(x["episode"] for x in q if x["status"] == "suspected")
    pairs = [x for x in q if x["episode"] == ep]
    bad = c.post(f"/api/episodes/{ep}/review", json={"decisions": [
        {"case_id": pairs[0]["case_id"], "decision": "dismissed"}]})
    assert bad.status_code == 400
    ok = c.post(f"/api/episodes/{ep}/review", json={"outcome": "Recovered", "decisions": [
        {"case_id": x["case_id"], "decision": "confirmed"} for x in pairs]})
    assert ok.status_code == 200 and ok.json()["report_key"]
    assert [r["reason"] for r in c.get("/api/review/reasons").json()] == list(REASONS)
    assert "reasons" in c.get("/api/feedback").json()
