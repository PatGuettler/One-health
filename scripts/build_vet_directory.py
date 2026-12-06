"""Build the vet practice directory used by "Ask your vet" (site/ask/vets.json).

Sources (all public):
  * Overture Maps places (CDLA Permissive 2.0): every US place categorised as a
    veterinarian, animal hospital or veterinary care. About five times what OSM has.
  * OpenStreetMap: every place tagged amenity=veterinary in the US, via Overpass.
    Data (c) OpenStreetMap contributors, ODbL; the page credits it.
  * US Census Gazetteer of places: fills in town and state when OSM has none,
    from the nearest place to the practice.

    curl --data-urlencode 'data=[out:json][timeout:500];area["ISO3166-1"="US"][admin_level=2]->.us;nwr[amenity=veterinary](area.us);out center tags;' \\
         https://overpass.kumi.systems/api/interpreter -o us.json
    curl -O https://www2.census.gov/geo/docs/maps-data/data/gazetteer/2023_Gazetteer/2023_Gaz_place_national.zip
    # Overture: read the public Parquet files over HTTPS with DuckDB (httpfs), keep US vets, write JSON lines:
    #   SELECT names.primary AS name, taxonomy.primary AS cat, addresses[1].freeform AS street,
    #          addresses[1].locality AS town, addresses[1].region AS region, addresses[1].postcode AS zip,
    #          phones, emails, websites, confidence, operating_status,
    #          (bbox.ymin+bbox.ymax)/2 AS lat, (bbox.xmin+bbox.xmax)/2 AS lon
    #   FROM read_parquet([https://overturemaps-us-west-2.s3.us-west-2.amazonaws.com/release/<release>/theme=places/type=place/*])
    #   WHERE addresses[1].country = 'US' AND taxonomy.primary IN ('veterinarian', 'animal_hospital', 'veterinary_care')
    python3 scripts/build_vet_directory.py us.json 2023_Gaz_place_national.txt overture_vets.jsonl

Output: vets.json rows [name, town, state, zip, lat, lon]; vets/<n>.json holds [phone, email, website]
for rows n*1000 to n*1000+999 (website only when there is no email).
"""

import json
import math
import pathlib
import re
import sys
from collections import defaultdict

OUT = pathlib.Path(__file__).resolve().parent.parent / "site" / "ask" / "vets.json"
DETAIL = OUT.parent / "vets"
SHARD = 1000
SUFFIX = re.compile(r"\s+(city and borough|consolidated government.*|metropolitan government.*|unified government.*|"
                    r"urban county|city|town|village|borough|CDP|municipality|comunidad|zona urbana|plantation)$", re.I)
STATES = {"alabama": "AL", "alaska": "AK", "arizona": "AZ", "arkansas": "AR", "california": "CA", "colorado": "CO",
          "connecticut": "CT", "delaware": "DE", "florida": "FL", "georgia": "GA", "hawaii": "HI", "idaho": "ID",
          "illinois": "IL", "indiana": "IN", "iowa": "IA", "kansas": "KS", "kentucky": "KY", "louisiana": "LA",
          "maine": "ME", "maryland": "MD", "massachusetts": "MA", "michigan": "MI", "minnesota": "MN",
          "mississippi": "MS", "missouri": "MO", "montana": "MT", "nebraska": "NE", "nevada": "NV",
          "new hampshire": "NH", "new jersey": "NJ", "new mexico": "NM", "new york": "NY", "north carolina": "NC",
          "north dakota": "ND", "ohio": "OH", "oklahoma": "OK", "oregon": "OR", "pennsylvania": "PA",
          "rhode island": "RI", "south carolina": "SC", "south dakota": "SD", "tennessee": "TN", "texas": "TX",
          "utah": "UT", "vermont": "VT", "virginia": "VA", "washington": "WA", "west virginia": "WV",
          "wisconsin": "WI", "wyoming": "WY", "district of columbia": "DC", "puerto rico": "PR"}


def places(path):
    grid = defaultdict(list)
    with open(path, encoding="utf-8") as f:
        next(f)
        for line in f:
            p = line.rstrip("\n").split("\t")
            lat, lon = float(p[10]), float(p[11])
            grid[(int(lat), int(lon))].append((lat, lon, SUFFIX.sub("", p[3].strip()), p[0]))
    return grid


def nearest(grid, lat, lon):
    best, bd = None, 1e9
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            for plat, plon, name, st in grid.get((int(lat) + dy, int(lon) + dx), ()):
                d = (plat - lat) ** 2 + ((plon - lon) * math.cos(math.radians(lat))) ** 2
                if d < bd:
                    best, bd = (name, st), d
    return best if best and bd < 0.25 ** 2 else None   # within roughly 25 km


def state_code(s):
    s = (s or "").strip()
    return s.upper() if len(s) == 2 else STATES.get(s.lower(), "")


def phone(s):
    s = (s or "").split(";")[0].strip()
    d = re.sub(r"\D", "", s)
    if len(d) == 11 and d[0] == "1":
        d = d[1:]
    return f"({d[:3]}) {d[3:6]}-{d[6:]}" if len(d) == 10 else s


