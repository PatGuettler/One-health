"""Synthetic veterinary clinic data generator.

Produces what a clinic's practice-management system (PIMS) export looks like:
clinics, owners, patients, visits with free-text SOAP notes, and billing/Rx
line items (drug administrations with lot numbers). Notes deliberately contain
identifying details (owner names, phones, emails, addresses, microchips, vet
names, referral hospitals, dates) so the privacy pipeline can be tested.

Every value is fabricated. The generator also writes a ground-truth file used
only for evaluation and for simulating vet review in the demo.
"""

from __future__ import annotations

import json
import random
from dataclasses import asdict, dataclass, field
from datetime import date, timedelta
from pathlib import Path

from .records import Diagnosis, Document, LabResult, Vital
from .vocab import BREED_RISK, BREEDS, EVENTS, EVENTS_BY_PT, PRODUCTS

FIRST = ["Sarah", "Michael", "Priya", "James", "Elena", "David", "Aisha", "Robert",
         "Mei", "Carlos", "Hannah", "Tomasz", "Grace", "Omar", "Lucia", "Benjamin",
         "Fatima", "Noah", "Ingrid", "Kwame", "Rosa", "Daniel", "Yuki", "Patrick"]
LAST = ["Whitfield", "Okonkwo", "Haverford", "Lindqvist", "Castellanos", "Brennan",
        "Nakamura", "Abernathy", "Delacroix", "Ferreira", "Gallagher", "Hollis",
        "Iversen", "Kowalczyk", "Marchetti", "Pemberton", "Quintero", "Rasmussen",
        "Sutherland", "Thorvaldsen", "Underwood", "Vasquez", "Wexley", "Zielinski"]
PET = ["Biscuit", "Juniper", "Pickles", "Waffles", "Clementine", "Rocco", "Mochi",
       "Ziggy", "Tofu", "Marbles", "Nugget", "Pippin", "Bramble", "Gizmo", "Sprocket",
       "Noodle", "Truffle", "Basil", "Ollie", "Pretzel", "Dumpling", "Kipper", "Wren",
       "Fennel", "Hazel", "Taco", "Sushi", "Bento", "Pancake", "Muffin"]
STREETS = ["Maple", "Juniper Ridge", "Harbor View", "Old Mill", "Cedar Hollow",
           "Lakeshore", "Foxglove", "Pinecrest", "Willow Bend", "Quarry"]
STREET_TYPES = ["Street", "Avenue", "Road", "Lane", "Drive", "Court"]
CITIES = [("Bend", "OR", "Pacific Northwest"), ("Boise", "ID", "Mountain West"),
          ("Asheville", "NC", "Southeast"), ("Madison", "WI", "Midwest"),
          ("Burlington", "VT", "Northeast"), ("Flagstaff", "AZ", "Southwest")]
CLINIC_NAMES = ["Cedar Hollow Animal Clinic", "Riverbend Veterinary Hospital",
                "Blue Ridge Pet Care", "Lakeside Companion Animal Clinic",
                "Green Mountain Veterinary", "Red Rock Animal Hospital"]
REFERRALS = ["Summit Veterinary Specialists", "Cascade Animal Neurology",
             "Valley Emergency Animal Hospital"]
VET_LAST = ["Okafor", "Lindgren", "Prescott", "Achebe", "Moreau", "Tanaka",
            "Ballard", "Ostrowski", "Reyes", "Holloway", "Nguyen", "Fairbanks"]

START = date(2024, 1, 1)
END = date(2025, 12, 31)


@dataclass
class Clinic:
    clinic_id: str
    name: str
    address: str
    city: str
    state: str
    region: str
    vets: list[str]


@dataclass
class Owner:
    owner_id: str
    first: str
    last: str
    phone: str
    email: str
    address: str


@dataclass
class Patient:
    clinic_id: str
    local_id: str
    owner_id: str
    name: str
    species: str
    breed: str
    sex: str
    birthdate: str
    microchip: str | None


@dataclass
class Visit:
    visit_id: str
    clinic_id: str
    local_patient_id: str
    visit_date: str
    vet: str
    note: str


@dataclass
class Administration:
    clinic_id: str
    local_patient_id: str
    visit_id: str
    product: str
    lot: str
    admin_date: str


@dataclass
class Truth:
    """Ground truth for one visit: affirmed events present in the note."""

    visit_id: str
    events: list[str] = field(default_factory=list)


