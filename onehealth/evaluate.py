"""Evaluation against synthetic ground truth: extraction accuracy and leak test."""

from __future__ import annotations

import re

from .vault import Vault


def extraction_metrics(db, vault: Vault, truth: dict[str, list[str]]) -> dict:
    id_map = {r["visit_token"]: r["visit_id"]
              for r in vault.db.execute("SELECT visit_token, visit_id FROM visits")}
    predicted = {(id_map[r["visit_token"]], r["preferred"])
                 for r in db.execute("SELECT visit_token, preferred FROM mentions")}
    actual = {(vid, pt) for vid, pts in truth.items() for pt in pts}
    tp = len(predicted & actual)
    precision = tp / len(predicted) if predicted else 1.0
    recall = tp / len(actual) if actual else 1.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {"true_events": len(actual), "extracted": len(predicted), "true_positives": tp,
            "precision": round(precision, 3), "recall": round(recall, 3), "f1": round(f1, 3)}


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def leak_scan(db, vault: Vault) -> dict:
    """Search every column of the analytics store for every identifier held in
    the vault (names, phones, emails, addresses, microchips, clinic names, vet
    names, local IDs). Matching is on normalised word n-grams, so formatting
    changes ("(541) 555-1234" vs "541 555 1234") are still caught.
    Must return zero leaks."""
    idents = {_norm(v): v for v in vault.all_identifier_strings() if _norm(v)}
    max_n = max(len(k.split()) for k in idents)
    leaks: list[dict] = []
    checked = 0
    tables = [r["name"] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table' "
                                            "AND name NOT LIKE 'sqlite_%'")]
    for t in tables:
        cols = [r["name"] for r in db.execute(f"PRAGMA table_info({t})")]
        for row in db.execute(f"SELECT * FROM {t}"):
            words = _norm(" | ".join(str(row[c]) for c in cols if row[c] is not None)).split()
            checked += 1
            for n in range(1, max_n + 1):
                for i in range(len(words) - n + 1):
                    gram = " ".join(words[i:i + n])
                    if gram in idents:
                        leaks.append({"table": t, "value": idents[gram]})
                        if len(leaks) >= 50:
                            return {"identifiers": len(idents), "rows_checked": checked,
                                    "leaks": leaks}
    return {"identifiers": len(idents), "rows_checked": checked, "leaks": leaks}
