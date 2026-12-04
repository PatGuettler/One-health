"""Build the product safety search data (site/products/data) from official sources.

    FDA  DailyMed animal drug labels (dm_spl_release_animal.zip, NLM): every
         FDA-listed animal drug label: Rx, OTC, VFD. Marketing category tells
         us approved / generic / conditionally approved / not approved.
    EPA  Pesticide Product Labeling System (PPLS, ordspub.epa.gov): every
         currently registered pesticide labelled for use on dogs, cats or
         ferrets: collars, spot-ons, shampoos, sprays, dips, powders.
    FDA  Adverse event totals per active ingredient, from the owner lookup
         already built (site/owners/data/index.json, openFDA).

Usage:
    python scripts/build_product_data.py DAILYMED_ANIMAL_ZIP PPLS_JSONL
(PPLS_JSONL: one PPLS JSON item per line; see scripts/README.md.)
"""

from __future__ import annotations

import hashlib
import io
import json
import re
import sys
import zipfile
from datetime import date
from pathlib import Path
from xml.etree import ElementTree as ET

NS = {"v": "urn:hl7-org:v3"}
ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "site" / "products" / "data"
BUCKETS = 48

SPECIES = [
    ("dog", r"\b(dogs?|pupp(y|ies)|canine)\b"), ("cat", r"\b(cats?|kittens?|feline)\b"),
    ("horse", r"\b(horses?|equine|foals?|ponies|pony|donkeys?|mules?)\b"),
    ("cattle", r"\b(cattle|cows?|calves|calf|heifers?|steers?|bovine|bulls?|bison)\b"),
    ("pig", r"\b(swine|pigs?|hogs?|sows?|piglets?)\b"), ("sheep-goat", r"\b(sheep|goats?|lambs?|ewes?|kids)\b"),
    ("poultry", r"\b(chickens?|poultry|turkeys?|broilers?|layers?|ducks?|quail|pheasants?|geese)\b"),
    ("fish", r"\b(fish|salmonids?|catfish|trout|tilapia|shrimp|lobsters?)\b"),
    ("bird", r"\b(birds?|parrots?|budgies?|canar(y|ies)|pigeons?|cockatiels?|psittacine)\b"),
    ("rabbit", r"\b(rabbits?)\b"), ("ferret", r"\b(ferrets?)\b"),
    ("small-pet", r"\b(guinea pigs?|hamsters?|gerbils?|chinchillas?|rats?|mice|rodents?|hedgehogs?)\b"),
    ("reptile", r"\b(reptiles?|turtles?|tortoises?|snakes?|lizards?|iguanas?|amphibians?|frogs?)\b"),
    ("camelid", r"\b(llamas?|alpacas?|camelids?|camels?)\b"),
    ("bee", r"\b(honey ?bees?|bees|beehives?|colonies of bees)\b"),
    ("wild", r"\b(deer|elk|zoo|wildlife|exotic animals?|mink|primates?|monkeys?)\b"),
]
CATEGORY = {   # FDA marketing category -> (plain status, rank: higher = more vetted)
    "NADA": ("FDA-approved", 3), "ANADA": ("FDA-approved generic", 3),
    "CONDITIONAL NADA": ("FDA conditionally approved", 2),
    "LEGALLY MARKETED UNAPPROVED NEW ANIMAL DRUGS FOR MINOR SPECIES": ("FDA-indexed (minor species)", 2),
    "UNAPPROVED DRUG OTHER": ("Not FDA-approved", 0),
    "UNAPPROVED DRUG FOR USE IN DRUG SHORTAGE": ("Not FDA-approved (shortage import)", 0),
}
WARN = re.compile(r"warning|caution|precaution|contraindicat|adverse|side effect|do not use|user safety|residue", re.I)
INDIC = re.compile(r"indicat|use[sd]? for|purpose", re.I)


def _t(el) -> str:
    return re.sub(r"\s+", " ", "".join(el.itertext())).strip() if el is not None else ""


def species_of(text: str) -> list[str]:
    t = text.lower()
    return [k for k, p in SPECIES if re.search(p, t)]


