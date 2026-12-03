"""Download every FDA animal & veterinary adverse-event report (openFDA bulk
files) and reduce each report to the few fields the lookup needs.

    python scripts/fetch_fda_bulk.py        # -> .fda-bulk/reports.jsonl.gz

Downloads are cached in .fda-bulk/zips (about 225 MB); re-runs only fetch new
partitions. Output: one compact JSON object per report.
"""

from __future__ import annotations

import concurrent.futures as cf
import gzip
import io
import json
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BULK = ROOT / ".fda-bulk"
ZIPS = BULK / "zips"
OUT = BULK / "reports.jsonl.gz"
INDEX = "https://api.fda.gov/download.json"


def _get(url: str) -> bytes:
    for attempt in range(4):
        try:
            with urllib.request.urlopen(url, timeout=300) as r:
                return r.read()
        except Exception:  # noqa: BLE001 - retry any network error
            if attempt == 3:
                raise
    raise RuntimeError(url)


def download() -> tuple[list[Path], dict]:
    meta = json.loads(_get(INDEX))["results"]["animalandveterinary"]["event"]
    ZIPS.mkdir(parents=True, exist_ok=True)

    def one(p):
        name = p["file"].split("/event/")[1].replace("/", "_")
        dest = ZIPS / name
        if not dest.exists() or dest.stat().st_size == 0:
            dest.write_bytes(_get(p["file"]))
        return dest

    with cf.ThreadPoolExecutor(8) as ex:
        files = list(ex.map(one, meta["partitions"]))
    return files, {"export_date": meta["export_date"], "total_records": meta["total_records"]}


def first(v):
    """A few reports repeat scalar fields as lists; keep the first value."""
    while isinstance(v, list):
        v = v[0] if v else None
    return v


def compact(r: dict) -> dict:
    a = r.get("animal") or {}
    breed = a.get("breed") or {}
    comps = breed.get("breed_component") or []
    if isinstance(comps, str):
        comps = [comps]
    age = a.get("age") or {}
    drugs = []
    for d in r.get("drug") or []:
        ings = [i.get("name") for i in (d.get("active_ingredients") or []) if i.get("name")]
        drugs.append({"b": first(d.get("brand_name")), "i": [first(i) for i in ings], "r": first(d.get("route"))})
    return {
        "s": first(a.get("species")), "br": [first(c) for c in comps], "x": first(breed.get("is_crossbred")),
        "sex": first(a.get("gender")), "age": first(age.get("min")), "au": first(age.get("unit")),
        "d": drugs,
        "rx": [first(x.get("veddra_term_name")) for x in (r.get("reaction") or []) if x.get("veddra_term_name")],
        "o": [first(o.get("medical_status")) for o in (r.get("outcome") or []) if o.get("medical_status")],
        "ser": first(r.get("serious_ae")), "date": (first(r.get("original_receive_date")) or "")[:8],
        "rep": first(r.get("primary_reporter")), "n": first(r.get("number_of_animals_affected")),
    }


def main() -> int:
    files, meta = download()
    n = 0
    with gzip.open(OUT, "wt") as out:
        for f in sorted(files):
            with zipfile.ZipFile(f) as z:
                for name in z.namelist():
                    data = json.load(io.TextIOWrapper(z.open(name), encoding="utf-8"))
                    for r in data.get("results", []):
                        out.write(json.dumps(compact(r), separators=(",", ":")) + "\n")
                        n += 1
    (BULK / "meta.json").write_text(json.dumps({**meta, "reports": n}))
    print(f"{n} reports -> {OUT}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
