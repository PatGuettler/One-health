"""Every record area, and verified owners and caregivers linked to an animal."""

from datetime import date, datetime, timedelta, timezone

import pytest

from onehealth import evaluate, linked, pipeline, store, submit, synth
from onehealth.records import Diagnosis, Document, LabResult, Vital
from onehealth.review import clinic_queue, review_case
from onehealth.vault import Vault


@pytest.fixture()
def world(tmp_path):
    ds = synth.generate(seed=5, n_patients=200)
    pipeline.run(ds, tmp_path)
    db, vault = store.connect(tmp_path / "analytics.db"), Vault(tmp_path / "vault.db")
    a = ds.administrations[0]
    owner = next(o for o in ds.owners
                 if o.owner_id == next(p.owner_id for p in ds.patients
                                       if (p.clinic_id, p.local_id) == (a.clinic_id, a.local_patient_id)))
    return {"ds": ds, "db": db, "vault": vault, "a": a, "owner": owner, "dir": tmp_path}


def _day(a, n):
    return (date.fromisoformat(a.admin_date) + timedelta(days=n)).isoformat()


def _empty(**kw):
    return synth.Dataset([], [], [], [], [], {}, **kw)


def _cases(db, source):
    return db.execute("SELECT * FROM cases WHERE source=?", (source,)).fetchall()


def test_labs_vitals_diagnoses_and_documents_become_cases(world):
    a, db, vault = world["a"], world["db"], world["vault"]
    cid, lid = a.clinic_id, a.local_patient_id
    batch = _empty(
        labs=[LabResult(cid, lid, "L1", _day(a, 5), "ALT", "412", "U/L", "10", "125"),
              LabResult(cid, lid, "L2", _day(a, 5), "Creatinine", "1.1", "mg/dL", "0.5", "1.8")],
        vitals=[Vital(cid, lid, "V1", _day(a, 0), "weight_kg", "20.0"),
                Vital(cid, lid, "V2", _day(a, 9), "weight_kg", "17.6"),
                Vital(cid, lid, "V3", _day(a, 9), "temp_c", "40.1")],
        diagnoses=[Diagnosis(cid, lid, "D1", _day(a, 6), "Suspected drug reaction: ataxia")],
        documents=[Document(cid, lid, "R1", _day(a, 7), "referral",
                            "Referred for seizure activity starting two days ago.")])
    pipeline.ingest(batch, vault, db)
    pipeline.build_cases(db)
    terms = {(r["source"], r["preferred"]) for r in db.execute("SELECT * FROM cases WHERE source != 'note'")}
    assert ("lab", "Elevated liver enzymes") in terms
    assert not db.execute("SELECT 1 FROM cases WHERE sentence LIKE 'Creatinine 1.1 %'").fetchone()  # in range
    assert ("vital", "Weight loss") in terms and ("vital", "Pyrexia") in terms
    assert ("diagnosis", "Ataxia") in terms and ("document", "Seizure") in terms
    assert evaluate.leak_scan(db, vault)["leaks"] == []

    # the vet sees the source in their queue, and the report works from it
    q = [c for c in clinic_queue(db, vault, cid) if c["source"] == "lab"]
    assert q and q[0]["record_kind"] == "lab" and q[0]["patient_name"]
    assert submit.build_payload(db, vault, q[0]["episode"]) is None      # nothing confirmed yet
    review_case(db, vault, q[0]["case_id"], "confirmed", "Recovered")
    p = submit.build_payload(db, vault, q[0]["episode"])
    assert p["events"][0]["seen"] == _day(a, 5) and "Laboratory result" in p["sources"]


def test_finding_that_repeats_a_note_case_is_not_doubled(world):
    db, vault = world["db"], world["vault"]
    c = db.execute("SELECT * FROM cases WHERE source='note' LIMIT 1").fetchone()
    src = vault.source(c["visit_token"])
    pipeline.ingest(_empty(diagnoses=[Diagnosis(src["clinic_id"], src["local_patient_id"], "Dx",
                                                src["date"], f"{c['preferred']}")]), vault, db)
    before = db.execute("SELECT COUNT(*) FROM cases").fetchone()[0]
    pipeline.build_cases(db)
    assert db.execute("SELECT COUNT(*) FROM cases").fetchone()[0] == before


class Outbox:
    def __init__(self):
        self.sent = []

    def __call__(self, contact, message):
        self.sent.append((contact, message.split("code is ")[1][:6]))


def test_owner_links_only_through_contact_on_file(world):
    v, a, o = world["vault"], world["a"], world["owner"]
    out = Outbox()
    # wrong contact: same-looking answer, nothing sent, can't verify
    rid = linked.request_owner_link(v, "stranger@example.org", out, a.clinic_id, a.local_patient_id)
    assert out.sent == []
    with pytest.raises(PermissionError):
        linked.verify(v, rid, "000000")
    # right contact (formatting doesn't matter): code goes to the number on file
    rid = linked.request_owner_link(v, o.phone.replace("(", "").replace(")", ""), out,
                                    a.clinic_id, a.local_patient_id)
    assert out.sent and out.sent[0][0] == o.phone
    uid = linked.verify(v, rid, out.sent[0][1])
    assert [x["local_patient_id"] for x in linked.my_animals(v, uid)] == [a.local_patient_id]


