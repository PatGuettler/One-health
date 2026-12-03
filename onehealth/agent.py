"""The clinic-side agent: pull what changed, process it locally, send reports.

One small process at the clinic (or on a box we ship). Each run:

    1. checks it is inside the clinic's allowed hours and lowers its own priority
    2. pulls only new or changed records from each connector, gently
    3. strips identities and finds side effects, locally (pipeline.ingest)
    4. sends vet-confirmed reports from the outbox (submit.send_pending)

Identities, raw notes and real dates stay in the local vault. What leaves is
de-identified analytics data and the confirmed reports.

Config (JSON)::

    {
      "data_dir": "/var/lib/onehealth",
      "politeness": {"max_per_minute": 60, "page_size": 100, "window": [20, 6]},
      "connectors": [
        {"type": "export_folder", "path": "/exports/pims"},
        {"type": "rest", "base_url": "https://api.pims.example/v1", "auth_env": "PIMS_TOKEN",
         "tables": {"visits": {"path": "/visits", "items": "data", "next": "next",
                               "updated_param": "updated_since", "map": {"note": "soap"}}}}
      ],
      "send_to": [
        {"type": "folder", "name": "fda-esg", "path": "/esg/outbound"},
        {"type": "http", "name": "maker", "url": "https://safety.maker.example/intake",
         "auth_env": "MAKER_TOKEN"}
      ]
    }
"""

from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path

from . import pipeline, store, submit
from .connectors import (Connector, ExportFolderConnector, Politeness, RestConnector, State,
                         merge)
from .vault import Vault


def make_connectors(cfg: dict, p: Politeness) -> list[Connector]:
    out: list[Connector] = []
    for i, c in enumerate(cfg.get("connectors", [])):
        name = c.get("name", f"{c['type']}-{i}")
        if c["type"] == "export_folder":
            out.append(ExportFolderConnector(Path(c["path"]), c.get("map"), name=name))
        elif c["type"] == "rest":
            out.append(RestConnector(c["base_url"], c["tables"], p, auth_env=c.get("auth_env"),
                                     name=name))
        else:
            raise ValueError(f"unknown connector type {c['type']!r}")
    return out


def make_sinks(cfg: dict) -> list:
    out = []
    for i, s in enumerate(cfg.get("send_to", [])):
        name = s.get("name", f"{s['type']}-{i}")
        if s["type"] == "folder":
            out.append(submit.FolderSink(Path(s["path"]), name=name))
        elif s["type"] == "http":
            out.append(submit.HttpSink(s["url"], name=name, auth_env=s.get("auth_env")))
        else:
            raise ValueError(f"unknown destination type {s['type']!r}")
    return out


def run_once(cfg: dict, now: datetime | None = None, connectors: list[Connector] | None = None,
             sinks: list | None = None, lower_priority: bool = True) -> dict:
    p = Politeness(**{k: (tuple(v) if k == "window" and v else v)
                      for k, v in cfg.get("politeness", {}).items()})
    if not p.in_window(now):
        return {"skipped": "outside the clinic's allowed hours"}
    if lower_priority and hasattr(os, "nice"):
        try:
            os.nice(p.nice)
        except OSError:
            pass
    data_dir = Path(cfg["data_dir"])
    data_dir.mkdir(parents=True, exist_ok=True)
    state = State.load(data_dir / "agent_state.json")
    vault = Vault(data_dir / "vault.db")
    db = store.connect(data_dir / "analytics.db")

    batch = merge([c.pull(state) for c in (connectors if connectors is not None
                                           else make_connectors(cfg, p))])
    stats: dict = {"pulled": {t: len(getattr(batch, t)) for t in
                              ("clinics", "owners", "patients", "visits", "administrations")}}
    if any(stats["pulled"].values()):
        stats.update(pipeline.ingest(batch, vault, db))
        stats["cases"] = pipeline.build_cases(db)
        vault.audit("agent", "ingest_batch", stats["pulled"])
    state.save()                       # only after the batch is safely stored
    stats["reports"] = submit.send_pending(vault, sinks if sinks is not None else make_sinks(cfg))
    return stats


def load_config(path: Path) -> dict:
    return json.loads(Path(path).read_text())
