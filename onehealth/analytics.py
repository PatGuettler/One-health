"""Signal analytics with denominators.

Spontaneous reporting systems only count reports. Because clinic records
include every administration (billing/Rx lines), we can compute event RATES
among exposed animals and compare them with a background rate in comparable
unexposed visits:

* exposed visit   = a visit 1..30 days after a dose of product P, and of no
                     other monitored product (an animal on two medicines would
                     otherwise lend one drug's side effects to the other; those
                     visits are counted separately as "with other medicines")
* comparator visit = a recheck visit 1..30 days after a previous visit with
                     no dose of any monitored product in that window

Findings from labs and vitals get rates the same way, measured per lab panel,
weigh-in or temperature reading instead of per visit:

* exposed unit    = an animal's lab panel (or weigh-in, temperature) 1..30 days
                    after a dose of P
* comparator unit = one with no dose of any monitored product in the 30 days before

Diagnoses, documents and owner/caregiver reports add cases (and vet-confirmed
counts) but not rates: there's no fair denominator for them.

Rate ratio (RR) with a 95% CI on the log scale; a signal is flagged when the
lower CI bound exceeds 1 and there are at least 3 exposed cases. This is a
screening statistic, not proof of causation: it tells a safety team where to
look. Production adds stratification (breed, age, indication) and
disproportionality measures (PRR/ROR) for comparison with FDA reports.
"""

from __future__ import annotations

import math
from collections import defaultdict

from . import config
from .findings import STRUCTURED_TERMS, UNIT_LABEL
from .vocab import EVENTS, PRODUCTS


def _structured_units(db):
    """Per kind (lab, weigh-in, temperature): units = animal + day, the dosed
    units per product, the undosed comparator units, and units with each finding."""
    W = config.EXPOSURE_WINDOW_DAYS
    out = {}
    for kind in sorted({k for _, k in STRUCTURED_TERMS.values()}):
        units = {(r["patient_token"], r["record_date"]) for r in db.execute(
            "SELECT DISTINCT patient_token, record_date FROM observations WHERE kind=?", (kind,))}
        if not units:
            continue
        prods: dict[tuple, set] = defaultdict(set)
        dosed: set = set()
        for r in db.execute("""
            SELECT DISTINCT o.patient_token, o.record_date, e.product,
                   julianday(o.record_date) - julianday(e.admin_date) AS d
            FROM observations o JOIN exposures e ON e.patient_token = o.patient_token
              AND julianday(o.record_date) - julianday(e.admin_date) BETWEEN 0 AND ?
            WHERE o.kind = ?""", (W, kind)):
            u = (r["patient_token"], r["record_date"])
            dosed.add(u)
            if r["d"] >= 1:
                prods[u].add(r["product"])
        by_product, co = _split_single(prods)
        with_term: dict[str, set] = defaultdict(set)
        for r in db.execute("""
            SELECT DISTINCT f.patient_token, f.record_date, f.preferred FROM findings f
            JOIN observations o ON o.record_token = f.record_token WHERE o.kind = ?""", (kind,)):
            with_term[r["preferred"]].add((r["patient_token"], r["record_date"]))
        out[kind] = {"by_product": by_product, "co": co, "comparator": units - dosed, "with": with_term}
    return out


def _qualifying_visits(db):
    W = config.EXPOSURE_WINDOW_DAYS
    exposed = db.execute("""
        SELECT DISTINCT v.visit_token, e.product
        FROM visits v JOIN exposures e ON e.patient_token = v.patient_token
          AND julianday(v.visit_date) - julianday(e.admin_date) BETWEEN 1 AND ?
    """, (W,)).fetchall()
    comparator = db.execute("""
        SELECT v.visit_token FROM visits v
        WHERE EXISTS (SELECT 1 FROM visits p WHERE p.patient_token = v.patient_token
                      AND julianday(v.visit_date) - julianday(p.visit_date) BETWEEN 1 AND ?)
          AND NOT EXISTS (SELECT 1 FROM exposures e WHERE e.patient_token = v.patient_token
                      AND julianday(v.visit_date) - julianday(e.admin_date) BETWEEN 0 AND ?)
    """, (W, W)).fetchall()
    prods: dict[str, set[str]] = defaultdict(set)
    for r in exposed:
        prods[r["visit_token"]].add(r["product"])
    by_product, co = _split_single(prods)
    return by_product, co, {r["visit_token"] for r in comparator}


def _split_single(prods: dict) -> tuple[dict, dict]:
    """unit -> products given  =>  (product -> units on that product alone,
    product -> units where it was given with another monitored product)."""
    alone: dict[str, set] = defaultdict(set)
    co: dict[str, set] = defaultdict(set)
    for u, ps in prods.items():
        for p in ps:
            (alone if len(ps) == 1 else co)[p].add(u)
    return alone, co


def _rate_ratio(a: int, n1: int, c: int, n0: int) -> tuple[float, float, float]:
    if a == 0 or c == 0:
        a, c, n1, n0 = a + 0.5, c + 0.5, n1 + 1, n0 + 1
    rr = (a / n1) / (c / n0)
    se = math.sqrt(max(1 / a - 1 / n1 + 1 / c - 1 / n0, 1e-9))
    return rr, math.exp(math.log(rr) - 1.96 * se), math.exp(math.log(rr) + 1.96 * se)


