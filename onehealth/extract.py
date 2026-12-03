"""Adverse-event mention extraction (rule-based baseline).

Finds AFFIRMED event mentions in a (de-identified) note, ignoring negated
("no vomiting"), hypothetical ("monitor for lethargy") and historical
("hx of seizures as a puppy") mentions.

This is the transparent, testable baseline. The production design adds a
local open-weights LLM pass for phrasings outside the lexicon (the synthetic
data deliberately includes some, so measured recall is below 100%). Every
extracted event keeps the exact source sentence so a vet can verify it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .vocab import (EVENTS, HISTORICAL_CUES, HYPOTHETICAL_CUES, NEGATION_CUES, PRODUCTS,
                    TEMPORAL_CUES)

SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+|\n+")
ONSET = re.compile(r"(\d+)\s+days?")


def _cue_regex(cues: tuple[str, ...]) -> re.Pattern:
    parts = [rf"\b{re.escape(c.strip())}" + (r"\b" if c[-1].isalnum() or c.endswith(" ") else "")
             for c in cues]
    return re.compile("|".join(parts), re.IGNORECASE)


NEG = _cue_regex(NEGATION_CUES)
HYP = _cue_regex(HYPOTHETICAL_CUES)
HIST = _cue_regex(HISTORICAL_CUES)
TEMP = _cue_regex(TEMPORAL_CUES)
PRODUCT_RE = re.compile(r"\b(" + "|".join(p.name for p in PRODUCTS) + r")\b", re.IGNORECASE)
TERM_RES = [(e, re.compile(r"(?<![a-z])(" + "|".join(re.escape(t) for t in
                                                      sorted(e.lexicon, key=len, reverse=True))
                           + r")(?![a-z])", re.IGNORECASE)) for e in EVENTS]


@dataclass
class Mention:
    preferred: str
    soc: str
    term: str
    sentence: str
    product_in_sentence: str | None
    temporal_cue: bool
    onset_days: int | None


def _clause_prefix(sentence: str, start: int) -> str:
    prefix = sentence[:start]
    # Negation/hypothesis scope ends at a clause break.
    for brk in (";", " but ", ", but "):
        i = prefix.lower().rfind(brk)
        if i >= 0:
            prefix = prefix[i + len(brk):]
    return prefix


def extract(note: str) -> list[Mention]:
    found: dict[str, Mention] = {}
    for sentence in (s.strip() for s in SENTENCE_SPLIT.split(note)):
        if not sentence:
            continue
        sentence_flags = HIST.search(sentence) or HYP.search(sentence)
        for ev, rx in TERM_RES:
            if ev.preferred in found:
                continue
            for m in rx.finditer(sentence):
                prefix = _clause_prefix(sentence, m.start())
                if NEG.search(prefix) or sentence_flags:
                    continue
                prod = PRODUCT_RE.search(sentence)
                onset = ONSET.search(sentence)
                found[ev.preferred] = Mention(
                    preferred=ev.preferred, soc=ev.soc, term=m.group(1), sentence=sentence,
                    product_in_sentence=prod.group(1) if prod else None,
                    temporal_cue=bool(TEMP.search(sentence)),
                    onset_days=int(onset.group(1)) if onset else None)
                break
    return list(found.values())


def confidence(m: Mention, product: str) -> str:
    named = m.product_in_sentence and m.product_in_sentence.lower() == product.lower()
    if named and m.temporal_cue:
        return "high"
    if named or m.temporal_cue:
        return "medium"
    return "low"