@dataclass
class Dataset:
    clinics: list[Clinic]
    owners: list[Owner]
    patients: list[Patient]
    visits: list[Visit]
    administrations: list[Administration]
    truth: dict[str, list[str]]
    labs: list = field(default_factory=list)
    linked_reports: list = field(default_factory=list)  # from the owner app, not the PIMS
    vitals: list = field(default_factory=list)
    diagnoses: list = field(default_factory=list)
    documents: list = field(default_factory=list)


def _phone(r: random.Random) -> str:
    return f"({r.randint(201, 989)}) 555-{r.randint(1000, 9999)}"


def _address(r: random.Random) -> str:
    return f"{r.randint(12, 9890)} {r.choice(STREETS)} {r.choice(STREET_TYPES)}"


def _fmt(d: date) -> str:
    return d.strftime("%m/%d/%Y")


def _event_clause(r: random.Random, pt: str, hard_rate: float) -> tuple[str, bool]:
    ev = EVENTS_BY_PT[pt]
    if ev.hard_clauses and r.random() < hard_rate:
        return r.choice(ev.hard_clauses), True
    return r.choice(ev.clauses).format(n=r.randint(2, 4)), False


def _distractors(r: random.Random, present: set[str]) -> list[str]:
    """Negated, historical and hypothetical mentions that must NOT be extracted."""
    absent = [e.preferred for e in EVENTS if e.preferred not in present]
    out = []
    if absent and r.random() < 0.7:
        a = r.sample(absent, k=min(2, len(absent)))
        words = [EVENTS_BY_PT[x].lexicon[0] for x in a]
        out.append(r.choice([
            f"No {' or '.join(words)}.",
            f"Owner denies {' and '.join(words)}.",
            f"Negative for {words[0]} per owner.",
        ]))
    if absent and r.random() < 0.015:
        # Event in a DIFFERENT animal. The rule-based baseline wrongly extracts
        # this (a realistic false positive); the planned LLM pass should not.
        x = r.choice(absent)
        out.append(f"Other dog in the household has had {EVENTS_BY_PT[x].lexicon[0]} this week.")
    if absent and r.random() < 0.25:
        x = r.choice(absent)
        out.append(r.choice([
            f"Hx of {EVENTS_BY_PT[x].lexicon[0]} as a puppy, none since.",
            f"Previously treated for {EVENTS_BY_PT[x].lexicon[0]} years ago.",
        ]))
    return out


# ---- the rest of the record: labs, vitals, diagnoses, documents ---------------
# test, unit, low, high, which finding it shows when abnormal, direction
PANEL = [("ALT", "U/L", 10, 125, "Elevated liver enzymes", "high"),
         ("ALP", "U/L", 23, 212, "Elevated liver enzymes", "high"),
         ("Creatinine", "mg/dL", 0.5, 1.8, "Azotaemia", "high"),
         ("BUN", "mg/dL", 7, 27, "Azotaemia", "high"),
         ("Glucose", "mg/dL", 74, 143, "Hyperglycaemia", "high"),
         ("PLT", "K/uL", 148, 484, "Thrombocytopenia", "low"),
         ("NEUT", "K/uL", 2.95, 11.64, "Neutropenia", "low"),
         ("HCT", "%", 37.3, 61.7, "Anaemia", "low")]
RECORD_BACKGROUND = {"Elevated liver enzymes": 0.05, "Azotaemia": 0.03, "Hyperglycaemia": 0.02,
                     "Thrombocytopenia": 0.02, "Neutropenia": 0.02, "Anaemia": 0.03,
                     "Weight loss": 0.03, "Pyrexia": 0.02}


def _panel(r: random.Random, abnormal: set[str]) -> list[tuple]:
    out = []
    for test, unit, lo, hi, term, way in PANEL:
        if term in abnormal:
            v = hi * r.uniform(1.4, 3.5) if way == "high" else lo * r.uniform(0.3, 0.75)
        else:
            v = r.uniform(lo + (hi - lo) * 0.1, hi - (hi - lo) * 0.1)
        dp = 0 if hi > 100 else (1 if hi > 10 else 2)
        out.append((test, f"{v:.{dp}f}", unit, f"{lo:g}", f"{hi:g}"))
    return out