def clip(s: str, n: int) -> str:
    return s if len(s) <= n else s[: s.rfind(" ", 0, n)] + " …"


def fda_labels(zip_path: Path):
    z = zipfile.ZipFile(zip_path)
    for name in z.namelist():
        if not name.endswith(".zip"):
            continue
        inner = zipfile.ZipFile(io.BytesIO(z.read(name)))
        xml = next((n for n in inner.namelist() if n.endswith(".xml")), None)
        if not xml:
            continue
        try:
            doc = ET.fromstring(inner.read(xml))
        except ET.ParseError:
            continue
        yield parse_spl(doc)


def parse_spl(doc) -> dict | None:
    f = lambda path: doc.find(path, NS)  # noqa: E731
    doctype = f("v:code").get("displayName", "") if f("v:code") is not None else ""
    setid = f("v:setId").get("root") if f("v:setId") is not None else None
    eff = f("v:effectiveTime").get("value", "") if f("v:effectiveTime") is not None else ""
    org = _t(doc.find(".//v:author//v:representedOrganization/v:name", NS))
    prods = []
    for mp in doc.iterfind(".//v:manufacturedProduct/v:manufacturedProduct", NS):
        nm = _t(mp.find("v:name", NS))
        if not nm:
            continue
        ings = []
        act = [(ai, ".//v:activeIngredientSubstance/v:name") for ai in mp.iterfind("v:activeIngredient", NS)]
        act += [(ai, "v:ingredientSubstance/v:name") for ai in mp.iterfind("v:ingredient", NS)
                if ai.get("classCode", "").startswith("ACTI")]
        for ai, path in act:
            sub = _t(ai.find(path, NS))
            num = ai.find("v:quantity/v:numerator", NS)
            q = f"{num.get('value')} {num.get('unit')}" if num is not None and num.get("value") else ""
            if sub:
                ings.append((sub.title(), q.replace(" 1", "").strip()))
        form = mp.find("v:formCode", NS)
        prods.append({"name": nm, "ings": ings, "form": form.get("displayName", "").title() if form is not None else ""})
    appr = doc.find(".//v:subjectOf/v:approval", NS)
    cat = appr.find("v:code", NS).get("displayName", "").upper() if appr is not None and appr.find("v:code", NS) is not None else ""
    app_no = appr.find("v:id", NS).get("extension", "") if appr is not None and appr.find("v:id", NS) is not None else ""
    warn, indic = [], []
    for sec in doc.iterfind(".//v:section", NS):
        title = _t(sec.find("v:title", NS))
        code = sec.find("v:code", NS)
        cname = code.get("displayName", "") if code is not None else ""
        txt = _t(sec.find("v:text", NS))
        if not txt:
            continue
        if txt.lower().startswith(("federal law", "federal (u.s.a.) law", "federal (usa) law")):
            continue   # the Rx legend, on every prescription label
        if WARN.search(title) or WARN.search(cname):
            warn.append(((title or cname).rstrip(":").strip().capitalize(), txt))
        elif INDIC.search(title) or "INDICATIONS" in cname:
            indic.append(txt)
    if not prods:
        return None
    # species from the name and the indications only: warnings often say "not for use in cats"
    blob = " ".join([prods[0]["name"], *indic[:2]])
    return {"setid": setid, "doctype": doctype, "date": eff[:8], "labeler": org, "products": prods,
            "category": cat, "app_no": app_no, "warnings": warn, "indications": indic, "species": species_of(blob)}


