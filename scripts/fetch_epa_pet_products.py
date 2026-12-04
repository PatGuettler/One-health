"""Fetch EPA product records for every active pesticide registered for use on pets.

Inputs are EPA's PPIS bulk files (prodsite.txt, product.txt; fixed width), from
https://www.epa.gov/pesticide-labels/pesticide-product-information-system-ppis.
For each active product with a cat, dog or ferret use site, this asks EPA's public
PPLS API for the product record and appends it to a JSON-lines file. It resumes
where it stopped if run again.

    python3 scripts/fetch_epa_pet_products.py PPIS_DIR OUT.jsonl
"""

import json
import pathlib
import sys
import time
import urllib.request

PET_SITES = {"54001": "cat", "54002": "cat", "54003": "dog", "54004": "dog",
             "54007": "dog", "54009": "ferret"}
API = "https://ordspub.epa.gov/ords/pesticides/cswu/ppls/{}"


def pet_products(ppis: pathlib.Path) -> dict[str, set[str]]:
    species: dict[str, set[str]] = {}
    for line in open(ppis / "prodsite.txt", encoding="latin-1"):
        if line[11:16] in PET_SITES:
            species.setdefault(line[:11], set()).add(PET_SITES[line[11:16]])
    active = {line[:11] for line in open(ppis / "product.txt", encoding="latin-1")
              if line[22:30] == "00000000"}   # no cancellation date
    return {r: s for r, s in species.items() if r in active}


def fetch(reg: str):
    for attempt in range(4):
        try:
            with urllib.request.urlopen(API.format(reg), timeout=40) as h:
                return json.load(h)
        except Exception:
            time.sleep(2 ** attempt)
    return None


def main(ppis: str, out_path: str) -> None:
    out = pathlib.Path(out_path)
    done = {json.loads(l)["_reg"] for l in out.open()} if out.exists() else set()
    products = pet_products(pathlib.Path(ppis))
    with out.open("a") as f:
        for raw, species in sorted(products.items()):
            reg = f"{int(raw[:6])}-{int(raw[6:])}"
            if reg in done:
                continue
            d = fetch(reg)
            if d and d.get("items"):
                item = d["items"][0]
                item["_reg"], item["_species"] = reg, sorted(species)
                f.write(json.dumps(item) + "\n")
                f.flush()
            time.sleep(0.25)   # be gentle with a public service
    print(f"{len(products)} pet products; records in {out}")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(*sys.argv[1:])
