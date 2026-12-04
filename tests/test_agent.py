"""Clinic-side hooks: incremental pulls, gentle reads, local processing, reports out."""

import csv
import json
import threading
from dataclasses import asdict
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from onehealth import agent, evaluate, pipeline, store, submit, synth
from onehealth.connectors import (ExportFolderConnector, Politeness, RestConnector, State,
                                  Throttle)
from onehealth.review import review_case
from onehealth.vault import Vault


@pytest.fixture(scope="module")
def small():
    return synth.generate(seed=3, n_patients=300)


def _csv(path: Path, rows: list[dict]) -> None:
    rows = [{k: (";".join(v) if isinstance(v, list) else ("" if v is None else v))
             for k, v in r.items()} for r in rows]
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def _write_export(folder: Path, ds, visits, suffix: str, other_areas: bool = False) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    ids = {v.visit_id for v in visits}
    tables = {"clinics": ds.clinics, "owners": ds.owners, "patients": ds.patients,
              "visits": visits,
              "administrations": [a for a in ds.administrations if a.visit_id in ids]}
    if other_areas:
        tables.update(labs=ds.labs, vitals=ds.vitals, diagnoses=ds.diagnoses, documents=ds.documents)
    for name, rows in tables.items():
        _csv(folder / f"{name}{suffix}.csv", [asdict(r) for r in rows])


def test_export_folder_in_two_batches_matches_one_full_load(small, tmp_path):
    full = pipeline.run(small, tmp_path / "full")
    half = len(small.visits) // 2
    exports = tmp_path / "exports"
    cfg = {"data_dir": str(tmp_path / "agent"),
           "connectors": [{"type": "export_folder", "path": str(exports)}]}

    _write_export(exports, small, small.visits[:half], "_day1")
    r1 = agent.run_once(cfg, sinks=[], lower_priority=False)
    _write_export(exports, small, small.visits[half:], "_day2", other_areas=True)
    r2 = agent.run_once(cfg, sinks=[], lower_priority=False)
    r3 = agent.run_once(cfg, sinks=[], lower_priority=False)

    assert r1["pulled"]["visits"] == half
    assert r2["pulled"]["visits"] == len(small.visits) - half   # day-1 files not re-read
    assert r3["pulled"]["visits"] == 0 and "cases" not in r3     # nothing new: no work
    assert r2["cases"] == full["cases"]
    db = store.connect(tmp_path / "agent" / "analytics.db")
    assert evaluate.leak_scan(db, Vault(tmp_path / "agent" / "vault.db"))["leaks"] == []


def test_agent_waits_outside_clinic_hours(tmp_path):
    cfg = {"data_dir": str(tmp_path), "politeness": {"window": [20, 6]}}
    assert "skipped" in agent.run_once(cfg, now=datetime(2026, 12, 3, 14), sinks=[],
                                       lower_priority=False)
    assert Politeness(window=(20, 6)).in_window(datetime(2026, 12, 3, 23))
    assert Politeness(window=(20, 6)).in_window(datetime(2026, 12, 3, 5))


def test_throttle_spaces_requests_and_slows_down_for_a_slow_server():
    t, slept = [0.0], []
    th = Throttle(Politeness(max_per_minute=60, slow_seconds=2.0), clock=lambda: t[0],
                  sleep=lambda s: (slept.append(s), t.__setitem__(0, t[0] + s)))
    for _ in range(5):
        th.wait()
    assert sum(slept) == pytest.approx(4.0)      # 60/min = one per second
    th.observe(5.0)                                # slow response
    assert th.rate == 30
    th.back_off(10)                                # 429 with Retry-After: 10
    assert th.rate == 15 and th.next_at >= t[0] + 10


class FakePims(BaseHTTPRequestHandler):
    """A practice-software API: paginated, filters by updated_since, and
    answers 'busy' once to check we back off."""
    rows: list[dict] = []
    calls: list[str] = []
    busy_once = True

    def do_GET(self):  # noqa: N802
        FakePims.calls.append(self.command + " " + self.path)
        if FakePims.busy_once:
            FakePims.busy_once = False
            self.send_response(429)
            self.send_header("Retry-After", "0")
            self.end_headers()
            return
        from urllib.parse import parse_qs, urlparse
        q = parse_qs(urlparse(self.path).query)
        since = q.get("updated_since", [""])[0]
        start = int(q.get("cursor", ["0"])[0])
        limit = int(q["limit"][0])
        rows = [r for r in FakePims.rows if r["updated_at"] > since]
        page = rows[start:start + limit]
        nxt = str(start + limit) if start + limit < len(rows) else None
        body = json.dumps({"data": page, "next": nxt}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):  # noqa: N802 - a connector must never write
        FakePims.calls.append("POST " + self.path)
        self.send_response(405)
        self.end_headers()

    def log_message(self, *a):
        pass