def build_fda(zip_path: Path) -> list[dict]:
    best: dict[tuple, dict] = {}
    for lab in fda_labels(zip_path):
        if not lab or lab["category"] in ("EXPORT ONLY", "BULK INGREDIENT", "BULK INGREDIENT FOR ANIMAL DRUG COMPOUNDING"):
            continue
        p = lab["products"][0]
        status, rank = CATEGORY.get(lab["category"], (lab["category"].title() or "Listed with FDA", 1))
        rx = "VFD" if "FEED DIRECTIVE" in lab["doctype"] else "Rx" if "PRESCRIPTION" in lab["doctype"] else "OTC"
        key = (p["name"].lower(), tuple(sorted(i[0] for i in p["ings"])), lab["app_no"])
        rec = {
            "kind": "fda", "name": p["name"].title() if p["name"].isupper() else p["name"],
            "maker": lab["labeler"], "status": status, "rank": rank, "rx": rx,
            "app_no": re.sub(r"(\d{3})-?(\d{3})$", r"\1-\2",
                             re.sub(r"^(A?NADA|CNADA)\s*", lambda m: m.group(1) + " ", lab["app_no"])) if lab["app_no"] else "",
            "form": p["form"], "ingredients": [{"name": n, "amount": q} for n, q in p["ings"]],
            "species": lab["species"],
            "warnings": [{"title": t, "text": clip(x, 700)} for t, x in lab["warnings"][:4]],
            "use": clip(lab["indications"][0], 400) if lab["indications"] else "",
            "label_url": f"https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid={lab['setid']}",
            "updated": f"{lab['date'][:4]}-{lab['date'][4:6]}-{lab['date'][6:8]}" if lab["date"] else "",
        }
        if key not in best or rec["updated"] > best[key]["updated"]:
            best[key] = rec
    return list(best.values())


EPA_KIND = [("collar", r"collar"), ("spot-on", r"spot[- ]?on|squeeze[- ]?on|stripe[- ]?on|topical|drops|applicat"),
            ("shampoo", r"shampoo|wash|bath"), ("dip", r"\bdip\b"), ("powder", r"powder|dust"),
            ("spray", r"spray|mist|aerosol|pump"), ("wipe", r"wipe"), ("chewable", r"chew|tablet")]


def build_epa(jsonl: Path) -> list[dict]:
    out = []
    for line in jsonl.open():
        it = json.loads(line.replace("\\u00bf", "\\u00ae"))   # EPA stores ® as an inverted ?
        names = [it["productname"]] + [a["altbrandname"] for a in it.get("altbrandnames") or []]
        forms = " ".join(f["formulation"] for f in it.get("formulations") or [])
        blob = " ".join(names) + " " + forms
        kind = next((k for k, p in EPA_KIND if re.search(p, blob, re.I)), "other")
        petname = re.search(r"\b(dogs?|cats?|pupp(y|ies)|kittens?|ferrets?|pets?|canine|feline)\b", " ".join(names), re.I)
        brand = re.search(r"frontline|frontine|advantage|advantix|seresto|vectra|catego|hartz|adams|sentry|sergeant|"
                          r"zodiac|bio spot|scalibor|certifect|parastar|pet armor|petarmor|cheristin|easyspot|activyl",
                          " ".join(names), re.I)
        if re.search(r"seresto|scalibor", " ".join(names), re.I):
            kind = "collar"
        if kind == "other" and petname and "Impregnated" in forms:
            kind = "collar"                       # e.g. Seresto: an impregnated collar
        elif kind == "other" and petname and "Ready-to-Use Solution" in forms:
            kind = "spot-on"                      # e.g. Frontline, K9 Advantix, Vectra: sized tubes
        pests_txt = " ".join(x["pest"] for x in it.get("pests") or [])
        pet_product = bool(petname or brand) or bool(re.search(r"flea|tick", " ".join(names), re.I))
        if not pet_product:
            kind = "household"
        pdfs = sorted(it.get("pdffiles") or [], key=lambda p: p.get("pdffile", ""), reverse=True)
        company = (it.get("companyinfo") or [{}])[0].get("name", "")
        sites = [s["site"] for s in it.get("sites") or []]
        pet_sites = [s for s in sites if re.search(r"\b(DOGS?|CATS?|FERRETS?|PUPPIES|KITTENS)\b", s)]
        shown = (max(names[1:], key=lambda n: (bool(re.search("DOG|CAT", n, re.I)), -len(n))) if len(names) > 1 else names[0]).title()
        out.append({
            "kind": "epa", "rank": 2 if pet_product else 1, "name": shown,
            "also": [n.title() for n in dict.fromkeys(names) if n.title() != shown][:12],
            "maker": company.title(), "status": "EPA-registered pesticide",
            "reg_no": it["eparegno"], "signal_word": (it.get("signal_word") or "").title(),
            "restricted": it.get("rup_yn") == "Yes", "form": forms.title(), "type": kind,
            "ingredients": [{"name": a["active_ing"], "amount": f"{a['active_ing_percent']}%"}
                            for a in it.get("active_ingredients") or []],
            "species": it.get("_species") or [], "pet_sites": [s.title() for s in pet_sites][:8],
            "pests": [p["pest"].title() for p in it.get("pests") or []][:12],
            "registered": it.get("registereddate") or "",
            "label_url": f"https://www3.epa.gov/pesticides/chem_search/ppls/{pdfs[0]['pdffile']}" if pdfs else
            f"https://ordspub.epa.gov/ords/pesticides/f?p=PPLS:102:::NO::P102_REG_NUM:{it['eparegno']}",
            "label_date": pdfs[0].get("pdffile_accepted_date", "") if pdfs else "",
            "record_url": f"https://ordspub.epa.gov/ords/pesticides/f?p=PPLS:102:::NO::P102_REG_NUM:{it['eparegno']}",
        })
    return out


