"""Public pet-owner lookup (concept): aggregates only, small cells suppressed.

Two questions an owner might ask:

* "Tell me about <medication>"  -> signs recorded in the month after a dose,
  shown against the usual (background) rate.
* "My dog is vomiting and ..."  -> how often dogs with those signs appear in
  the network, which breeds show them more than average, and which medicines
  were given in the month before more often than usual.

Design rules (see docs/12-public-owner-lookup.md):
* Nothing below the minimum cell size (11) is published: no breed, product or
  sign row with fewer than 11 animals/visits.
* No individual records, dates, regions or clinics: only counts and rates.
* Red-flag triage happens in the UI BEFORE any data is shown.
* Wording describes what vets recorded, never a diagnosis or causation.

The output of ``owner_index`` is a single JSON document that is safe to publish
as a static file, because every number in it has already been aggregated and
suppressed.
"""

from __future__ import annotations

from collections import defaultdict
from itertools import combinations

from . import analytics, config
from .vocab import EVENTS, OWNER_TERMS, PLAIN_NAMES, PRODUCTS

MIN_CELL = 11


def _recheck_visits(db) -> dict[str, dict]:
    """Follow-up visits (a previous visit 1..30 days earlier): the same population
    the signal analytics uses, so rates are comparable across views."""
    rows = db.execute("""
        SELECT v.visit_token, p.breed FROM visits v
        JOIN patients p ON p.patient_token = v.patient_token
        WHERE EXISTS (SELECT 1 FROM visits q WHERE q.patient_token = v.patient_token
                      AND julianday(v.visit_date) - julianday(q.visit_date) BETWEEN 1 AND ?)
    """, (config.EXPOSURE_WINDOW_DAYS,)).fetchall()
    visits = {r["visit_token"]: {"breed": r["breed"], "signs": set(), "products": set()} for r in rows}
    for r in db.execute("SELECT visit_token, preferred FROM mentions"):
        if r["visit_token"] in visits:
            visits[r["visit_token"]]["signs"].add(r["preferred"])
    for r in db.execute("""
        SELECT DISTINCT v.visit_token, e.product FROM visits v
        JOIN exposures e ON e.patient_token = v.patient_token
          AND julianday(v.visit_date) - julianday(e.admin_date) BETWEEN 1 AND ?
    """, (config.EXPOSURE_WINDOW_DAYS,)):
        if r["visit_token"] in visits:
            visits[r["visit_token"]]["products"].add(r["product"])
    return visits


def _pct(a: int, b: int) -> float:
    return round(100 * a / b, 1) if b else 0.0


def owner_index(db, min_cell: int = MIN_CELL, max_combo: int = 3) -> dict:
    visits = _recheck_visits(db)
    total = len(visits)
    breed_totals: dict[str, int] = defaultdict(int)
    product_totals: dict[str, int] = defaultdict(int)
    for v in visits.values():
        breed_totals[v["breed"]] += 1
        for p in v["products"]:
            product_totals[p] += 1

    pts = [e.preferred for e in EVENTS]
    combos: dict[str, dict] = {}
    for k in range(1, max_combo + 1):
        for combo in combinations(pts, k):
            need = set(combo)
            hits = [v for v in visits.values() if need <= v["signs"]]
            n = len(hits)
            key = "|".join(sorted(combo))
            if n < min_cell:
                combos[key] = {"n": None, "suppressed": True}
                continue
            by_breed, hidden_breeds = [], 0
            breed_hits: dict[str, int] = defaultdict(int)
            for v in hits:
                breed_hits[v["breed"]] += 1
            for breed, total_b in sorted(breed_totals.items()):
                c = breed_hits.get(breed, 0)
                if c < min_cell or total_b < min_cell:
                    hidden_breeds += 1 if c else 0
                    continue
                rr, lo, _hi = analytics._rate_ratio(c, total_b, n - c, total - total_b)
                by_breed.append({"breed": breed, "cases": c, "visits": total_b,
                                 "per100": _pct(c, total_b), "ratio": round(rr, 2),
                                 "higher": bool(lo > 1.0)})
            by_breed.sort(key=lambda r: (not r["higher"], -r["per100"]))
            after, hidden_products = [], 0
            prod_hits: dict[str, int] = defaultdict(int)
            for v in hits:
                for p in v["products"]:
                    prod_hits[p] += 1
            for p in PRODUCTS:
                c = prod_hits.get(p.name, 0)
                if c < min_cell:
                    hidden_products += 1 if c else 0
                    continue
                exposed = product_totals[p.name]
                rr, lo, _hi = analytics._rate_ratio(c, exposed, n - c, total - exposed)
                after.append({"product": p.name, "cases": c,
                              "share_pct": _pct(c, n),
                              "usual_share_pct": _pct(exposed, total),
                              "more_than_usual": bool(lo > 1.0)})
            after.sort(key=lambda r: (not r["more_than_usual"], -r["share_pct"]))
            combos[key] = {"n": n, "per100": _pct(n, total), "by_breed": by_breed,
                           "breeds_higher": sum(r["higher"] for r in by_breed),
                           "hidden_breeds": hidden_breeds, "after_products": after,
                           "hidden_products": hidden_products}

    sig = analytics.signals(db)
    products = {}
    for p in sig["products"]:
        shown, hidden = [], 0
        for e in p["events"]:
            if e["event"] not in PLAIN_NAMES:   # lab and vital findings: not on the owner page
                continue
            if e["exposed_cases"] < min_cell:
                hidden += 1 if e["exposed_cases"] else 0
                continue
            shown.append({"sign": e["event"], "plain": PLAIN_NAMES[e["event"]],
                          "cases": e["exposed_cases"],
                          "per100": round(e["rate_per_1000"] / 10, 1),
                          "usual_per100": round(e["background_per_1000"] / 10, 1),
                          "more_than_usual": e["signal"]})
        shown.sort(key=lambda r: -r["per100"])
        products[p["product"]] = {"drug_class": p["drug_class"], "route": p["route"],
                                  "indication": p["indication"], "dogs": p["exposed_visits"],
                                  "signs": shown, "hidden_signs": hidden}

    return {
        "min_cell": min_cell,
        "recheck_visits": total,
        "window_days": config.EXPOSURE_WINDOW_DAYS,
        "signs": [{"sign": pt, "plain": PLAIN_NAMES[pt], "phrases": list(OWNER_TERMS[pt])}
                  for pt in pts],
        "combos": combos,
        "products": products,
    }