def test_rest_connector_is_incremental_paged_get_only_and_backs_off(small, tmp_path):
    FakePims.rows = [{"id": v.visit_id, "clinic": v.clinic_id, "patient": v.local_patient_id,
                      "date": v.visit_date, "vet": v.vet, "soap": {"text": v.note},
                      "updated_at": f"2026-12-01T00:00:{i % 60:02d}.{i:06d}"}
                     for i, v in enumerate(small.visits[:25])]
    srv = HTTPServer(("127.0.0.1", 0), FakePims)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        tables = {"visits": {"path": "/visits", "items": "data", "next": "next",
                             "updated_param": "updated_since",
                             "map": {"visit_id": "id", "clinic_id": "clinic",
                                     "local_patient_id": "patient", "visit_date": "date",
                                     "note": "soap.text"}}}
        con = RestConnector(f"http://127.0.0.1:{srv.server_port}", tables,
                            Politeness(max_per_minute=6000, page_size=10))
        state = State(tmp_path / "s.json")
        ds = con.pull(state)
        assert [v.visit_id for v in ds.visits] == [v.visit_id for v in small.visits[:25]]
        assert ds.visits[0].note == small.visits[0].note
        assert con.throttle.rate < 6000                     # slowed after the 429
        assert all(c.startswith("GET ") for c in FakePims.calls)
        n = len(FakePims.calls)
        assert con.pull(state).visits == []                 # nothing changed since last time
        assert "updated_since=" in FakePims.calls[n]
    finally:
        srv.shutdown()


def test_confirmed_case_reaches_each_destination_once_with_no_owner_identity(small, tmp_path):
    pipeline.run(small, tmp_path)
    db, vault = store.connect(tmp_path / "analytics.db"), Vault(tmp_path / "vault.db")
    case = db.execute("SELECT * FROM cases ORDER BY case_id LIMIT 1").fetchone()
    review_case(db, vault, case["case_id"], "confirmed", "Recovered", actor="vet")
    # report covers every pair the vet confirmed for this animal and day

    class Flaky:
        name, fails, got = "maker", 1, []

        def send(self, key, payload):
            if Flaky.fails:
                Flaky.fails -= 1
                raise ConnectionError("maker API down")
            Flaky.got.append(key)

    folder = submit.FolderSink(tmp_path / "esg-outbound", name="fda-esg")
    now = datetime(2026, 12, 3, 22, tzinfo=timezone.utc)
    r1 = submit.send_pending(vault, [folder, Flaky()], now=now)
    assert r1 == {"sent": 1, "failed": 1}
    assert submit.send_pending(vault, [folder, Flaky()], now=now) == {"sent": 0, "failed": 0}
    later = datetime(2026, 12, 3, 23, tzinfo=timezone.utc)
    assert submit.send_pending(vault, [folder, Flaky()], now=later) == {"sent": 1, "failed": 0}
    assert submit.send_pending(vault, [folder, Flaky()], now=later) == {"sent": 0, "failed": 0}

    files = list((tmp_path / "esg-outbound").glob("*.json"))
    assert len(files) == 1 and len(Flaky.got) == 1
    payload = json.loads(files[0].read_text())
    assert [e["term"] for e in payload["events"]] == [case["preferred"]]
    assert payload["events"][0]["outcome"] == "Recovered/Normal"
    assert payload["assessments"] == [{"product": case["product"], "lot": case["lot"],
                                       "event": case["preferred"], "assessment": "Related (attending veterinarian)"}]
    # real (unshifted) date, worked out on the clinic side
    real = vault.visit(case["visit_token"])["visit_date"]
    assert payload["events"][0]["seen"] == real
    text = files[0].read_text()
    v = vault.visit(case["visit_token"])
    p = vault.patient_at_clinic(v["clinic_id"], v["local_patient_id"])
    o = vault.db.execute("SELECT * FROM owners WHERE owner_id=?", (p["owner_id"],)).fetchone()
    for ident in (p["name"], o["first"], o["last"], o["phone"], o["email"], o["address"]):
        assert ident not in text, ident


def test_dismissing_withdraws_an_unsent_report(small, tmp_path):
    pipeline.run(small, tmp_path)
    db, vault = store.connect(tmp_path / "analytics.db"), Vault(tmp_path / "vault.db")
    cid = db.execute("SELECT case_id FROM cases LIMIT 1").fetchone()[0]
    review_case(db, vault, cid, "confirmed", None)
    review_case(db, vault, cid, "dismissed", None, reason="other_cause")
    sink = submit.FolderSink(tmp_path / "out")
    assert submit.send_pending(vault, [sink]) == {"sent": 0, "failed": 0}
    assert not (tmp_path / "out").exists()


def test_reviews_survive_new_batches(small, tmp_path):
    pipeline.run(small, tmp_path)
    db, vault = store.connect(tmp_path / "analytics.db"), Vault(tmp_path / "vault.db")
    c = db.execute("SELECT * FROM cases LIMIT 1").fetchone()
    review_case(db, vault, c["case_id"], "dismissed", None, reason="not_happened")
    pipeline.ingest(synth.Dataset([], [], [], small.visits[:5], [], {}), vault, db)
    pipeline.build_cases(db)
    row = db.execute("SELECT status FROM cases WHERE visit_token=? AND product=? AND preferred=?",
                     (c["visit_token"], c["product"], c["preferred"])).fetchone()
    assert row["status"] == "dismissed"