def key_name(name):
    n = re.sub(r"[^a-z0-9 ]+", " ", name.lower())
    n = re.sub(r"\b(the|of|and|llc|inc|pc|pllc|dvm|veterinary|vet|animal|pet|hospital|clinic|center|centre)\b", " ", n)
    return " ".join(n.split())


def merge(rows):
    """Same practice listed twice (by both sources, or twice in one): same core name within ~400 m,
    or same phone within ~400 m. Keep the first (best) row and fill its blanks from the others."""
    cell = defaultdict(list)
    out = []
    for r in rows:
        k, ph = key_name(r[0]), r[4]
        gy, gx = int(r[7] * 200), int(r[8] * 200)          # ~500 m cells
        dup = None
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                for o in cell[(gy + dy, gx + dx)]:
                    close = abs(o[7] - r[7]) < 0.004 and abs(o[8] - r[8]) < 0.005
                    if close and ((k and key_name(o[0]) == k) or (ph and o[4] == ph)):
                        dup = o
                        break
                if dup:
                    break
            if dup:
                break
        if dup:
            for i in (1, 2, 3, 4, 5, 6):
                dup[i] = dup[i] or r[i]
        else:
            cell[(gy, gx)].append(r)
            out.append(r)
    return out


def overture(path):
    rows = []
    for line in open(path, encoding="utf-8"):
        x = json.loads(line)
        if not x.get("name") or x.get("operating_status") not in (None, "open") or (x.get("confidence") or 0) < 0.5:
            continue
        web = (x.get("websites") or [""])[0] or ""
        web = re.sub(r"^https?://(www\.)?", "", web).rstrip("/")
        if re.search(r"facebook|instagram|yelp|google|withcherry|vetstoria|petdesk", web):
            web = ""
        rows.append((x.get("confidence") or 0, [x["name"].strip(), (x.get("town") or "").strip(), (x.get("region") or "")[-2:],
                     (x.get("zip") or "")[:5], phone((x.get("phones") or [""])[0]), ((x.get("emails") or [""])[0] or "").strip(),
                     web, round(x["lat"], 4), round(x["lon"], 4)]))
    rows.sort(key=lambda t: -t[0])
    return [r for _, r in rows]


def main(osm, gaz, ovt=None):
    grid = places(gaz)
    rows, seen = [], set()
    for e in json.load(open(osm))["elements"]:
        t = e.get("tags", {})
        name = (t.get("name") or "").strip()
        if not name:
            continue
        lat, lon = (e["lat"], e["lon"]) if "lat" in e else (e["center"]["lat"], e["center"]["lon"])
        town, st = (t.get("addr:city") or "").strip(), state_code(t.get("addr:state"))
        near = nearest(grid, lat, lon)
        if near:
            town, st = town or near[0], st or near[1]
        key = (name.lower(), town.lower(), round(lat, 3), round(lon, 3))
        if key in seen:
            continue
        seen.add(key)
        web = (t.get("website") or t.get("contact:website") or "").strip()
        rows.append([name, town, st, (t.get("addr:postcode") or "")[:5],
                     phone(t.get("phone") or t.get("contact:phone")), (t.get("email") or t.get("contact:email") or "").strip(),
                     re.sub(r"^https?://(www\.)?", "", web).rstrip("/"), round(lat, 4), round(lon, 4)])
    n_osm = len(rows)
    if ovt:
        ov = overture(ovt)
        rows = merge(ov + rows)
        print(f"Overture {len(ov)}, OSM {n_osm}, merged {len(rows)}")
    for r in rows:
        if not r[1] or not r[2]:
            near = nearest(grid, r[7], r[8])
            if near:
                r[1], r[2] = r[1] or near[0], r[2] or near[1]
    rows.sort(key=lambda r: (r[0].lower(), r[2], r[1]))
    # search index (what the page filters as you type) and, in shards of 1,000, the contact details
    # it fetches once someone picks a practice
    OUT.write_text(json.dumps({"source": "Overture Maps Foundation (CDLA Permissive 2.0); OpenStreetMap contributors (ODbL); "
                                         "towns from US Census Gazetteer", "shard": SHARD,
                               "rows": [[r[0], r[1], r[2], r[3], round(r[7], 3), round(r[8], 3)] for r in rows]},
                              separators=(",", ":")))
    DETAIL.mkdir(exist_ok=True)
    for old in DETAIL.glob("*.json"):
        old.unlink()
    for i in range(0, len(rows), SHARD):
        (DETAIL / f"{i // SHARD}.json").write_text(json.dumps([[r[4], r[5], "" if r[5] else r[6]] for r in rows[i:i + SHARD]],
                                                             separators=(",", ":")))
    print(f"{len(rows)} practices, {sum(bool(r[1]) for r in rows)} with a town, "
          f"{sum(bool(r[4]) for r in rows)} with a phone -> {OUT} ({OUT.stat().st_size // 1024} KB) + {DETAIL}/")


if __name__ == "__main__":
    if len(sys.argv) not in (3, 4):
        sys.exit(__doc__)
    main(*sys.argv[1:])