def _records_for_episode(r: random.Random, ids, where, cl, pet, owner, product, day, fday,
                         present, base_kg, out) -> None:
    """Labs, vitals, diagnoses and documents around one episode. Uses its own
    random stream so the visit notes stay exactly as before."""
    labs, vitals, diags, docs, reports = out
    cid, lid = cl.clinic_id, where.local_id

    def rid(k):
        ids[k] = ids.get(k, 0) + 1
        return f"{k}{ids[k]:06d}"

    def chance(term):
        return RECORD_BACKGROUND[term] + (product.record_excess.get(term, 0.0) if product else 0.0)

    # index visit: weight, temperature, sometimes baseline bloodwork
    vitals.append(Vital(cid, lid, rid("W"), day.isoformat(), "weight_kg", f"{base_kg:.1f}"))
    hot = r.random() < RECORD_BACKGROUND["Pyrexia"]
    vitals.append(Vital(cid, lid, rid("T"), day.isoformat(), "temp_c",
                        f"{r.uniform(39.8, 40.6) if hot else r.uniform(38.0, 39.2):.1f}"))
    if r.random() < 0.3:
        base = {t for t in RECORD_BACKGROUND if t not in ("Weight loss", "Pyrexia")
                and r.random() < RECORD_BACKGROUND[t]}
        for t in _panel(r, base):
            labs.append(LabResult(cid, lid, rid("L"), day.isoformat(), *t))
    # follow-up: weight, temperature, bloodwork (more often when monitoring a drug)
    lost = r.random() < chance("Weight loss")
    kg = base_kg * (r.uniform(0.80, 0.88) if lost else r.uniform(0.97, 1.03))
    vitals.append(Vital(cid, lid, rid("W"), fday.isoformat(), "weight_kg", f"{kg:.1f}"))
    fever = r.random() < chance("Pyrexia")
    vitals.append(Vital(cid, lid, rid("T"), fday.isoformat(), "temp_c",
                        f"{r.uniform(39.8, 40.6) if fever else r.uniform(38.0, 39.2):.1f}"))
    if r.random() < (0.6 if product else 0.35):
        abnormal = {t for t in RECORD_BACKGROUND if t not in ("Weight loss", "Pyrexia")
                    and r.random() < chance(t)}
        for t in _panel(r, abnormal):
            labs.append(LabResult(cid, lid, rid("L"), fday.isoformat(), *t))
    # problem list entry for some follow-ups with signs
    if present and r.random() < 0.3:
        word = EVENTS_BY_PT[present[0]].lexicon[0]
        diags.append(Diagnosis(cid, lid, rid("D"), fday.isoformat(),
                               r.choice([f"Suspected adverse drug reaction: {word}",
                                         f"{word.capitalize()}, under investigation"])))
    # referral letter for neuro signs (full of identities, to be redacted)
    if product and ("Seizure" in present or "Ataxia" in present):
        word = EVENTS_BY_PT["Seizure" if "Seizure" in present else "Ataxia"].lexicon[0]
        docs.append(Document(cid, lid, rid("R"), fday.isoformat(), "referral",
                             f"Referral from {cl.name}. Patient {pet.name} ({pet.breed}), owner "
                             f"{owner.first} {owner.last}, {owner.phone}. Presenting with {word} "
                             f"that began after {product.name}. Please assess."))
    # callback a few days after a new medicine
    if product and r.random() < 0.3:
        cday = day + timedelta(days=r.randint(2, 5))
        if cday < fday:
            sign = [p for p in present if r.random() < 0.5]
            said = (f"owner says {pet.name} {_event_clause(r, sign[0], 0)[0]}" if sign
                    else f"owner says {pet.name} is doing well on {product.name}")
            docs.append(Document(cid, lid, rid("C"), cday.isoformat(), "callback",
                                 f"Callback re {product.name}: {said}."))
    # the owner app: some owners (and a few sitters they invite) report from home
    if product and r.random() < 0.12:
        rday = day + timedelta(days=r.randint(2, 9))
        if rday < fday:
            sitter = r.random() < 0.2
            sign = [p for p in present if r.random() < 0.6]
            text = (f"{pet.name} {_event_clause(r, sign[0], 0)[0]} since the {product.name} dose."
                    if sign else f"{pet.name} is doing fine, no problems so far.")
            reports.append({"clinic_id": cid, "local_patient_id": lid, "owner_contact": owner.email,
                            "role": "sitter" if sitter else "owner",
                            "contact": f"sitter.{owner.owner_id.lower()}@example.net" if sitter else owner.email,
                            "date": rday.isoformat(), "text": text,
                            "weight_kg": round(kg, 1) if r.random() < 0.3 else None})


