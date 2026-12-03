"""Privacy gates. These run on every build; a failure blocks release."""

from onehealth import evaluate
from onehealth.deid import redact
from onehealth.vault import date_shift_days, patient_token


def test_no_vault_identifier_appears_in_analytics_store(built):
    res = evaluate.leak_scan(built["db"], built["vault"])
    assert res["identifiers"] > 5000
    assert res["leaks"] == [], res["leaks"][:5]


def test_canary_note_is_fully_redacted():
    note = ("Owner Zebediah Quarrington ((541) 555-0199, zq@example.org) of 77 Canary Lane, "
            "Bend, OR brought Waldo in. Microchip 985112233445566. Seen 03/14/2025 by Dr. Fenwick. "
            "Referred to Dr. Ostrander at Summit Veterinary Specialists.")
    known = {"OWNER": ["Zebediah", "Quarrington"], "PET": ["Waldo"], "CITY": ["Bend"]}
    red, _ = redact(note, known, shift_days=10)
    for canary in ["Zebediah", "Quarrington", "555-0199", "zq@example.org", "Canary Lane",
                   "Waldo", "985112233445566", "03/14/2025", "Fenwick", "Ostrander", "Summit"]:
        assert canary not in red, canary
    assert "2025-03-24" in red  # date shifted, not deleted


def test_microchip_links_same_animal_across_clinics_without_revealing_it():
    a = patient_token("C1", "C1-P1", "985000000000001")
    b = patient_token("C4", "C4-P9", "985000000000001")
    assert a == b and "985000000000001" not in a
    assert patient_token("C1", "C1-P1", None) != patient_token("C2", "C1-P1", None)


def test_date_shift_is_stable_nonzero_and_bounded():
    t = patient_token("C1", "C1-P1", "985000000000001")
    s = date_shift_days(t)
    assert s == date_shift_days(t) and s != 0 and -180 <= s <= 180


def test_cross_clinic_patients_are_linked(built):
    assert built["stats"]["linked_patients"] > 50


def test_audit_chain_detects_tampering(built):
    v = built["vault"]
    v.audit("test", "probe", {"x": 1})
    assert v.verify_audit_chain()
    v.db.execute("UPDATE audit_log SET actor='mallory' WHERE seq=1")
    assert not v.verify_audit_chain()
    v.db.rollback()
