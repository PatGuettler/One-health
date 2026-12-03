"""Controlled vocabularies for the demo.

All product names are FICTIONAL. They represent real drug classes so the demo
looks realistic, but no real product is implied to have any safety signal.

Event terms are VeDDRA-style (low-level term -> preferred term -> system organ
class) and are illustrative only; production will use the official VeDDRA
terminology published by the EMA.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Product:
    name: str
    drug_class: str
    route: str
    indication: str
    weight: float  # how often it is chosen in synthetic episodes
    # Excess probability (on top of background) that an exposed animal shows
    # each event in the follow-up window. This is the "true" signal the demo
    # should recover. Empty = no signal (a negative control).
    excess: dict[str, float] = field(default_factory=dict)
    lots: tuple[str, ...] = ()


PRODUCTS: list[Product] = [
    Product(
        name="Flexumab",
        drug_class="Anti-NGF monoclonal antibody",
        route="Subcutaneous injection (monthly)",
        indication="Osteoarthritis pain",
        weight=0.26,
        excess={"Ataxia": 0.045, "Polyuria/polydipsia": 0.05},
        lots=("FX2401", "FX2407", "FX2502"),
    ),
    Product(
        name="Meloxa",
        drug_class="NSAID (oral)",
        route="Oral (daily)",
        indication="Osteoarthritis pain",
        weight=0.22,
        excess={"Vomiting": 0.08, "Diarrhoea": 0.06, "Inappetence": 0.04},
        lots=("ML1133", "ML1190", "ML1204"),
    ),
    Product(
        name="Tickguard",
        drug_class="Isoxazoline ectoparasiticide",
        route="Oral chewable (monthly)",
        indication="Flea and tick prevention",
        weight=0.22,
        excess={"Seizure": 0.02, "Ataxia": 0.015},
        lots=("TG0912", "TG0950", "TG1001"),
    ),
    Product(
        name="Itchstop",
        drug_class="JAK inhibitor",
        route="Oral (daily)",
        indication="Atopic dermatitis",
        weight=0.15,
        excess={"Vomiting": 0.04, "Lethargy": 0.04},
        lots=("IS3301", "IS3342", "IS3390"),
    ),
    Product(
        name="Dermumab",
        drug_class="Anti-IL-31 monoclonal antibody",
        route="Subcutaneous injection (monthly)",
        indication="Atopic dermatitis",
        weight=0.15,
        excess={},  # negative control: should NOT be flagged
        lots=("DM7710", "DM7755", "DM7801"),
    ),
]

PRODUCTS_BY_NAME = {p.name.lower(): p for p in PRODUCTS}


@dataclass(frozen=True)
class EventTerm:
    preferred: str  # VeDDRA-style preferred term
    soc: str  # system organ class
    background: float  # probability in any ~30-day follow-up window
    lexicon: tuple[str, ...]  # what the rule-based extractor recognises
    clauses: tuple[str, ...]  # how synthetic notes describe the event
    hard_clauses: tuple[str, ...] = ()  # phrasings NOT in the lexicon (recall gap)


EVENTS: list[EventTerm] = [
    EventTerm(
        "Vomiting", "Digestive tract disorders", 0.03,
        ("vomiting", "vomited", "vomits", "throwing up", "threw up", "emesis"),
        ("has vomited {n} times", "has been throwing up", "had an episode of emesis",
         "started vomiting"),
        ("brought up her breakfast twice",),
    ),
    EventTerm(
        "Diarrhoea", "Digestive tract disorders", 0.03,
        ("diarrhea", "diarrhoea", "loose stool", "loose stools", "soft stool", "soft stools"),
        ("has had diarrhea", "has had loose stools", "has had soft stool for {n} days"),
        ("has had an upset tummy with runny poop",),
    ),
    EventTerm(
        "Inappetence", "General signs or symptoms", 0.02,
        ("inappetence", "inappetent", "decreased appetite", "reduced appetite",
         "not eating well", "not been eating well", "anorexia", "anorexic"),
        ("has been inappetent", "has had a decreased appetite", "has not been eating well"),
        ("is leaving half his food",),
    ),
    EventTerm(
        "Lethargy", "General signs or symptoms", 0.02,
        ("lethargy", "lethargic", "low energy", "quieter than usual"),
        ("has been lethargic", "has had low energy", "has been quieter than usual"),
        ("just wants to sleep all day",),
    ),
    EventTerm(
        "Ataxia", "Neurological disorders", 0.003,
        ("ataxia", "ataxic", "wobbly", "unsteady on", "incoordination"),
        ("has been wobbly on the hind limbs", "appears ataxic", "has been unsteady on his feet"),
        ("keeps losing his footing and stumbling",),
    ),
    EventTerm(
        "Seizure", "Neurological disorders", 0.003,
        ("seizure", "seizures", "seizure-like", "fitting", "convulsion", "convulsions"),
        ("had a seizure", "had two seizure-like episodes", "was found fitting"),
        (),
    ),
    EventTerm(
        "Polyuria/polydipsia", "Renal and urinary disorders", 0.01,
        ("pu/pd", "polyuria", "polydipsia", "increased thirst", "drinking more",
         "urinating more"),
        ("has been drinking more and urinating more", "shows PU/PD", "has increased thirst"),
        ("keeps emptying the water bowl",),
    ),
    EventTerm(
        "Lameness", "Musculoskeletal disorders", 0.03,
        ("lameness", "lame", "limping", "limp"),
        ("has been limping on the left hind", "is lame on the right fore", "shows lameness"),
        (),
    ),
    EventTerm(
        "Pruritus", "Skin and appendages disorders", 0.03,
        ("pruritus", "pruritic", "itchy", "itching", "scratching more"),
        ("has been itchy", "has been scratching more", "is pruritic"),
        (),
    ),
]

EVENTS_BY_PT = {e.preferred: e for e in EVENTS}

# Words that negate or hypothesise an event within the same clause.
NEGATION_CUES = (
    "no ", "not ", "denies", "denied", "without", "negative for", "absence of",
    "resolved", "none since", "no further",
)
HYPOTHETICAL_CUES = (
    "monitor for", "watch for", "if ", "possible side effects", "risk of",
    "discussed", "advised owner", "call if",
)
HISTORICAL_CUES = (
    "history of", "hx of", "previously", "as a puppy", "years ago", "prior to starting",
)
TEMPORAL_CUES = ("since", "after", "following", "started", "post-", "days after", "after the")

BREEDS = [
    "Labrador Retriever", "Golden Retriever", "German Shepherd", "French Bulldog",
    "Beagle", "Border Collie", "Boxer", "Dachshund", "Mixed breed", "Shih Tzu",
    "Australian Shepherd", "Cavalier King Charles Spaniel",
]