def signals(db, product: str | None = None) -> dict:
    by_product, co_visits, comparator = _qualifying_visits(db)
    mentions: dict[str, set[str]] = defaultdict(set)
    for r in db.execute("SELECT visit_token, preferred FROM mentions"):
        mentions[r["preferred"]].add(r["visit_token"])
    confirmed: dict[tuple[str, str], int] = defaultdict(int)
    pending: dict[tuple[str, str], int] = defaultdict(int)
    for r in db.execute("SELECT product, preferred, status, COUNT(DISTINCT visit_token) n "
                        "FROM cases GROUP BY product, preferred, status"):
        if r["status"] == "confirmed":
            confirmed[(r["product"], r["preferred"])] = r["n"]
        elif r["status"] == "suspected":
            pending[(r["product"], r["preferred"])] = r["n"]

    n0 = len(comparator)
    structured = _structured_units(db)
    out = []
    for p in PRODUCTS:
        if product and p.name.lower() != product.lower():
            continue
        exp = by_product.get(p.name, set())
        n1 = len(exp)
        rows = []
        for ev in EVENTS:
            a = len(exp & mentions[ev.preferred])
            c = len(comparator & mentions[ev.preferred])
            rr, lo, hi = _rate_ratio(a, n1, c, n0) if n1 and n0 else (0, 0, 0)
            rows.append({
                "event": ev.preferred, "soc": ev.soc,
                "exposed_cases": a, "exposed_n": n1,
                "rate_per_1000": round(1000 * a / n1, 1) if n1 else 0,
                "background_cases": c, "background_n": n0,
                "background_per_1000": round(1000 * c / n0, 1) if n0 else 0,
                "rr": round(rr, 2), "ci_low": round(lo, 2), "ci_high": round(hi, 2),
                "signal": bool(a >= 3 and lo > 1.0),
                "confirmed": confirmed[(p.name, ev.preferred)],
                "pending_review": pending[(p.name, ev.preferred)],
            })
        for row in rows:
            row["unit"] = UNIT_LABEL["note"]
        for term, (soc, kind) in STRUCTURED_TERMS.items():
            u = structured.get(kind)
            if not u:
                continue
            e1, comp = u["by_product"].get(p.name, set()), u["comparator"]
            s1, s0 = len(e1), len(comp)
            a = len(e1 & u["with"][term])
            c = len(comp & u["with"][term])
            if not (s1 and s0) or (a == 0 and c == 0):
                continue
            rr, lo, hi = _rate_ratio(a, s1, c, s0)
            rows.append({
                "event": term, "soc": soc, "unit": UNIT_LABEL[kind],
                "exposed_cases": a, "exposed_n": s1,
                "rate_per_1000": round(1000 * a / s1, 1),
                "background_cases": c, "background_n": s0,
                "background_per_1000": round(1000 * c / s0, 1),
                "rr": round(rr, 2), "ci_low": round(lo, 2), "ci_high": round(hi, 2),
                "signal": bool(a >= 3 and lo > 1.0),
                "confirmed": confirmed[(p.name, term)],
                "pending_review": pending[(p.name, term)],
            })
        rows.sort(key=lambda r: (not r["signal"], -r["rr"]))
        out.append({"product": p.name, "drug_class": p.drug_class, "route": p.route,
                    "indication": p.indication, "exposed_visits": n1,
                    "with_other_medicines": len(co_visits.get(p.name, ())), "events": rows,
                    "n_signals": sum(r["signal"] for r in rows)})
    return {"comparator_visits": n0, "window_days": config.EXPOSURE_WINDOW_DAYS,
            "products": out}


def sponsor_cases(db, product: str, event: str | None = None) -> list[dict]:
    q = ("SELECT c.case_id, c.product, c.lot, c.preferred, c.soc, c.sentence, "
         "c.days_since_dose, c.onset_days, c.confidence, c.status, c.outcome, c.source, "
         "p.breed, p.sex, COALESCE(v.age_years, f.age_years) AS age_years, cl.region "
         "FROM cases c JOIN patients p ON p.patient_token = c.patient_token "
         "LEFT JOIN visits v ON v.visit_token = c.visit_token "
         "LEFT JOIN findings f ON f.record_token = c.visit_token AND f.preferred = c.preferred "
         "JOIN clinics cl ON cl.clinic_token = c.clinic_token "
         "WHERE lower(c.product) = lower(?) AND c.status != 'dismissed'")
    args: list = [product]
    if event:
        q += " AND c.preferred = ?"
        args.append(event)
    q += " ORDER BY c.status = 'confirmed' DESC, c.case_id LIMIT 200"
    return [dict(r) for r in db.execute(q, args)]


def lot_breakdown(db, product: str) -> list[dict]:
    return [dict(r) for r in db.execute("""
        SELECT e.lot, COUNT(DISTINCT e.id) AS doses,
               (SELECT COUNT(*) FROM cases c WHERE c.product = e.product AND c.lot = e.lot
                AND c.status != 'dismissed') AS cases
        FROM exposures e WHERE lower(e.product) = lower(?) GROUP BY e.lot ORDER BY e.lot
    """, (product,))]