def generate(seed: int = 7, n_patients: int = 1600, hard_rate: float = 0.12) -> Dataset:
    r = random.Random(seed)

    clinics: list[Clinic] = []
    for i, (name, (city, st, region)) in enumerate(zip(CLINIC_NAMES, CITIES)):
        vets = r.sample(VET_LAST, k=2)
        clinics.append(Clinic(f"C{i + 1}", name, f"{_address(r)}, {city}, {st}",
                              city, st, region, vets))

    owners: list[Owner] = []
    patients: list[Patient] = []
    visits: list[Visit] = []
    admins: list[Administration] = []
    truth: dict[str, list[str]] = {}
    vcount = 0
    used_names: set[tuple[str, str]] = set()

    def new_visit_id() -> str:
        nonlocal vcount
        vcount += 1
        return f"V{vcount:06d}"

    prod_weights = [p.weight for p in PRODUCTS]
    r2 = random.Random(seed * 7919 + 1)        # separate stream for the other record areas
    r3 = random.Random(seed * 104729 + 3)   # co-medication: own stream, the rest of the data is unchanged
    rec_ids: dict[str, int] = {}
    labs: list = []
    vitals: list = []
    diags: list = []
    docs: list = []
    reports: list = []

    for pi in range(n_patients):
        clinic = r.choice(clinics)
        while True:
            first, last = r.choice(FIRST), r.choice(LAST)
            if (first, last) not in used_names or len(used_names) > 500:
                used_names.add((first, last))
                break
        owner = Owner(f"O{pi + 1:05d}", first, last, _phone(r),
                      f"{first.lower()}.{last.lower()}{r.randint(1, 99)}@example.com",
                      f"{_address(r)}, {clinic.city}, {clinic.state}")
        owners.append(owner)
        chip = f"985{r.randint(10**11, 10**12 - 1)}" if r.random() < 0.8 else None
        birth = START - timedelta(days=r.randint(365, 365 * 13))
        pet = Patient(clinic.clinic_id, f"{clinic.clinic_id}-P{pi + 1:05d}", owner.owner_id,
                      r.choice(PET), "Canine", r.choice(BREEDS), r.choice(["MN", "FS", "M", "F"]),
                      birth.isoformat(), chip)
        patients.append(pet)

        # ~8% of microchipped patients also visit a second clinic (tests cross-clinic linkage)
        second: Patient | None = None
        if chip and r.random() < 0.08:
            other = r.choice([c for c in clinics if c.clinic_id != clinic.clinic_id])
            second = Patient(other.clinic_id, f"{other.clinic_id}-P{pi + 1:05d}X",
                             owner.owner_id, pet.name, pet.species, pet.breed, pet.sex,
                             pet.birthdate, chip)
            patients.append(second)

        base_kg = round(r2.uniform(5, 40), 1)
        n_episodes = r.choice([1, 1, 2, 2, 3])
        day = START + timedelta(days=r.randint(0, 200))
        for ep in range(n_episodes):
            where, cl = (second, next(c for c in clinics if c.clinic_id == second.clinic_id)) \
                if (second and ep == n_episodes - 1) else (pet, clinic)
            vet = r.choice(cl.vets)
            exposed = r.random() < 0.65
            product = r.choices(PRODUCTS, weights=prod_weights)[0] if exposed else None

            # ---- index visit -------------------------------------------------
            iv = new_visit_id()
            complaint = {
                "Osteoarthritis pain": "stiffness when rising and reluctance on stairs",
                "Flea and tick prevention": "routine wellness and parasite prevention",
                "Atopic dermatitis": "chronic atopic dermatitis, licking paws",
            }.get(product.indication if product else "", "routine wellness exam")
            lines = [
                f"{cl.name} | Seen {_fmt(day)} | Dr. {vet}",
                f"S: {pet.name} ({pet.breed}) presented by owner {owner.first} {owner.last} "
                f"for {complaint}.",
                f"O: T 101.{r.randint(0, 9)}F, HR {r.randint(80, 130)}, BCS {r.randint(4, 7)}/9. "
                f"Microchip {chip} scanned." if chip else
                f"O: T 101.{r.randint(0, 9)}F, HR {r.randint(80, 130)}, BCS {r.randint(4, 7)}/9.",
                "A: Stable.",
            ]
            if product:
                lot = r.choice(product.lots)
                lines.append(f"P: Started {product.name} ({product.route.split(' (')[0].lower()}). "
                             f"Lot {lot}. Advised owner to monitor for vomiting, lethargy or "
                             f"changes in behaviour and call if concerned.")
                admins.append(Administration(cl.clinic_id, where.local_id, iv, product.name, lot,
                                             day.isoformat()))
                # some animals get a second medicine at the same visit
                co = r3.choice([p for p in PRODUCTS if p.name != product.name]) if r3.random() < 0.18 else None
                if co:
                    co_lot = r3.choice(co.lots)
                    lines.append(f"Also started {co.name} ({co.route.split(' (')[0].lower()}). Lot {co_lot}.")
                    admins.append(Administration(cl.clinic_id, where.local_id, iv, co.name, co_lot,
                                                 day.isoformat()))
            else:
                co = None
                lines.append("P: Continue current care. Recheck in 2-4 weeks.")
            if r.random() < 0.5:
                lines.append(f"Owner phone {owner.phone}; email summary to {owner.email}.")
            visits.append(Visit(iv, cl.clinic_id, where.local_id, day.isoformat(), vet,
                                "\n".join(lines)))
            truth[iv] = []

            # ---- follow-up visit --------------------------------------------
            gap = r.randint(7, 28)
            fday = day + timedelta(days=gap)
            fv = new_visit_id()
            present: list[str] = []
            for ev in EVENTS:
                p = ev.background * BREED_RISK.get(pet.breed, {}).get(ev.preferred, 1.0) \
                    + (product.excess.get(ev.preferred, 0.0) if product else 0.0) \
                    + (co.excess.get(ev.preferred, 0.0) if co else 0.0)
                if r.random() < p:
                    present.append(ev.preferred)

            s_lines = []
            for pt in present:
                clause, _hard = _event_clause(r, pt, hard_rate)
                onset = r.randint(1, max(1, gap - 1))
                if product and r.random() < 0.6:
                    s_lines.append(f"Owner {owner.first} reports {pet.name} {clause} since the "
                                   f"{product.name} dose, starting about {onset} days after.")
                else:
                    s_lines.append(f"{pet.name} {clause} over the past {onset} days.")
            if not s_lines:
                s_lines.append(f"Owner reports {pet.name} is doing well at home.")
            flines = [
                f"{cl.name} | Seen {_fmt(fday)} | Dr. {vet}",
                "S: Recheck. " + " ".join(s_lines),
                *_distractors(r, set(present)),
                f"O: T 101.{r.randint(0, 9)}F, HR {r.randint(80, 130)}.",
            ]
            if "Seizure" in present or ("Ataxia" in present and r.random() < 0.5):
                flines.append(f"Referred to Dr. {r.choice(VET_LAST)} at {r.choice(REFERRALS)} "
                              f"for neuro workup.")
            if r.random() < 0.3:
                flines.append(f"Owner lives at {owner.address}; prefers calls at {owner.phone}.")
            flines.append("P: Recheck as needed.")
            visits.append(Visit(fv, cl.clinic_id, where.local_id, fday.isoformat(), vet,
                                "\n".join(flines)))
            truth[fv] = present
            _records_for_episode(r2, rec_ids, where, cl, pet, owner, product, day, fday, present,
                                 base_kg, (labs, vitals, diags, docs, reports))

            day = fday + timedelta(days=r.randint(35, 160))
            if day > END:
                break

    return Dataset(clinics, owners, patients, visits, admins, truth, labs=labs, vitals=vitals,
                   diagnoses=diags, documents=docs, linked_reports=reports)


