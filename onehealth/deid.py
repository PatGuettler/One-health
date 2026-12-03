"""De-identification of free-text clinical notes.

Pass 1 (this module, deterministic):
  * known identifiers taken from the record's own structured fields
    (owner, pet, clinic, vets): exact, case-insensitive matching;
  * pattern detectors: emails, phones, microchips, street addresses,
    "Dr. <Name>", facility names, dates (shifted, not removed, so intervals
    between events are preserved).

Planned passes 2-3 (production): clinical NER (e.g. Presidio + custom models)
and a local open-weights LLM for context-dependent identifiers, with
low-confidence notes quarantined for human review. The canary leak test in
``tests/test_privacy.py`` runs on every build and fails if anything leaks.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, timedelta


@dataclass
class Span:
    start: int
    end: int
    label: str
    replacement: str


PATTERNS: list[tuple[str, re.Pattern]] = [
    ("EMAIL", re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")),
    ("MICROCHIP", re.compile(r"\b\d{15}\b")),
    ("PHONE", re.compile(r"\(?\b\d{3}\)?[\s.-]?\d{3}[\s.-]\d{4}\b")),
    ("ADDRESS", re.compile(
        r"\b\d{1,5}\s+(?:[A-Z][a-z]+\s){1,3}"
        r"(?:Street|St|Avenue|Ave|Road|Rd|Lane|Ln|Drive|Court|Ct|Boulevard|Blvd|Way)\b"
        r"(?:,\s*[A-Z][a-z]+(?:\s[A-Z][a-z]+)*,\s*[A-Z]{2}\b)?")),
    ("FACILITY", re.compile(
        r"\b(?:[A-Z][a-z]+\s){1,4}(?:Veterinary Specialists|Veterinary Hospital|"
        r"Animal Hospital|Animal Clinic|Animal Neurology|Veterinary|Pet Care)\b")),
    ("VET", re.compile(r"\bDr\.?\s+[A-Z][a-zA-Z'-]+")),
]
DATE_US = re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b")
DATE_ISO = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")


def shift_date(d: date, days: int) -> date:
    return d + timedelta(days=days)


def find_spans(text: str, known: dict[str, list[str]], shift_days: int) -> list[Span]:
    spans: list[Span] = []
    for label, pat in PATTERNS:
        for m in pat.finditer(text):
            spans.append(Span(m.start(), m.end(), label, f"[{label}]"))
    for label, values in known.items():
        for v in sorted({v for v in values if v and len(v) >= 2}, key=len, reverse=True):
            for m in re.finditer(rf"(?<![\w]){re.escape(v)}(?![\w])", text, re.IGNORECASE):
                spans.append(Span(m.start(), m.end(), label, f"[{label}]"))
    for m in DATE_US.finditer(text):
        try:
            d = date(int(m.group(3)), int(m.group(1)), int(m.group(2)))
        except ValueError:
            continue
        spans.append(Span(m.start(), m.end(), "DATE", shift_date(d, shift_days).isoformat()))
    for m in DATE_ISO.finditer(text):
        try:
            d = date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            continue
        spans.append(Span(m.start(), m.end(), "DATE", shift_date(d, shift_days).isoformat()))
    return _resolve(spans)


def _resolve(spans: list[Span]) -> list[Span]:
    """Keep non-overlapping spans, preferring the longest."""
    chosen: list[Span] = []
    for s in sorted(spans, key=lambda s: (-(s.end - s.start), s.start)):
        if all(s.end <= c.start or s.start >= c.end for c in chosen):
            chosen.append(s)
    return sorted(chosen, key=lambda s: s.start)


def redact(text: str, known: dict[str, list[str]], shift_days: int) -> tuple[str, list[Span]]:
    spans = find_spans(text, known, shift_days)
    out, pos = [], 0
    for s in spans:
        out.append(text[pos:s.start])
        out.append(s.replacement)
        pos = s.end
    out.append(text[pos:])
    return "".join(out), spans
