"""Turn structured record areas into coded events (findings).

Text areas (diagnoses, documents, linked users' reports) go through the same
redaction and extractor as visit notes. Structured areas use rules:

    lab results   outside the lab's own reference range, by test family
    weight        a drop of 10% or more from the last weight within 60 days
    temperature   39.7 °C or higher (fever)
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

from .records import LabResult, Vital


@dataclass
class Finding:
    preferred: str
    soc: str
    detail: str            # short, identity-free description shown to the vet


# test name pattern -> (term if high, term if low, system organ class)
LAB_RULES: list[tuple[re.Pattern, str | None, str | None, str]] = [
    (re.compile(r"\b(alt|sgpt|alp|alkp|ast|ggt|bilirubin|tbil)\b", re.I),
     "Elevated liver enzymes", None, "Hepatobiliary disorders"),
    (re.compile(r"\b(creat|creatinine|bun|urea|sdma)\b", re.I),
     "Azotaemia", None, "Renal and urinary disorders"),
    (re.compile(r"\b(plt|platelets?)\b", re.I),
     None, "Thrombocytopenia", "Blood and lymphatic system disorders"),
    (re.compile(r"\b(neut|neutrophils?|wbc|leukocytes?)\b", re.I),
     None, "Neutropenia", "Blood and lymphatic system disorders"),
    (re.compile(r"\b(hct|pcv|haematocrit|hematocrit|rbc|hgb|haemoglobin|hemoglobin)\b", re.I),
     None, "Anaemia", "Blood and lymphatic system disorders"),
    (re.compile(r"\b(glu|glucose)\b", re.I),
     "Hyperglycaemia", "Hypoglycaemia", "Metabolism and nutrition disorders"),
]
# Coded events that come from structured areas, and what each is measured
# per when computing rates (a lab panel, a weigh-in, a temperature reading).
STRUCTURED_TERMS: dict[str, tuple[str, str]] = {
    "Elevated liver enzymes": ("Hepatobiliary disorders", "lab"),
    "Azotaemia": ("Renal and urinary disorders", "lab"),
    "Thrombocytopenia": ("Blood and lymphatic system disorders", "lab"),
    "Neutropenia": ("Blood and lymphatic system disorders", "lab"),
    "Anaemia": ("Blood and lymphatic system disorders", "lab"),
    "Hyperglycaemia": ("Metabolism and nutrition disorders", "lab"),
    "Hypoglycaemia": ("Metabolism and nutrition disorders", "lab"),
    "Weight loss": ("Metabolism and nutrition disorders", "vital:weight_kg"),
    "Pyrexia": ("General signs or symptoms", "vital:temp_c"),
}
UNIT_LABEL = {"note": "visits", "lab": "lab panels", "vital:weight_kg": "weigh-ins",
              "vital:temp_c": "temperature readings"}
FEVER_C = 39.7
WEIGHT_DROP = 0.10
WEIGHT_LOOKBACK_DAYS = 60


def _num(x: str) -> float | None:
    m = re.search(r"-?\d+(?:\.\d+)?", str(x or "").replace(",", ""))
    return float(m.group()) if m else None


def lab_findings(r: LabResult) -> list[Finding]:
    v, lo, hi = _num(r.value), _num(r.low), _num(r.high)
    if v is None:
        return []
    for pat, high_term, low_term, soc in LAB_RULES:
        if not pat.search(r.test):
            continue
        unit = f" {r.unit}" if r.unit else ""
        if high_term and hi is not None and v > hi:
            return [Finding(high_term, soc, f"{r.test} {r.value}{unit} (above {r.high})")]
        if low_term and lo is not None and v < lo:
            return [Finding(low_term, soc, f"{r.test} {r.value}{unit} (below {r.low})")]
        return []
    return []


def vital_findings(v: Vital, previous_weights: list[tuple[str, float]]) -> list[Finding]:
    """``previous_weights``: (date, kg) for this animal before ``v.date``."""
    x = _num(v.value)
    if x is None:
        return []
    if v.kind == "temp_c" and x >= FEVER_C:
        return [Finding("Pyrexia", "General signs or symptoms", f"Temperature {x:g} °C")]
    if v.kind == "weight_kg":
        d = date.fromisoformat(v.date)
        recent = [(p_d, w) for p_d, w in previous_weights
                  if 0 < (d - date.fromisoformat(p_d)).days <= WEIGHT_LOOKBACK_DAYS]
        if recent:
            p_d, w = max(recent)
            if w > 0 and (w - x) / w >= WEIGHT_DROP:
                return [Finding("Weight loss", "Metabolism and nutrition disorders",
                                f"Weight {w:g} → {x:g} kg ({(w - x) / w:.0%} down in "
                                f"{(d - date.fromisoformat(p_d)).days} days)")]
    return []
