"""Export the demo as a static site (for GitHub Pages).

Every API response the UI needs is precomputed into JSON files, and the same
index.html / app.js / styles.css are copied alongside. In static mode the UI
reads those files instead of calling the server, and a vet's review actions are
kept in the visitor's browser only.

    python -m onehealth build
    python -m onehealth export-static site/app
"""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

from fastapi.testclient import TestClient

STATIC = Path(__file__).parent / "static"


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


CHART_SHARDS = 8   # keep in step with the patients route in static/app.js


def export(out_dir: Path) -> dict:
    from . import api, review
    from .vocab import PRODUCTS

    api._db.cache_clear(); api._vault.cache_clear(); api._quality.cache_clear()
    api._owner_index.cache_clear()
    c = TestClient(api.app)
    get = lambda path, **params: c.get(path, params=params).raise_for_status().json()  # noqa: E731

    if out_dir.exists():
        shutil.rmtree(out_dir)
    data = out_dir / "data"
    (data / "queue").mkdir(parents=True)
    (data / "cases").mkdir()
    (data / "lots").mkdir()

    def write(rel: str, obj) -> None:
        (data / rel).parent.mkdir(parents=True, exist_ok=True)
        (data / rel).write_text(json.dumps(obj, separators=(",", ":")))

    write("overview.json", get("/api/overview"))
    write("examples.json", get("/api/pipeline/examples", n=3))
    clinics = get("/api/clinics")
    write("clinics.json", clinics)
    write("outcomes.json", list(review.OUTCOMES))
    write("reasons.json", get("/api/review/reasons"))
    write("feedback.json", get("/api/feedback"))
    n_cases = 0
    for cl in clinics:
        queue = get(f"/api/clinics/{cl['clinic_id']}/queue")
        for case in queue:
            case["report"] = get(f"/api/cases/{case['case_id']}/report")
        n_cases += len(queue)
        write(f"queue/{cl['clinic_id']}.json", queue)
        # patient and client search: the directory, and charts in a few files per clinic
        cid = cl["clinic_id"]
        pats = get(f"/api/clinics/{cid}/patients")
        write(f"patients/{cid}.json", pats)
        shards: dict[int, dict] = {}
        for pt in pats:
            shards.setdefault(sum(map(ord, pt["id"])) % CHART_SHARDS, {})[pt["id"]] = get(f"/api/clinics/{cid}/patients/{pt['id']}")
        for k, v in shards.items():
            write(f"chart/{cid}/{k}.json", v)
    write("signals.json", get("/api/sponsor/signals"))
    write("owner.json", get("/api/owner/index"))
    write("owner_app.json", {"clinics": get("/api/app/clinics"), "samples": get("/api/app/samples"),
                             **get("/api/app/vocab")})
    for p in PRODUCTS:
        write(f"cases/{_slug(p.name)}.json", get("/api/sponsor/cases", product=p.name))
        write(f"lots/{_slug(p.name)}.json", get("/api/sponsor/lots", product=p.name))

    shutil.copytree(STATIC, out_dir / "static", ignore=shutil.ignore_patterns("index.html"))
    html = (STATIC / "index.html").read_text()
    html = html.replace("<body>", '<body data-static-base="data/">', 1)
    (out_dir / "index.html").write_text(html)
    size = sum(f.stat().st_size for f in out_dir.rglob("*") if f.is_file())
    return {"out": str(out_dir), "clinic_cases": n_cases, "bytes": size}
