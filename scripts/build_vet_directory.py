"""Build the vet practice directory used by "Ask your vet" (site/ask/vets.json).

Sources (both public):
  * OpenStreetMap: every place tagged amenity=veterinary in the US, via Overpass.
    Data (c) OpenStreetMap contributors, ODbL; the page credits it.
  * US Census Gazetteer of places: fills in town and state when OSM has none,
    from the nearest place to the practice.

    curl --data-urlencode 'data=[out:json][timeout:500];area["ISO3166-1"="US"][admin_level=2]->.us;nwr[amenity=veterinary](area.us);out center tags;' \\
         https://overpass.kumi.systems/api/interpreter -o us.json
    curl -O https://www2.census.gov/geo/docs/maps-data/data/gazetteer/2023_Gazetteer/2023_Gaz_place_national.zip
    python3 scripts/build_vet_directory.py us.json 2023_Gaz_place_national.txt

Output rows: [name, town, state, zip, phone, email, website, lat, lon].
"""

import json
import math
import pathlib
import re
import sys
from collections import defaultdict

OUT = pathlib.Path(__file__).resolve().parent.parent / "site" / "ask" / "vets.json"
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


def main(osm, gaz):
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
                     web, round(lat, 4), round(lon, 4)])
    rows.sort(key=lambda r: (r[0].lower(), r[2], r[1]))
    OUT.write_text(json.dumps({"source": "OpenStreetMap contributors (ODbL); towns from US Census Gazetteer",
                               "rows": rows}, separators=(",", ":")))
    print(f"{len(rows)} practices, {sum(bool(r[1]) for r in rows)} with a town, "
          f"{sum(bool(r[4]) for r in rows)} with a phone -> {OUT} ({OUT.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(*sys.argv[1:])
