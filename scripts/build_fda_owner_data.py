"""Build the public pet-owner lookup data from real FDA reports (openFDA).

Source: FDA Center for Veterinary Medicine adverse event reports, via the
openFDA animal & veterinary API (public domain). Dogs only.

What it computes (all at the report level, totals only):
* per medicine (by active ingredient, any product containing it):
  share of its reports that mention each owner-level sign, vs the share among
  reports for all other dog medicines (proportional reporting ratio, 95% CI);
* per sign and selected sign pairs: breeds that appear more often than in dog
  reports overall, and medicines that appear more often than usual.

Numbers below MIN_CELL (11) are not published. Responses are cached on disk so
re-runs don't spend the API quota (1,000 requests/day without a key; set
OPENFDA_API_KEY to raise it).

    python scripts/build_fda_owner_data.py            # writes site/owners/data/fda.json
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "site" / "owners" / "data" / "fda.json"
CACHE = Path(os.environ.get("FDA_CACHE", ROOT / ".fda-cache"))
BASE = "https://api.fda.gov/animalandveterinary/event.json"
DOG = 'animal.species:"Dog"'
MIN_CELL = 11

# Owner-level signs -> VeDDRA terms used in FDA reports.
SIGNS = [
    ("vomiting", "Vomiting", ["Vomiting", "Emesis", "Emesis (multiple)"],
     ["vomiting", "vomit", "vomited", "throwing up", "threw up", "throws up", "puking", "puke", "sick"]),
    ("diarrhea", "Diarrhea", ["Diarrhoea", "Loose stool", "Bloody diarrhoea"],
     ["diarrhea", "diarrhoea", "loose stool", "loose stools", "runny poop", "runny stool", "the runs"]),
    ("not-eating", "Not eating", ["Anorexia", "Not eating", "Decreased appetite", "Inappetence"],
     ["not eating", "won't eat", "wont eat", "off his food", "off her food", "off food", "no appetite",
      "not hungry", "stopped eating", "refusing food"]),
    ("low-energy", "Low energy", ["Lethargy (see also Central nervous system depression in 'Neurological')",
                                  "Lethargy (see also Central nervous system depression in Neurological)",
                                  "Depression", "Weakness"],
     ["lethargic", "lethargy", "tired", "low energy", "no energy", "sluggish", "sleeping a lot", "weak",
      "depressed", "not himself", "not herself"]),
    ("seizure", "Seizures", ["Seizure NOS", "Convulsion"],
     ["seizure", "seizures", "seizing", "fit", "fits", "convulsing", "convulsions"]),
    ("wobbly", "Wobbly or unsteady", ["Ataxia"],
     ["wobbly", "stumbling", "unsteady", "falling over", "can't walk straight", "off balance", "ataxia"]),
    ("shaking", "Shaking or trembling", ["Shaking", "Trembling", "Tremor", "Muscle tremor"],
     ["shaking", "trembling", "shivering", "tremors", "tremor", "twitching", "shakes"]),
    ("itching", "Itching", ["Pruritus", "Itching"],
     ["itchy", "itching", "scratching", "licking paws", "chewing paws", "licking his paws", "licking her paws"]),
    ("thirst", "Drinking or peeing more", ["Polydipsia", "Polyuria"],
     ["drinking a lot", "drinking more", "very thirsty", "thirsty", "peeing a lot", "urinating a lot",
      "peeing more"]),
    ("panting", "Panting or restless", ["Panting", "Restlessness"],
     ["panting", "restless", "pacing", "can't settle", "cant settle"]),
    ("drooling", "Drooling", ["Hypersalivation", "Drooling"], ["drooling", "drool", "slobbering", "foaming"]),
    ("swelling", "Face swelling or hives", ["Facial swelling (see also 'Skin')", "Hives (see also 'Skin')"],
     ["swollen face", "face swelling", "facial swelling", "swelling", "hives", "bumps", "welts"]),
    ("limping", "Limping", ["Lameness"], ["limping", "limp", "lame", "won't put weight", "favoring a leg"]),
    ("incontinence", "Leaking urine", ["Urinary incontinence"],
     ["leaking urine", "leaking pee", "incontinent", "incontinence", "dribbling urine", "peeing in sleep"]),
    ("died", "Died or was euthanised", ["Death", "Death by euthanasia"],
     ["died", "dead", "death", "passed away", "euthanised", "euthanized", "put down", "put to sleep"]),
]
PAIR_SIGNS = ["vomiting", "diarrhea", "not-eating", "low-energy", "seizure", "wobbly", "shaking", "itching"]

# Medicines by active ingredient; brand names are common examples, not a complete list.
MEDICINES = [
    ("fluralaner", "Fluralaner", ["Bravecto"], "Flea and tick", ["fluralaner"], ["bravecto"]),
    ("afoxolaner", "Afoxolaner", ["NexGard", "NexGard Plus", "NexGard Spectra"], "Flea and tick", ["afoxolaner"], ["nexgard"]),
    ("sarolaner", "Sarolaner", ["Simparica", "Simparica Trio"], "Flea and tick", ["sarolaner"], ["simparica"]),
    ("lotilaner", "Lotilaner", ["Credelio"], "Flea and tick", ["lotilaner"], ["credelio"]),
    ("spinosad", "Spinosad", ["Comfortis", "Trifexis"], "Flea", ["spinosad"], ["comfortis", "trifexis"]),
    ("nitenpyram", "Nitenpyram", ["Capstar"], "Flea", ["nitenpyram"], ["capstar"]),
    ("imidacloprid", "Imidacloprid", ["Advantage", "K9 Advantix", "Seresto"], "Flea and tick", ["imidacloprid"], []),
    ("fipronil", "Fipronil", ["Frontline"], "Flea and tick", ["fipronil"], ["frontline"]),
    ("selamectin", "Selamectin", ["Revolution"], "Parasites", ["selamectin"], []),
    ("ivermectin", "Ivermectin", ["Heartgard", "Heartgard Plus"], "Heartworm", ["ivermectin"], ["heartgard"]),
    ("milbemycin", "Milbemycin", ["Interceptor", "Sentinel", "Trifexis"], "Heartworm", ["milbemycin"], ["interceptor", "sentinel"]),
    ("moxidectin", "Moxidectin", ["ProHeart", "Advantage Multi", "Simparica Trio"], "Heartworm", ["moxidectin"], ["proheart"]),
    ("melarsomine", "Melarsomine", ["Immiticide", "Diroban"], "Heartworm treatment", ["melarsomine"], ["immiticide", "diroban"]),
    ("pyrantel", "Pyrantel", ["Heartgard Plus", "Nemex"], "Worms", ["pyrantel"], []),
    ("praziquantel", "Praziquantel", ["Drontal Plus"], "Tapeworm", ["praziquantel"], ["drontal"]),
    ("fenbendazole", "Fenbendazole", ["Panacur"], "Worms", ["fenbendazole"], ["panacur"]),
    ("carprofen", "Carprofen", ["Rimadyl", "Novox", "Vetprofen"], "Pain and arthritis (NSAID)", ["carprofen"], ["rimadyl"]),
    ("meloxicam", "Meloxicam", ["Metacam"], "Pain and arthritis (NSAID)", ["meloxicam"], ["metacam"]),
    ("deracoxib", "Deracoxib", ["Deramaxx"], "Pain and arthritis (NSAID)", ["deracoxib"], ["deramaxx"]),
    ("firocoxib", "Firocoxib", ["Previcox"], "Pain and arthritis (NSAID)", ["firocoxib"], ["previcox"]),
    ("grapiprant", "Grapiprant", ["Galliprant"], "Arthritis pain", ["grapiprant"], ["galliprant"]),
    ("bedinvetmab", "Bedinvetmab", ["Librela"], "Arthritis pain (monthly injection)", ["bedinvetmab"], ["librela"]),
    ("oclacitinib", "Oclacitinib", ["Apoquel"], "Itch and allergy", ["oclacitinib"], ["apoquel"]),
    ("lokivetmab", "Lokivetmab", ["Cytopoint"], "Itch and allergy (injection)", ["lokivetmab", "il31"], ["cytopoint"]),
    ("cyclosporine", "Ciclosporin", ["Atopica"], "Allergy and immune", ["cyclosporine", "ciclosporin"], ["atopica"]),
    ("prednisone", "Prednisone / prednisolone", [], "Steroid", ["prednisone", "prednisolone"], []),
    ("maropitant", "Maropitant", ["Cerenia"], "Nausea and vomiting", ["maropitant"], ["cerenia"]),
    ("gabapentin", "Gabapentin", [], "Pain and anxiety", ["gabapentin"], []),
    ("tramadol", "Tramadol", [], "Pain", ["tramadol"], []),
    ("trilostane", "Trilostane", ["Vetoryl"], "Cushing's disease", ["trilostane"], ["vetoryl"]),
    ("pimobendan", "Pimobendan", ["Vetmedin"], "Heart disease", ["pimobendan"], ["vetmedin"]),
    ("phenylpropanolamine", "Phenylpropanolamine", ["Proin"], "Urine leaking", ["phenylpropanolamine"], ["proin"]),
    ("psgag", "Polysulfated glycosaminoglycan", ["Adequan"], "Joints (injection)", ["polysulfated"], ["adequan"]),
    ("metronidazole", "Metronidazole", [], "Antibiotic (gut)", ["metronidazole"], []),
    ("doxycycline", "Doxycycline", [], "Antibiotic", ["doxycycline"], []),
    ("enrofloxacin", "Enrofloxacin", ["Baytril"], "Antibiotic", ["enrofloxacin"], ["baytril"]),
    ("phenobarbital", "Phenobarbital", [], "Seizure control", ["phenobarbital"], []),
    ("insulin", "Insulin", ["Vetsulin", "ProZinc"], "Diabetes", ["insulin"], ["vetsulin", "prozinc"]),
    ("rabies-vaccine", "Rabies vaccine", [], "Vaccine", ["rabies"], []),
]

BREED_NAMES = {
    "Retriever - Labrador": "Labrador Retriever", "Retriever - Golden": "Golden Retriever",
    "Shepherd Dog - German": "German Shepherd", "Terrier - Yorkshire": "Yorkshire Terrier",
    "Boxer (German Boxer)": "Boxer", "Dachshund (unspecified)": "Dachshund",
    "Shepherd Dog - Australian": "Australian Shepherd", "Terrier (unspecified)": "Terrier (type not given)",
    "Terrier - Jack Russell": "Jack Russell Terrier", "Collie - Border": "Border Collie",
    "Spitz - German Pomeranian": "Pomeranian", "Spaniel - Cocker American": "American Cocker Spaniel",
    "Terrier - Bull - American Pit": "American Pit Bull Terrier",
    "Cattle Dog - Australian (blue heeler, red heeler, Queensland cattledog)": "Australian Cattle Dog",
    "Terrier - Boston": "Boston Terrier", "Poodle - Standard": "Standard Poodle",
    "Poodle - Miniature": "Miniature Poodle", "Poodle - Toy": "Toy Poodle", "Poodle (unspecified)": "Poodle (size not given)",
    "Schnauzer (unspecified)": "Schnauzer", "Schnauzer - Miniature": "Miniature Schnauzer",
    "Bulldog - French": "French Bulldog", "Spaniel - King Charles Cavalier": "Cavalier King Charles Spaniel",
    "Sheepdog - Shetland": "Shetland Sheepdog", "Terrier - West Highland White": "West Highland White Terrier",
    "Deutsche Dogge, Great Dane": "Great Dane", "Crossbred Canine/dog": "Mixed breed",
    "Bulldog": None, "Spaniel - Continental Toy (Papillon)": "Papillon", "Collie (unspecified)": "Collie", "Spaniel - Cocker English": "English Cocker Spaniel",
    "Retriever (unspecified)": "Retriever (type not given)", "Shepherd (unspecified)": "Shepherd (type not given)",
    "Hound (unspecified)": "Hound (type not given)", "Mastiff (unspecified)": "Mastiff",
    "Bernese Mountain Dog": "Bernese Mountain Dog", "Retriever - Chesapeake Bay": "Chesapeake Bay Retriever",
    "Terrier - Scottish": "Scottish Terrier", "Welsh Corgi - Pembroke": "Pembroke Welsh Corgi",
    "Belgian Shepherd Dog - Malinois": "Belgian Malinois",
}
RENAME = {"Continental Toy Spaniel Papillon": "Papillon", "Hungarian Short-haired Pointing": "Vizsla",
          "American Eskimo Dog Spitz": "American Eskimo Dog", "Catahoula Leopard": "Catahoula Leopard Dog"}
SKIP_BREEDS = {"Dog (unknown)", "Dog (other)", "Mixed (Dog)", "Unknown", "Other"}
BREED_LIMIT = 80
MIN_BREED_REPORTS = 500   # only breeds with a reasonable number of dog reports overall
SHOWN_BREEDS = 15         # "about average" breeds kept per sign (most-reported first)
# With a million reports nearly any difference is statistically significant, so a
# flag also needs a practically meaningful size: at least 1.5x the comparison.
MIN_RATIO = 1.5


def breed_name(raw: str) -> str | None:
    if raw in BREED_NAMES:
        name = BREED_NAMES[raw]
        return None if name is None or "not given" in name else name
    low = raw.lower()
    if raw in SKIP_BREEDS or "unknown" in low or "unspecified" in low or "(other)" in low:
        return None
    name = raw.split(" (")[0]
    if " - " in name:  # "Terrier - Airedale" -> "Airedale Terrier"
        parts = [p.strip() for p in name.split(" - ")]
        name = " ".join(reversed(parts))
    if name.endswith(" Dog") and not any(w in name for w in ("Mountain", "Cattle", "Eskimo")):
        name = name[:-4]
    if name.startswith("Spaniel Continental Toy") or "Papillon" in name:
        name = "Papillon"
    return RENAME.get(name, name)


# ---------------------------------------------------------------- fetching
_calls = 0


def _q(s: str) -> str:
    return '"' + s.replace('"', '\\"') + '"'


def any_of(field: str, values: list[str], exact: bool = True) -> str:
    f = field + (".exact" if exact else "")
    return "(" + "+".join(f"{f}:{_q(v) if exact else v}" for v in values) + ")"


def sign_query(key: str) -> str:
    terms = next(s[2] for s in SIGNS if s[0] == key)
    return any_of("reaction.veddra_term_name", terms)


def med_query(m) -> str:
    parts = [f"drug.active_ingredients.name:{w}" for w in m[4]] + [f"drug.brand_name:{w}" for w in m[5]]
    return "(" + "+".join(parts) + ")"


def fetch(search: str, count: str | None = None, limit: int = 1, extra: str = "") -> dict:
    params = (f"search={urllib.parse.quote(search, safe='+:()')}" + (f"&count={count}" if count else "")
              + f"&limit={limit}" + extra)
    key = os.environ.get("OPENFDA_API_KEY")
    url = f"{BASE}?{params}" + (f"&api_key={key}" if key else "")
    h = hashlib.sha1(params.encode()).hexdigest()
    CACHE.mkdir(parents=True, exist_ok=True)
    cf = CACHE / f"{h}.json"
    if cf.exists():
        return json.loads(cf.read_text())
    global _calls
    for attempt in range(5):
        try:
            with urllib.request.urlopen(url, timeout=60) as r:
                data = json.loads(r.read())
            break
        except urllib.error.HTTPError as e:
            if e.code == 404:  # openFDA: "No matches found"
                data = {"meta": {"results": {"total": 0}}, "results": []}
                break
            if e.code == 429 or e.code >= 500:
                time.sleep(5 * (attempt + 1)); continue
            raise RuntimeError(f"{e.code} for {params}: {e.read()[:300]!r}") from e
        except urllib.error.URLError:
            time.sleep(5 * (attempt + 1))
    else:
        raise RuntimeError(f"failed: {params}")
    _calls += 1
    time.sleep(0.3)
    cf.write_text(json.dumps(data))
    return data


def total(search: str) -> int:
    return fetch(search)["meta"]["results"]["total"]


def counts(search: str, field: str, limit: int) -> dict[str, int]:
    return {r["term"]: r["count"] for r in fetch(search, count=field, limit=limit).get("results", [])}


# ---------------------------------------------------------------- statistics
def ratio(a: int, n1: int, c: int, n0: int) -> tuple[float, float]:
    """Ratio of proportions a/n1 vs c/n0 with the lower 95% bound (log scale, 0.5 correction)."""
    if n1 <= 0 or n0 <= 0:
        return 0.0, 0.0
    a_, c_ = a + 0.5, c + 0.5
    n1_, n0_ = n1 + 0.5, n0 + 0.5
    rr = (a_ / n1_) / (c_ / n0_)
    se = math.sqrt(max(1 / a_ - 1 / n1_ + 1 / c_ - 1 / n0_, 0))
    return rr, math.exp(math.log(rr) - 1.96 * se)


def pct(a: int, b: int) -> float:
    return round(100 * a / b, 1) if b else 0.0


# ---------------------------------------------------------------- build
def build() -> dict:
    N = total(DOG)
    first = fetch(DOG, extra="&sort=original_receive_date:asc")["results"][0]["original_receive_date"]
    last = fetch(DOG, extra="&sort=original_receive_date:desc")["results"][0]["original_receive_date"]
    updated = fetch(DOG)["meta"]["last_updated"]
    breed_all = counts(DOG, "animal.breed.breed_component.exact", 1000)

    med_tot = {m[0]: total(f"{DOG}+AND+{med_query(m)}") for m in MEDICINES}
    sign_tot = {s[0]: total(f"{DOG}+AND+{sign_query(s[0])}") for s in SIGNS}
    matrix = {(m[0], s[0]): total(f"{DOG}+AND+{med_query(m)}+AND+{sign_query(s[0])}")
              for m in MEDICINES for s in SIGNS}
    print(f"  fetched medicines and signs ({_calls} new API calls)", file=sys.stderr)

    def breeds_for(search: str, n_sign: int) -> tuple[list, int]:
        bc = counts(search, "animal.breed.breed_component.exact", BREED_LIMIT)
        rows, hidden = [], 0
        for raw, c in bc.items():
            name = breed_name(raw)
            bt = breed_all.get(raw, 0)
            if not name or bt < MIN_BREED_REPORTS:
                continue
            if c < MIN_CELL:
                hidden += 1
                continue
            rr, lo = ratio(c, n_sign, bt - c, N - n_sign)
            rows.append({"breed": name, "reports": c, "share_pct": pct(c, n_sign),
                         "usual_share_pct": pct(bt, N), "ratio": round(rr, 2),
                         "higher": bool(lo > 1.0 and rr >= MIN_RATIO)})
        higher = sorted((r for r in rows if r["higher"]), key=lambda r: -r["ratio"])
        usual = sorted((r for r in rows if not r["higher"]), key=lambda r: -r["reports"])[:SHOWN_BREEDS]
        return higher + usual, hidden

    def meds_for(sign_keys: list[str], n_sign: int, pair_counts: dict | None = None) -> list:
        rows = []
        for m in MEDICINES:
            a = matrix[(m[0], sign_keys[0])] if pair_counts is None else pair_counts[m[0]]
            if a < MIN_CELL:
                continue
            rr, lo = ratio(a, med_tot[m[0]], n_sign - a, N - med_tot[m[0]])
            rows.append({"id": m[0], "reports": a, "share_pct": pct(a, n_sign),
                         "usual_share_pct": pct(med_tot[m[0]], N), "ratio": round(rr, 2),
                         "more_than_usual": bool(lo > 1.0 and rr >= MIN_RATIO)})
        rows.sort(key=lambda r: (not r["more_than_usual"], -r["ratio"] if r["more_than_usual"] else -r["reports"]))
        return rows

    signs_out = []
    for key, plain, terms, phrases in SIGNS:
        n = sign_tot[key]
        br, hid = breeds_for(f"{DOG}+AND+{sign_query(key)}", n)
        signs_out.append({"id": key, "plain": plain, "fda_terms": terms, "phrases": phrases,
                          "reports": n, "per100": pct(n, N), "breeds": br, "hidden_breeds": hid,
                          "medicines": meds_for([key], n)})
    print(f"  fetched sign breeds ({_calls} new API calls)", file=sys.stderr)

    pairs = {}
    for a, b in combinations(PAIR_SIGNS, 2):
        s = f"{DOG}+AND+{sign_query(a)}+AND+{sign_query(b)}"
        n = total(s)
        k = "|".join(sorted([a, b]))
        if n < MIN_CELL:
            pairs[k] = {"reports": None, "suppressed": True}
            continue
        br, hid = breeds_for(s, n)
        pairs[k] = {"reports": n, "per100": pct(n, N), "breeds": br, "hidden_breeds": hid}
    print(f"  fetched pairs ({_calls} new API calls)", file=sys.stderr)

    meds_out = []
    for mid, name, brands, use, _ing, _br in MEDICINES:
        mt = med_tot[mid]
        rows, hidden = [], 0
        for key, plain, *_ in SIGNS:
            a = matrix[(mid, key)]
            if a < MIN_CELL:
                hidden += 1 if a else 0
                continue
            rr, lo = ratio(a, mt, sign_tot[key] - a, N - mt)
            rows.append({"sign": key, "plain": plain, "reports": a, "per100": pct(a, mt),
                         "usual_per100": pct(sign_tot[key] - a, N - mt), "ratio": round(rr, 2),
                         "more_than_usual": bool(lo > 1.0 and rr >= MIN_RATIO)})
        rows.sort(key=lambda r: -r["per100"])
        meds_out.append({"id": mid, "name": name, "brands": brands, "use": use, "reports": mt,
                         "signs": rows, "hidden_signs": hidden})

    return {
        "source": "U.S. FDA Center for Veterinary Medicine adverse event reports, via openFDA",
        "source_url": "https://open.fda.gov/apis/animalandveterinary/event/",
        "species": "Dog", "dog_reports": N, "first_received": first, "last_received": last,
        "fda_last_updated": updated, "built": time.strftime("%Y-%m-%d"), "min_cell": MIN_CELL,
        "min_ratio": MIN_RATIO, "min_breed_reports": MIN_BREED_REPORTS,
        "signs": signs_out, "pairs": pairs, "medicines": meds_out,
    }


def main() -> int:
    data = build()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(data, separators=(",", ":")))
    print(f"wrote {OUT} ({OUT.stat().st_size // 1024} KB, {_calls} new API calls)", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