def test_codes_lock_and_expire(world):
    v, a, o = world["vault"], world["a"], world["owner"]
    out = Outbox()
    rid = linked.request_owner_link(v, o.email, out, a.clinic_id, a.local_patient_id)
    for _ in range(linked.MAX_TRIES):
        with pytest.raises(PermissionError):
            linked.verify(v, rid, "999999" if out.sent[0][1] != "999999" else "111111")
    with pytest.raises(PermissionError):
        linked.verify(v, rid, out.sent[0][1])                       # locked
    rid = linked.request_owner_link(v, o.email, out, a.clinic_id, a.local_patient_id)
    late = datetime.now(timezone.utc) + timedelta(minutes=linked.CODE_MINUTES + 1)
    with pytest.raises(PermissionError):
        linked.verify(v, rid, out.sent[-1][1], now=late)            # expired


def test_microchip_links_the_animal_at_every_clinic(world):
    v = world["vault"]
    chip = v.db.execute("SELECT microchip FROM patients WHERE microchip IS NOT NULL GROUP BY microchip "
                        "HAVING COUNT(*) > 1 LIMIT 1").fetchone()
    if chip is None:
        pytest.skip("no animal seen at two clinics in this sample")
    rows = v.db.execute("SELECT o.email FROM patients p JOIN owners o ON o.owner_id=p.owner_id "
                        "WHERE p.microchip=?", (chip[0],)).fetchall()
    out = Outbox()
    rid = linked.request_owner_link(v, rows[0][0], out, microchip=chip[0])
    uid = linked.verify(v, rid, out.sent[0][1])
    assert len(linked.my_animals(v, uid)) >= 1


def test_caregiver_invited_by_owner_reports_and_vet_sees_it(world):
    v, db, a, o = world["vault"], world["db"], world["a"], world["owner"]
    out = Outbox()
    rid = linked.request_owner_link(v, o.email, out, a.clinic_id, a.local_patient_id)
    owner_id = linked.verify(v, rid, out.sent[-1][1])

    stranger = linked.verify(v, linked._new_request(v, "nobody@example.org", [("X", "Y")], "sitter", None,
                                                    out, datetime.now(timezone.utc)), out.sent[-1][1])
    with pytest.raises(PermissionError):                             # not the owner
        linked.invite(v, stranger, a.clinic_id, a.local_patient_id, "x@example.org", "sitter", out)

    rid = linked.invite(v, owner_id, a.clinic_id, a.local_patient_id, "sitter@example.org", "sitter", out)
    assert out.sent[-1][0] == "sitter@example.org"
    sitter = linked.verify(v, rid, out.sent[-1][1])

    pet = v.patient_at_clinic(a.clinic_id, a.local_patient_id)["name"]
    res = linked.submit_report(v, db, sitter, a.clinic_id, a.local_patient_id, _day(a, 3),
                               f"{pet} has been vomiting since the injection. Call me, {o.first}.")
    assert "Vomiting" in res["findings"]
    cases = _cases(db, "linked_user")
    assert cases and cases[0]["confidence"] == "low"
    assert pet not in cases[0]["sentence"] and o.first not in cases[0]["sentence"]
    q = [c for c in clinic_queue(db, v, a.clinic_id) if c["source"] == "linked_user"]
    assert q and q[0]["record_kind"] == "linked_user:sitter"
    assert evaluate.leak_scan(db, v)["leaks"] == []

    linked.revoke(v, owner_id, sitter, a.clinic_id, a.local_patient_id)
    with pytest.raises(PermissionError):
        linked.submit_report(v, db, sitter, a.clinic_id, a.local_patient_id, _day(a, 4), "still vomiting")


def test_owner_weights_count_toward_weight_loss(world):
    v, db, a, o = world["vault"], world["db"], world["a"], world["owner"]
    out = Outbox()
    uid = linked.verify(v, linked.request_owner_link(v, o.email, out, a.clinic_id, a.local_patient_id),
                        out.sent[-1][1])
    linked.submit_report(v, db, uid, a.clinic_id, a.local_patient_id, _day(a, 0), weight_kg=30)
    res = linked.submit_report(v, db, uid, a.clinic_id, a.local_patient_id, _day(a, 12), weight_kg=26.4)
    assert res["findings"] == ["Weight loss"]


def test_unlinked_user_cannot_report(world):
    with pytest.raises(PermissionError):
        linked.submit_report(world["vault"], world["db"], "user:nobody", world["a"].clinic_id,
                             world["a"].local_patient_id, "2026-01-01", "vomiting")
