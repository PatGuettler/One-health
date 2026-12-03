from onehealth import analytics, evaluate
from onehealth.extract import extract


def pts(note):
    return {m.preferred for m in extract(note)}


def test_affirmed_mention_is_extracted():
    assert pts("Owner reports [PET] has vomited 3 times since the Meloxa dose.") == {"Vomiting"}


def test_negated_hypothetical_and_historical_are_ignored():
    assert pts("No vomiting or diarrhea.") == set()
    assert pts("Owner denies seizures and lethargy.") == set()
    assert pts("Advised owner to monitor for vomiting, lethargy or changes and call if concerned.") == set()
    assert pts("Hx of seizure as a puppy, none since.") == set()


def test_not_eating_well_is_affirmed_not_negated():
    assert pts("[PET] has not been eating well over the past 4 days.") == {"Inappetence"}


def test_extraction_meets_phase0_targets_on_synthetic(built):
    m = evaluate.extraction_metrics(built["db"], built["vault"], built["ds"].truth)
    # Phase A0 gate (docs/08): recall >= 0.85, precision >= 0.70
    assert m["recall"] >= 0.85, m
    assert m["precision"] >= 0.70, m


def test_seeded_signals_are_found_and_negative_control_is_not(built):
    s = {p["product"]: {e["event"] for e in p["events"] if e["signal"]}
         for p in analytics.signals(built["db"])["products"]}
    assert {"Ataxia", "Polyuria/polydipsia"} <= s["Flexumab"]
    assert {"Vomiting", "Diarrhoea"} <= s["Meloxa"]
    assert "Seizure" in s["Tickguard"]
    assert "Lethargy" in s["Itchstop"]
    assert s["Dermumab"] == set()  # no seeded signal -> nothing flagged


def test_lab_and_vital_patterns_are_found_and_the_negative_control_stays_clean(built):
    from onehealth import analytics
    sig = {p["product"]: {e["event"]: e for e in p["events"]} for p in analytics.signals(built["db"])["products"]}
    assert sig["Meloxa"]["Elevated liver enzymes"]["signal"]
    assert sig["Meloxa"]["Elevated liver enzymes"]["unit"] == "lab panels"
    assert sig["Meloxa"]["Weight loss"]["signal"]
    assert sig["Itchstop"]["Neutropenia"]["signal"]
    assert sig["Flexumab"]["Azotaemia"]["signal"]
    assert not any(e["signal"] for e in sig["Dermumab"].values())
