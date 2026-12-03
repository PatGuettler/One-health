import json

from onehealth import owner


def _index(built):
    from onehealth import api
    api._db.cache_clear(); api._owner_index.cache_clear()
    return owner.owner_index(api._db())


def test_no_published_number_is_below_min_cell(built):
    idx = _index(built)
    m = idx["min_cell"]
    for key, c in idx["combos"].items():
        if c.get("suppressed"):
            assert c["n"] is None
            continue
        assert c["n"] >= m, key
        assert all(b["cases"] >= m and b["visits"] >= m for b in c["by_breed"])
        assert all(a["cases"] >= m for a in c["after_products"])
    for p in idx["products"].values():
        assert all(s["cases"] >= m for s in p["signs"])


def test_owner_index_contains_no_identifiers(built):
    from onehealth import api
    text = json.dumps(_index(built)).lower()
    assert "visit_token" not in text and "patient_token" not in text
    for ident in api._vault().all_identifier_strings():
        s = str(ident).strip().lower()
        if len(s) >= 5 and not s.isdigit():
            assert f'"{s}"' not in text, s


def test_planted_breed_tendency_and_drug_signal_show_up(built):
    idx = _index(built)
    ataxia = idx["combos"]["Ataxia"]
    flagged = {b["breed"] for b in ataxia["by_breed"] if b["higher"]}
    assert "Dachshund" in flagged
    meloxa = {s["sign"]: s for s in idx["products"]["Meloxa"]["signs"]}
    assert meloxa["Vomiting"]["more_than_usual"]