# Official notices, matched to products by ingredient, EPA registration or
# product type. Government sources only; each entry links to the source.
NOTICES = [
    {"id": "isoxazoline", "agency": "FDA", "date": "2018-09-20",
     "title": "Neurologic side effects with isoxazoline flea and tick products",
     "summary": "FDA asked makers to add warnings that muscle tremors, wobbliness and seizures can occur, "
                "including in animals with no history of seizures. FDA still considers these products safe and "
                "effective for most dogs and cats.",
     "links": [["FDA safety communication", "https://www.fda.gov/animal-veterinary/cvm-updates/animal-drug-safety-communication-fda-alerts-pet-owners-and-veterinarians-about-potential-neurologic"],
               ["FDA fact sheet", "https://www.fda.gov/animal-veterinary/animal-health-literacy/fact-sheet-pet-owners-and-veterinarians-about-potential-adverse-events-associated-isoxazoline-flea"]],
     "match": {"ingredients": ["fluralaner", "afoxolaner", "sarolaner", "lotilaner"]}},
    {"id": "librela", "agency": "FDA", "date": "",
     "title": "Letter to veterinarians about side effects reported with Librela",
     "summary": "FDA reviewed reports of wobbliness, seizures, weakness, incontinence and increased thirst and "
                "urination in treated dogs, some fatal, and the label was updated. Owners should get the client "
                "information sheet before each injection.",
     "links": [["FDA letter", "https://www.fda.gov/animal-veterinary/product-safety-information/dear-veterinarian-letter-notifying-veterinarians-about-adverse-events-reported-dogs-treated-librela"],
               ["Safety-related label changes", "https://www.fda.gov/animal-veterinary/drug-labels/animal-drug-safety-related-labeling-changes"]],
     "match": {"ingredients": ["bedinvetmab"]}},
    {"id": "seresto", "agency": "EPA", "date": "2023-07",
     "title": "EPA review of Seresto collar incidents",
     "summary": "EPA found the deaths it judged probably or definitely caused by the collar were from strangulation "
                "or injury when the release clasp failed. It required new label warnings, separate cat and dog "
                "registrations, a release-mechanism study and a five-year limit on approval.",
     "links": [["EPA review", "https://www.epa.gov/pets/seresto-pet-collar-review"],
               ["EPA required measures", "https://www.epa.gov/pesticides/epa-requires-additional-mitigation-measures-seresto-pet-collars"]],
     "match": {"names": ["seresto"]}},
    {"id": "seresto-oig", "agency": "EPA Inspector General", "date": "2024-02-29",
     "title": "Inspector General: EPA must decide whether Seresto collars pose an unreasonable risk",
     "summary": "EPA's own watchdog found the agency had not done the pet risk assessments it committed to and "
                "made eight recommendations.",
     "links": [["Report summary", "https://www.epa.gov/sites/default/files/oig/documents/_epaoig_20240229-24-e-0023_glance.pdf"]],
     "match": {"names": ["seresto"]}},
    {"id": "spot-on", "agency": "EPA", "date": "2010-03-17",
     "title": "EPA evaluation of pet spot-on flea and tick products",
     "summary": "Most reported incidents were minor, but some were serious. Small dogs were affected more by some "
                "products, and many incidents came from misuse such as dog products on cats or the wrong weight "
                "range. EPA required clearer labels, narrower weight ranges and distinct cat and dog products.",
     "links": [["EPA evaluation", "https://www.epa.gov/pets/epa-evaluation-pet-spot-products-analysis-and-plans-reducing-harmful-effects"]],
     "match": {"epa_type": ["spot-on"]}},
]


