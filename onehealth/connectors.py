"""Hooks that read a clinic's practice software without slowing it down.

They read every area we're given access to, not just notes: patients and
owners, visit notes, every dose, prescription, dispense and vaccine, lab
results, weights and vitals, diagnoses, and documents (referrals, discharge
summaries, imaging and lab reports, callback notes).

Every connector is read-only and incremental. It fetches only what changed
since the last run, in small pages, at a capped and self-adjusting rate, and
only inside the clinic's allowed hours. It hands back a ``Dataset`` batch for
``pipeline.ingest``.

    ExportFolderConnector  scheduled exports the software already writes (CSV or JSON)
    RestConnector          a vendor API (GET only), mapped to our fields by config

Direct database reads (server-based systems) use the same pattern with a
read-only database user; they go here as another ``Connector``.
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field, fields
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from .records import Diagnosis, Document, LabResult, Vital
from .synth import Administration, Clinic, Dataset, Owner, Patient, Visit

# Every area of the record we read. Administrations cover every dose,
# prescription, dispense and vaccine line (with lot numbers from invoices).
TABLES: dict[str, type] = {"clinics": Clinic, "owners": Owner, "patients": Patient,
                           "visits": Visit, "administrations": Administration,
                           "labs": LabResult, "vitals": Vital, "diagnoses": Diagnosis,
                           "documents": Document}
# Load order matters inside one batch: everything else needs its patient and clinic.
ORDER = tuple(TABLES)


# ---- politeness -------------------------------------------------------------

@dataclass
class Politeness:
    """How gently we read. Defaults suit a small clinic on a busy day."""
    max_per_minute: int = 60        # requests per minute ceiling
    page_size: int = 100            # records per request
    slow_seconds: float = 2.0       # a response slower than this halves our rate
    window: tuple[int, int] | None = None  # local hours allowed, e.g. (20, 6) = 8pm-6am
    nice: int = 10                  # OS priority drop for the agent process

    def in_window(self, now: datetime | None = None) -> bool:
        if self.window is None:
            return True
        h = (now or datetime.now()).hour
        start, end = self.window
        return start <= h < end if start < end else (h >= start or h < end)


class Throttle:
    """Spaces requests evenly and backs off when the server is slow or busy."""

    def __init__(self, p: Politeness, clock: Callable[[], float] = time.monotonic,
                 sleep: Callable[[float], None] = time.sleep):
        self.p, self.clock, self.sleep = p, clock, sleep
        self.rate = float(p.max_per_minute)
        self.next_at = 0.0
        self.waited = 0.0

    def wait(self) -> None:
        now = self.clock()
        if now < self.next_at:
            self.waited += self.next_at - now
            self.sleep(self.next_at - now)
            now = self.next_at
        self.next_at = now + 60.0 / self.rate

    def observe(self, seconds: float) -> None:
        if seconds > self.p.slow_seconds:
            self.rate = max(1.0, self.rate / 2)
        else:
            self.rate = min(float(self.p.max_per_minute), self.rate * 1.25)

    def back_off(self, seconds: float) -> None:
        self.rate = max(1.0, self.rate / 2)
        self.next_at = max(self.next_at, self.clock() + seconds)


# ---- state ------------------------------------------------------------------

@dataclass
class State:
    """Cursors and seen files, kept on the clinic side between runs."""
    path: Path
    data: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def load(cls, path: Path) -> "State":
        return cls(path, json.loads(path.read_text()) if path.exists() else {})

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, indent=1, sort_keys=True))
        tmp.replace(self.path)

    def get(self, *keys: str, default: Any = None) -> Any:
        d = self.data
        for k in keys:
            if not isinstance(d, dict) or k not in d:
                return default
            d = d[k]
        return d

    def set(self, value: Any, *keys: str) -> None:
        d = self.data
        for k in keys[:-1]:
            d = d.setdefault(k, {})
        d[keys[-1]] = value


# ---- mapping ----------------------------------------------------------------

def _dig(row: dict, path: str) -> Any:
    v: Any = row
    for part in path.split("."):
        if not isinstance(v, dict):
            return None
        v = v.get(part)
    return v


def to_record(table: str, row: dict, mapping: dict[str, str] | None = None) -> Any:
    """Map one source row onto our record type. ``mapping`` is ours -> theirs
    (dotted paths allowed); unmapped fields use the same name."""
    cls, mapping = TABLES[table], mapping or {}
    out = {}
    for f in fields(cls):
        v = _dig(row, mapping.get(f.name, f.name))
        if f.name == "vets" and isinstance(v, str):
            v = [x.strip() for x in v.split(";") if x.strip()]
        if f.name == "microchip" and v in ("", None):
            v = None
        if v is None and f.name != "microchip":
            v = f.default if isinstance(f.default, str) else ""
        out[f.name] = v if isinstance(v, (list, type(None))) else str(v)
    return cls(**out)


def empty() -> Dataset:
    return Dataset([], [], [], [], [], {})


class Connector:
    name = "connector"

    def pull(self, state: State) -> Dataset:  # pragma: no cover - interface
        raise NotImplementedError


# ---- scheduled exports ------------------------------------------------------

class ExportFolderConnector(Connector):
    """Reads the exports the practice software already writes on a schedule.

    Files are named for the table, optionally with a suffix
    (``visits.csv``, ``visits_2026-12-01.json``). Each file is read once,
    tracked by a content fingerprint, and never modified or moved.
    """

    def __init__(self, folder: Path, mapping: dict[str, dict[str, str]] | None = None,
                 name: str = "export-folder"):
        self.folder, self.mapping, self.name = Path(folder), mapping or {}, name

    @staticmethod
    def _rows(path: Path) -> list[dict]:
        if path.suffix.lower() == ".csv":
            with path.open(newline="", encoding="utf-8-sig") as f:
                return list(csv.DictReader(f))
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else data.get("items", [])

    def pull(self, state: State) -> Dataset:
        ds, seen = empty(), state.get(self.name, "seen", default={})
        for table in ORDER:
            for path in sorted(self.folder.glob(f"{table}*")):
                if path.suffix.lower() not in (".csv", ".json") or not path.is_file():
                    continue
                digest = hashlib.sha256(path.read_bytes()).hexdigest()
                if seen.get(path.name) == digest:
                    continue
                rows = [to_record(table, r, self.mapping.get(table)) for r in self._rows(path)]
                getattr(ds, table).extend(rows)
                seen[path.name] = digest
        state.set(seen, self.name, "seen")
        return ds


# ---- vendor API -------------------------------------------------------------

class RestConnector(Connector):
    """Reads a practice-software API with GET requests only.

    Config per table::

        {"path": "/v1/visits", "items": "data", "next": "meta.next_cursor",
         "cursor_param": "cursor", "updated_param": "updated_since",
         "updated_field": "updated_at", "map": {"visit_id": "id", "note": "soap.text"}}

    The newest ``updated_field`` seen becomes the next run's ``updated_param``,
    so each run fetches only what changed.
    """

    def __init__(self, base_url: str, tables: dict[str, dict], politeness: Politeness | None = None,
                 auth_env: str | None = None, auth_header: str = "Authorization",
                 auth_prefix: str = "Bearer ", name: str = "rest", throttle: Throttle | None = None,
                 opener: Callable[..., Any] = urllib.request.urlopen, max_retries: int = 5):
        self.base = base_url.rstrip("/")
        self.tables, self.name = tables, name
        self.p = politeness or Politeness()
        self.throttle = throttle or Throttle(self.p)
        self.auth = (auth_header, auth_prefix + os.environ[auth_env]) if auth_env else None
        self.open, self.max_retries = opener, max_retries
        self.requests = 0

    def _get(self, url: str) -> dict:
        for attempt in range(self.max_retries + 1):
            self.throttle.wait()
            req = urllib.request.Request(url, method="GET", headers={"Accept": "application/json"})
            if self.auth:
                req.add_header(*self.auth)
            t0 = time.monotonic()
            try:
                self.requests += 1
                with self.open(req, timeout=60) as r:
                    body = r.read()
                self.throttle.observe(time.monotonic() - t0)
                return json.loads(body)
            except urllib.error.HTTPError as e:
                if e.code in (429, 502, 503, 504) and attempt < self.max_retries:
                    retry = e.headers.get("Retry-After") if e.headers else None
                    self.throttle.back_off(float(retry) if retry and retry.isdigit()
                                           else min(300.0, 5.0 * 2 ** attempt))
                    continue
                raise
            except (urllib.error.URLError, TimeoutError):
                if attempt < self.max_retries:
                    self.throttle.back_off(min(300.0, 5.0 * 2 ** attempt))
                    continue
                raise
        raise RuntimeError("unreachable")

    def pull(self, state: State) -> Dataset:
        ds = empty()
        for table in ORDER:
            cfg = self.tables.get(table)
            if not cfg:
                continue
            since = state.get(self.name, "cursor", table)
            newest = since
            params = {"limit": str(self.p.page_size)}
            if since and cfg.get("updated_param"):
                params[cfg["updated_param"]] = since
            page_cursor = None
            while True:
                q = dict(params)
                if page_cursor:
                    q[cfg.get("cursor_param", "cursor")] = page_cursor
                data = self._get(f"{self.base}{cfg['path']}?{urllib.parse.urlencode(q)}")
                items = _dig(data, cfg["items"]) if cfg.get("items") else data
                for row in items or []:
                    getattr(ds, table).append(to_record(table, row, cfg.get("map")))
                    u = _dig(row, cfg.get("updated_field", "updated_at"))
                    if u and (newest is None or str(u) > str(newest)):
                        newest = str(u)
                page_cursor = _dig(data, cfg["next"]) if cfg.get("next") and isinstance(data, dict) else None
                if not page_cursor or not items:
                    break
            if newest:
                state.set(newest, self.name, "cursor", table)
        return ds


def merge(batches: list[Dataset]) -> Dataset:
    out = empty()
    for b in batches:
        for t in ORDER:
            getattr(out, t).extend(getattr(b, t))
    return out