def write(ds: Dataset, out_dir: Path) -> None:
    """Write a PIMS-style export (one JSON file per table) plus ground truth."""
    out_dir.mkdir(parents=True, exist_ok=True)
    for name in ("clinics", "owners", "patients", "visits", "administrations",
                 "labs", "vitals", "diagnoses", "documents"):
        rows = [asdict(x) for x in getattr(ds, name)]
        (out_dir / f"{name}.json").write_text(json.dumps(rows, indent=1))
    (out_dir / "truth.json").write_text(json.dumps(ds.truth))
    # Not part of the practice-software export: what owners sent through the app.
    (out_dir / "owner_app_reports.json").write_text(json.dumps(ds.linked_reports, indent=1))


def load(in_dir: Path) -> Dataset:
    def rows(name, cls):
        return [cls(**x) for x in json.loads((in_dir / f"{name}.json").read_text())]

    def opt(name, cls):
        return rows(name, cls) if (in_dir / f"{name}.json").exists() else []

    extra = in_dir / "owner_app_reports.json"
    return Dataset(rows("clinics", Clinic), rows("owners", Owner), rows("patients", Patient),
                   rows("visits", Visit), rows("administrations", Administration),
                   json.loads((in_dir / "truth.json").read_text()),
                   labs=opt("labs", LabResult), vitals=opt("vitals", Vital),
                   diagnoses=opt("diagnoses", Diagnosis), documents=opt("documents", Document),
                   linked_reports=json.loads(extra.read_text()) if extra.exists() else [])