def notices_for(p: dict) -> list[str]:
    ings = " ".join(i["name"].lower() for i in p["ingredients"])
    names = " ".join([p["name"], *p.get("also", [])]).lower()
    out = []
    for n in NOTICES:
        m = n["match"]
        if any(x in ings for x in m.get("ingredients", [])) or any(x in names for x in m.get("names", [])) \
                or (p["kind"] == "epa" and p.get("type") in m.get("epa_type", [])):
            out.append(n["id"])
    return out


def norm_ing(n: str) -> str:
    n = n.lower()
    n = re.sub(r"\b(hydrochloride|hcl|sodium|potassium|calcium|sulfate|phosphate|acetate|maleate|mesylate|"
               r"tartrate|citrate|besylate|benzoate|pamoate|dipropionate|propionate|monohydrate|trihydrate|"
               r"anhydrous|disodium|hyclate|succinate|valerate|base|technical|\(s\)-|\(r,s\)-|\(1r\)-)\b", " ", n)
    return re.sub(r"[^a-z0-9]+", " ", n).strip()


def main() -> None:
    dm, ppls = Path(sys.argv[1]), Path(sys.argv[2])
    owners = json.loads((ROOT / "site/owners/data/index.json").read_text())
    meds = owners["medicines"]
    by_norm = {norm_ing(k): k for k in meds} | {norm_ing(v["label"]): k for k, v in meds.items()}
    products = build_fda(dm) + build_epa(ppls)
    products.sort(key=lambda p: (p["name"].lower(), p["kind"]))
    OUT.mkdir(parents=True, exist_ok=True)
    for f in OUT.glob("*.json"):
        f.unlink()
    shards: dict[int, dict] = {}
    index = []
    for p in products:
        pid = hashlib.sha1(f"{p['kind']}|{p['name']}|{p.get('app_no') or p.get('reg_no')}|{p['maker']}".encode()).hexdigest()[:10]
        p["id"] = pid
        p["notices"] = notices_for(p)
        for ing in p["ingredients"]:
            k = by_norm.get(norm_ing(ing["name"]))
            if k:
                ing["fda_key"] = k
                ing["fda_reports"] = meds[k]["species"]
        b = int(pid, 16) % BUCKETS
        shards.setdefault(b, {})[pid] = p
        index.append([pid, p["name"], p["kind"], p["status"], p["maker"],
                      [i["name"] for i in p["ingredients"]], p["species"], p.get("type") or p.get("rx", ""),
                      p.get("also", []), p["notices"], p["rank"]])
    for b, d in shards.items():
        (OUT / f"p{b}.json").write_text(json.dumps(d, separators=(",", ":")))
    meta = {"built": date.today().isoformat(), "buckets": BUCKETS,
            "sources": {"fda_labels": "DailyMed animal drug labels (NLM/FDA)",
                        "epa": "EPA Pesticide Product Labeling System (PPLS)",
                        "fda_events": owners["source"], "fda_events_date": owners["fda_export_date"]},
            "counts": {"fda": sum(p["kind"] == "fda" for p in products), "epa": sum(p["kind"] == "epa" for p in products)}}
    (OUT / "index.json").write_text(json.dumps({"meta": meta, "notices": NOTICES, "products": index},
                                               separators=(",", ":")))
    print(json.dumps(meta, indent=1))


if __name__ == "__main__":
    main()
