"""Build the public animal-medicine lookup from every FDA animal adverse-event report.

    python scripts/fetch_fda_bulk.py          # download + compact (~225 MB of zips)
    python scripts/build_fda_owner_data.py    # -> site/owners/data/index.json + <species>.json

Source: U.S. FDA Center for Veterinary Medicine adverse event reports (openFDA
bulk download, public domain). All species, all years, all reactions.

Everything published is a total. Any count under MIN_CELL is dropped. Patterns
compare *shares of reports* (no denominators exist in spontaneous reports):

* medicine view: share of a medicine's reports that mention a sign vs the share
  among all other reports for that species (proportional reporting ratio);
* sign view: breeds and medicines that make up a bigger share of reports with
  the sign than of all reports for that species.

A pattern is flagged only if the ratio is >= MIN_RATIO and its 95% lower bound > 1.
"""

from __future__ import annotations

import gzip
import json
import math
import re
import sys
import time
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from fda_normalize import normalize  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
BULK = ROOT / ".fda-bulk"
OUT = ROOT / "site" / "owners" / "data"
MIN_CELL = 11
MIN_RATIO = 1.5
MIN_MED_REPORTS = 40      # medicines listed per species
MIN_TERM_REPORTS = 25     # detailed FDA terms listed per species
MIN_BREED_REPORTS = 200   # breeds compared per species
YEARS = list(range(2006, 2027))

# ----------------------------------------------------------------- species
SPECIES = [  # id, label, plural, FDA species values, words owners use
    ("dog", "Dog", "dogs", {"Dog", "Other Canids", "Wolf"}, ["dog", "dogs", "puppy", "puppies", "pup"]),
    ("cat", "Cat", "cats", {"Cat"}, ["cat", "cats", "kitten", "kittens", "kitty"]),
    ("horse", "Horse", "horses", {"Horse", "Donkey", "Mule", "Other Equids"},
     ["horse", "horses", "pony", "foal", "mare", "gelding", "stallion", "donkey", "mule"]),
    ("cattle", "Cattle", "cattle", {"Cattle", "Buffalo", "Bison", "Other Bovine"},
     ["cow", "cows", "cattle", "calf", "calves", "heifer", "steer", "bull", "dairy"]),
    ("pig", "Pig", "pigs", {"Pig", "Other Porcine"}, ["pig", "pigs", "piglet", "hog", "sow", "swine"]),
    ("sheep-goat", "Sheep & goat", "sheep and goats", {"Sheep", "Goat"}, ["sheep", "lamb", "ewe", "goat", "goats", "kid"]),
    ("poultry", "Poultry", "poultry", {"Chicken", "Turkey", "Quail", "Duck", "Goose", "Pheasant", "Partridge", "Ostrich"},
     ["chicken", "chickens", "hen", "hens", "turkey", "duck", "goose", "quail", "pheasant", "poultry"]),
    ("rabbit", "Rabbit", "rabbits", {"Rabbit"}, ["rabbit", "rabbits", "bunny"]),
    ("ferret", "Ferret", "ferrets", {"Ferret"}, ["ferret", "ferrets"]),
    ("small-pet", "Small pet", "small pets", {"Guinea Pig", "Rat", "Mouse", "Other Rodents", "Hamster", "Gerbil", "Chinchilla", "Hedgehog", "Dormouse"},
     ["guinea pig", "rat", "mouse", "hamster", "gerbil", "chinchilla", "hedgehog"]),
    ("bird", "Pet bird", "pet birds", {"Other Birds", "Parrot", "Cockatiel", "Budgerigar", "Canary", "Macaw", "Parakeet", "Pigeon", "Turtle dove"},
     ["bird", "parrot", "cockatiel", "budgie", "parakeet", "canary", "macaw", "pigeon"]),
    ("fish", "Fish & aquatic", "fish and aquatic animals", {"Fish", "Crustacea", "Cephalopoda"}, ["fish", "koi", "goldfish", "shrimp"]),
    ("reptile", "Reptile & amphibian", "reptiles and amphibians", {"Turtle", "Snake", "Other Reptiles", "Frog", "Lizard", "Tortoise", "Iguana", "Other Amphibians"},
     ["turtle", "tortoise", "snake", "lizard", "gecko", "iguana", "frog", "reptile"]),
    ("camelid", "Alpaca & llama", "alpacas and llamas", {"Alpaca", "Llama", "Camel", "Other Camelids"}, ["alpaca", "llama", "camel"]),
    ("wild", "Wildlife & zoo", "wild and zoo animals",
     {"Tiger", "Lion", "Cougar", "Bobcat", "Lynx", "Jaguar", "Leopard", "Bear", "Panda", "Fox", "Deer", "Other Deer",
      "White tailed deer", "Red Deer", "Moose", "Reindeer", "Other Cervids", "Monkey", "Primate", "Chimpanzee",
      "Prosimian", "Marsupial", "Raccoon", "Skunk", "Beaver", "Squirrel", "Bat", "Whale", "Other marine mammal",
      "Other Mustelids", "Eagle", "Owl", "Crow", "Starling"},
     ["deer", "monkey", "tiger", "lion", "bear", "fox", "raccoon", "zoo", "wildlife", "wild animal"]),
    ("other", "Other animals", "other animals", {"Other", "Other Mammals", "Spider"}, []),
    ("human", "People exposed", "people exposed to animal medicines", {"Human"},
     ["i ", "me", "myself", "my hand", "my skin", "my eye", "human", "person", "child", "my son", "my daughter"]),
]
ALL = ("all", "All animals", "animals", None, [])
SP_OF = {v: s[0] for s in SPECIES for v in s[3]}

# ----------------------------------------------------------------- owner-level signs
# id, label, regex over FDA (VeDDRA) term names, phrases owners type
GROUPS = [
    ("vomiting", "Vomiting", r"vomit|emesis|regurgitat|retching|gagging",
     ["vomiting", "vomit", "vomited", "throwing up", "threw up", "throws up", "puking", "puke", "sick up", "retching", "gagging"]),
    ("diarrhea", "Diarrhea", r"diarrh|loose stool|mucous stool|haematochezia|blood in faeces",
     ["diarrhea", "diarrhoea", "loose stool", "loose stools", "runny poop", "runny stool", "the runs", "scours"]),
    ("not-eating", "Not eating", r"anorexia|not eating|appetite|inappetence",
     ["not eating", "won't eat", "wont eat", "off food", "off his food", "off her food", "no appetite",
      "not hungry", "stopped eating", "refusing food", "off feed"]),
    ("not-drinking", "Not drinking", r"not drinking|adipsia|decreased drinking", ["not drinking", "won't drink", "stopped drinking"]),
    ("low-energy", "Low energy or weak", r"lethargy|depression|weakness|tiredness|listless|malaise|decreased activity|sleepiness|not himself",
     ["lethargic", "lethargy", "tired", "low energy", "no energy", "sluggish", "sleeping a lot", "weak", "depressed",
      "not himself", "not herself", "listless"]),
    ("seizure", "Seizures", r"seizure|convulsion|paddling", ["seizure", "seizures", "seizing", "fit", "fits", "convulsing", "convulsions"]),
    ("wobbly", "Wobbly or unsteady", r"ataxia|stumbl|staggering|wobbl|unsteady|balance|incoordination|falling|gait",
     ["wobbly", "stumbling", "unsteady", "falling over", "can't walk straight", "off balance", "staggering", "ataxia", "drunk"]),
    ("shaking", "Shaking or trembling", r"tremor|trembl|shaking|twitch|shivering",
     ["shaking", "trembling", "shivering", "tremors", "tremor", "twitching", "shakes"]),
    ("collapse", "Collapse or can't stand", r"collapse|recumbency|unable to (stand|rise|walk)|loss of consciousness|unresponsive|syncope|down",
     ["collapsed", "collapse", "can't stand", "cant stand", "can't get up", "went down", "is down", "cow down", "down cow", "downer", "fainted", "unresponsive"]),
    ("behavior", "Behavior change", r"behaviou?r|hyperactiv|aggress|vocalis|agitation|anxiety|restless|confusion|disorientation|hiding|pacing|crying|apprehension|staring",
     ["acting weird", "acting strange", "behavior", "behaviour", "aggressive", "biting", "hyper", "restless", "anxious",
      "confused", "crying", "whining", "howling", "hiding", "pacing", "agitated"]),
    ("itching", "Itching", r"prurit|itch|scratch|licking|grooming|self trauma",
     ["itchy", "itching", "scratching", "licking paws", "chewing paws", "licking", "over grooming", "overgrooming"]),
    ("skin", "Skin redness, rash or sores", r"erythema|rash|dermatitis|skin (lesion|sore|scab|disorder|hyperaemia)|reddening|crust|pyoderma|hot spot|scab",
     ["red skin", "rash", "redness", "sores", "scabs", "skin irritation", "hot spot", "burn", "blisters"]),
    ("hair-loss", "Hair loss", r"alopecia|hair loss", ["hair loss", "losing hair", "bald", "bald spot", "fur falling out", "fur loss"]),
    ("site", "Reaction where applied or injected", r"application site|injection site",
     ["where i put it", "where it was applied", "where i applied it", "where we applied it", "where it was put",
      "after injection", "after the injection", "after the shot", "where the shot", "application site", "injection site", "lump where", "swelling where",
      "spot where", "at the injection"]),
    ("allergy", "Allergic reaction (face swelling, hives)", r"facial (swelling|oedema)|hives|urticaria|anaphyla|allergic|hypersensitivity",
     ["swollen face", "face swelling", "facial swelling", "hives", "welts", "allergic reaction", "allergic", "anaphylaxis"]),
    ("swelling", "Swelling or lump", r"swelling|lump|oedema|mass|abscess", ["swelling", "swollen", "lump", "bump", "abscess"]),
    ("thirst", "Drinking or peeing more", r"polydipsia|polyuria|drinking a lot|frequent urination|decreased urine concentration",
     ["drinking a lot", "drinking more", "very thirsty", "thirsty", "peeing a lot", "urinating a lot", "peeing more"]),
    ("urine", "Peeing problems", r"urinary|urination|haematuria|blood in urine|dysuria|strangur|discoloured urine|incontinence",
     ["straining to pee", "can't pee", "not peeing", "blood in urine", "peeing blood", "peeing in the house",
      "leaking urine", "incontinent", "peeing in the house"]),
    ("breathing", "Breathing problems or cough", r"dyspn|breath|respirat|cough|tachypn|polypn|apnoea|cyanosis|sneez|nasal discharge|pneumonia",
     ["breathing", "coughing", "cough", "wheezing", "sneezing", "short of breath", "breathing fast", "breathing hard"]),
    ("panting", "Panting", r"panting", ["panting", "pants"]),
    ("drooling", "Drooling", r"salivat|drool|foaming", ["drooling", "drool", "slobbering", "foaming"]),
    ("eyes", "Eye problems", r"eye|ocular|cornea|conjunctiv|blind|vision|mydriasis|pupil|nystagmus",
     ["eye", "eyes", "squinting", "blind", "can't see", "red eye", "eye discharge", "dilated pupils"]),
    ("ears", "Ear problems or hearing loss", r"ear |ear$|otitis|deaf|hearing|head tilt|head shake",
     ["ear", "ears", "deaf", "can't hear", "hearing", "head tilt", "head shaking"]),
    ("limping", "Limping or stiffness", r"lameness|limp|stiff|reluctant to move|walking difficulty|limb|joint|arthritis|musculoskeletal",
     ["limping", "limp", "lame", "stiff", "won't walk", "favoring a leg", "favouring a leg", "sore leg"]),
    ("belly", "Belly pain, bloating or colic", r"colic|abdominal|bloat|distension of abdomen|ascites|constipation|flatulence",
     ["belly pain", "stomach pain", "tummy", "bloated", "bloating", "colic", "colicky", "rolling", "constipated", "gassy"]),
    ("bleeding", "Bleeding or bruising", r"bleed|haemorrh|bruis|epistaxis|melaena|blood in vomit|tarry|anaemia|thrombocytopenia|platelet|pale mucous",
     ["bleeding", "bruising", "nosebleed", "black stool", "pale gums", "anemia", "anaemia"]),
    ("liver", "Liver problems", r"liver|hepat|alanine|aspartate|alkaline phosphatase|bilirubin|icterus|jaundice|gamma-glutamyl|bile acids",
     ["liver", "liver enzymes", "jaundice", "yellow gums", "yellow eyes", "alt"]),
    ("kidney", "Kidney problems", r"renal|kidney|creatinine|urea nitrogen|azotaemia|sdma|proteinuria",
     ["kidney", "kidneys", "renal", "creatinine"]),
    ("weight", "Weight loss", r"weight loss", ["weight loss", "losing weight", "skinny", "thin"]),
    ("fever", "Fever", r"fever|pyrexia|hyperthermia|elevated temperature", ["fever", "high temperature", "feverish"]),
    ("pregnancy", "Pregnancy, birth or fertility", r"abortion|stillbirth|infertil|pregnan|birth|dystocia|oestrus|estrus",
     ["pregnant", "pregnancy", "abortion", "miscarriage", "stillborn", "fertility", "in heat"]),
    ("milk", "Milk changes or residues", r"milk|mastitis|udder", ["milk", "udder", "mastitis"]),
    ("died", "Died or was euthanised", r"^death|cardiac arrest", ["died", "dead", "death", "passed away", "euthanised", "euthanized", "put down", "put to sleep"]),
    ("no-effect", "Didn't seem to work", r"lack of efficacy|ineffective",
     ["didn't work", "not working", "doesn't work", "isn't working", "still has fleas", "still has ticks",
      "heartworm positive", "no effect", "stopped working", "still itchy", "still scratching"]),
    ("dosing", "Wrong dose or accidental exposure", r"overdose|underdose|medication error|administration error|accidental exposure|dose omission|incorrect dose|intentional misuse|inappropriate site|interaction",
     ["overdose", "too much", "wrong dose", "double dose", "ate the whole", "got into", "accidentally", "by mistake"]),
    ("product", "Problem with the product itself", r"containers|tablets, abnormal|underfilling|product (problem|defect|label|syringe)|seal|caps,|vials,|tubes,|color, abnormal|odor|unpalatable|dispenser|closure|precipitate|contamination|appearance, abnormal|suspension, abnormal|solution, abnormal|hard, clumping|difficult",
     ["broken", "leaking", "damaged", "smells", "won't take it", "wont take it", "refuses the pill", "wrong color", "defective", "packaging"]),
]
GROUP_RE = [(g[0], re.compile(g[2], re.I)) for g in GROUPS]
PAIR_GROUPS = ["vomiting", "diarrhea", "not-eating", "not-drinking", "low-energy", "seizure", "wobbly", "shaking",
               "itching", "skin", "hair-loss", "breathing", "behavior", "limping", "collapse", "drooling", "urine", "thirst"]
SKIP_TERMS = re.compile(r"^(no sign|uncoded sign|unclassifiable adverse event|other abnormal test result nos)$", re.I)

# ----------------------------------------------------------------- medicines
# Brand examples (US) to help people search; the data itself has brand names masked.
BRANDS = {
    "fluralaner": ["Bravecto"], "afoxolaner": ["NexGard"], "sarolaner": ["Simparica", "Revolution Plus"],
    "lotilaner": ["Credelio"], "spinosad": ["Comfortis", "Trifexis"], "nitenpyram": ["Capstar"],
    "imidacloprid": ["Advantage", "Advantage Multi", "K9 Advantix", "Seresto"], "fipronil": ["Frontline"],
    "selamectin": ["Revolution"], "ivermectin": ["Heartgard", "Ivomec"], "milbemycin": ["Interceptor", "Sentinel"],
    "moxidectin": ["ProHeart", "Advantage Multi", "Quest"], "melarsomine": ["Immiticide", "Diroban"],
    "pyrantel": ["Heartgard Plus", "Strongid"], "praziquantel": ["Drontal", "Droncit"], "fenbendazole": ["Panacur", "Safe-Guard"],
    "carprofen": ["Rimadyl", "Novox", "Vetprofen"], "meloxicam": ["Metacam"], "deracoxib": ["Deramaxx"],
    "firocoxib": ["Previcox", "Equioxx"], "grapiprant": ["Galliprant"], "bedinvetmab": ["Librela"],
    "frunevetmab": ["Solensia"], "oclacitinib": ["Apoquel"], "ilunocitinib": ["Zenrelia"], "lokivetmab": ["Cytopoint"],
    "ciclosporin": ["Atopica"], "maropitant": ["Cerenia"], "trilostane": ["Vetoryl"], "pimobendan": ["Vetmedin"],
    "phenylpropanolamine": ["Proin"], "polysulfated glycosaminoglycan": ["Adequan"], "enrofloxacin": ["Baytril"],
    "cefovecin": ["Convenia"], "emodepside": ["Profender", "Centragard"], "eprinomectin": ["Eprinex", "LongRange", "Centragard"],
    "esafoxolaner": ["NexGard Combo"], "bexagliflozin": ["Bexacat"], "velagliflozin": ["Senvelgo"],
    "robenacoxib": ["Onsior"], "buprenorphine": ["Simbadol", "Zorbium"], "mirtazapine": ["Mirataz"],
    "methimazole": ["Felimazole"], "omeprazole": ["GastroGard", "UlcerGard"], "pergolide": ["Prascend"],
    "ceftiofur": ["Excede", "Naxcel", "Excenel"], "detomidine": ["Dormosedan"], "flunixin": ["Banamine"],
    "ponazuril": ["Marquis"], "clodronate": ["Osphos"], "tulathromycin": ["Draxxin"], "doramectin": ["Dectomax"],
    "sometribove": ["Posilac"], "monensin": ["Rumensin"], "tilmicosin": ["Micotil", "Pulmotil"],
    "ractopamine": ["Paylean", "Optaflexx"], "tylosin": ["Tylan"], "gamithromycin": ["Zactran"],
    "tildipirosin": ["Zuprevo"], "phenylbutazone": ["Bute"], "altrenogest": ["Regu-Mate"], "dexmedetomidine": ["Dexdomitor", "Sileo"],
    "insulin": ["Vetsulin", "ProZinc"], "mometasone": ["Mometamax", "Claro"], "terbinafine": ["Osurnia", "Claro"],
    "florfenicol": ["Nuflor", "Osurnia", "Claro"], "permethrin": ["K9 Advantix", "Vectra 3D"], "dinotefuran": ["Vectra"],
    "flumethrin": ["Seresto"], "amitraz": ["Preventic"], "lufenuron": ["Program", "Sentinel"], "clomipramine": ["Clomicalm"],
    "fluoxetine": ["Reconcile"], "levothyroxine": ["Thyro-Tabs"], "capromorelin": ["Entyce", "Elura"],
    "gabapentin": [], "tramadol": [], "prednisone": [], "prednisolone": [], "metronidazole": [], "doxycycline": [],
}
# Many flea/tick spot-ons and collars are EPA-registered pesticides; their reports go mostly to the EPA.
EPA_LIKELY = {"fipronil", "permethrin", "flumethrin", "pyriproxyfen", "methoprene", "etofenprox", "amitraz",
              "deltamethrin", "tetrachlorvinphos", "pyrethrins", "dinotefuran", "cyphenothrin", "imidacloprid",
              "piperonyl", "indoxacarb"}
# Fragments of vaccine / product names that are not ingredients.
NOT_INGREDIENT = {"canine", "feline", "bovine", "porcine", "equine", "recombinant", "strain", "infectious", "type",
                  "clos", "past", "modified", "killed", "ebht-", "eastern", "unspecified", "device", "respiratory",
                  "deletion", "mycoplasma", "clostridium", "mannheimia", "brsv", "portech", "gestyl", "pregnyl",
                  "live", "virus", "vaccine", "bacterin", "toxoid", "antigen", "serovar", "attenuated", "inactivated",
                  "adjuvanted", "chlamydophila", "panleukopenia", "calicivirus", "rhinotracheitis", "herpesvirus",
                  "coronavirus", "parainfluenza", "adenovirus", "western", "venezuelan", "encephalomyelitis",
                  "salmonella", "escherichia", "pasteurella", "haemophilus", "histophilus", "moraxella", "vibrio",
                  "campylobacter", "erysipelothrix", "lawsonia", "circovirus", "placebo", "water", "saline",
                  "excipient", "inactive", "ingredients", "product", "drug", "medication", "generic", "compound",
                  "compounded", "multiple", "various", "none", "pending", "test", "sample", "dogs", "cats"}
VACCINE_RE = re.compile(r"vaccin|bacterin|toxoid|virus|strain|killed|modified live|leptospir|clostrid|mannheim|"
                        r"pasteurell|bordetell|borrelia|distemper|parvo|calici|panleuk|rhinotrach|influenza|"
                        r"rabies|circovirus|mycoplasma|e\.? ?coli|salmonella|brsv|bvd|ibr|pi3", re.I)
MED_SYNONYMS = {"fenbendazol": "fenbendazole", "oxybendazole": "oxibendazole", "misoprostal": "misoprostol",
                "hyaluronate": "hyaluronic acid", "eprinex": "eprinomectin", "vitamin": "vitamins",
                "gonadotropin": "gonadotropin (hormone)", "momet": "mometasone", "mometa": "mometasone",
                "genta": "gentamicin", "orbiflox": "orbifloxacin", "posaco": "posaconazole", "posacon": "posaconazole",
                "galliprant": "grapiprant", "trazadone": "trazodone", "zolazapam": "zolazepam",
                "thiamazole": "methimazole", "imrab": "rabies vaccine", "dasuquin": "glucosamine",
                "sam-e": "s-adenosylmethionine", "denamarin": "s-adenosylmethionine", "probiotics": "probiotic",
                "recombitek": "other vaccine", "heartgard": "ivermectin", "interceptor": "milbemycin",
                "betamet": "betamethasone", "vetmedin": "pimobendan", "adequan": "polysulfated glycosaminoglycan",
                "phenylpropropanolamine": "phenylpropanolamine", "desoxycortone": "desoxycorticosterone",
                "tresaderm": "thiabendazole", "silver": "silver sulfadiazine", "apoquel": "oclacitinib",
                "rimadyl": "carprofen", "bravecto": "fluralaner", "nexgard": "afoxolaner", "simparica": "sarolaner",
                "revolution": "selamectin", "trifexis": "spinosad", "comfortis": "spinosad", "cytopoint": "lokivetmab",
                "cerenia": "maropitant", "convenia": "cefovecin", "metacam": "meloxicam", "previcox": "firocoxib",
                "proheart": "moxidectin", "frontline": "fipronil", "seresto": "imidacloprid", "librela": "bedinvetmab",
                "solensia": "frunevetmab", "credelio": "lotilaner", "sentinel": "milbemycin", "vetsulin": "insulin",
                "prozinc": "insulin", "clavamox": "amoxicillin", "baytril": "enrofloxacin", "atopica": "ciclosporin",
                "keppra": "levetiracetam", "senvelgo": "velagliflozin", "onsior": "robenacoxib", "benadryl": "diphenhydramine",
                "cosequin": "glucosamine", "proin": "phenylpropanolamine", "imidacolprid": "imidacloprid", "incurin": "estriol",
                "methylprednisone": "methylprednisolone", "clostr": "clostridial vaccine", "acetylsalicylic": "aspirin",
                "trizedta": "edta", "banamine": "flunixin", "entyce": "capromorelin", "elura": "capromorelin",
                "drontal": "praziquantel", "lasix": "furosemide", "thiostrpton": "thiostrepton", "traimcinolone": "triamcinolone",
                "purevax": "other vaccine", "vetprofen": "carprofen", "benazapril": "benazepril", "dhpp": "distemper/parvo vaccine",
                "dhlpp": "distemper/parvo vaccine", "dappv": "distemper/parvo vaccine", "dappl": "distemper/parvo vaccine",
                "deramaxx": "deracoxib", "estrad": "estradiol", "felv": "feline leukemia vaccine", "chlorphenamine": "chlorpheniramine",
                "adenosylmethionine": "s-adenosylmethionine", "s-adenosyl-methionine": "s-adenosylmethionine",
                "s-adenosyl-methione": "s-adenosylmethionine", "panacur": "fenbendazole", "lepto": "leptospirosis vaccine",
                "vetoryl": "trilostane", "advantage": "imidacloprid", "pepcid": "famotidine", "vitmain": "vitamins",
                "fvrcp": "feline core vaccine (FVRCP)", "soloxine": "levothyroxine", "phenobarbitol": "phenobarbital",
                "buprenex": "buprenorphine", "immiticide": "melarsomine", "triheart": "ivermectin", "tri-heart": "ivermectin",
                "valium": "diazepam", "capstar": "nitenpyram", "dexmeditomidine": "dexmedetomidine", "bupivicaine": "bupivacaine",
                "carporfen": "carprofen", "zyrtec": "cetirizine", "chlorhexidene": "chlorhexidine", "meloxidyl": "meloxicam",
                "novox": "carprofen", "heartguard": "ivermectin", "iverhart": "ivermectin", "iverheart": "ivermectin",
                "dasequin": "glucosamine", "dasaquin": "glucosamine", "polymixin": "polymyxin", "mirtazipine": "mirtazapine",
                "torbugesic": "butorphanol", "acetylsalicyclic": "aspirin", "prozac": "fluoxetine", "selemectin": "selamectin",
                "mometamax": "mometasone", "tylan": "tylosin", "clortrimazole": "clotrimazole", "telazol": "tiletamine",
                "gentamycin": "gentamicin", "gentocin": "gentamicin", "thyro-tabs": "levothyroxine", "thyrotabs": "levothyroxine",
                "vectra": "dinotefuran", "bordatella": "bordetella vaccine", "pentoxyphylline": "pentoxifylline",
                "doxycyline": "doxycycline", "carafate": "sucralfate", "tumeric": "turmeric", "curcuma": "turmeric",
                "mirataz": "mirtazapine", "zorbium": "buprenorphine", "dexamethason": "dexamethasone", "nobivac": "other vaccine",
                "amoxicillin-clavulanic": "amoxicillin", "unasyn": "ampicillin", "miralax": "polyethylene glycol",
                "posatex": "posaconazole", "dexdomitor": "dexmedetomidine", "docp": "desoxycorticosterone",
                "semintra": "telmisartan", "loratidine": "loratadine", "l-lysine": "lysine", "polyethylene": "polyethylene glycol", "optimmune": "ciclosporin", "ursodeoxycholic": "ursodiol", "duoxo": "chlorhexidine", "tris-edta": "edta", "lactated": "lactated ringer's solution", "same": "s-adenosylmethionine"}
MULTI = {"flumethrin-imidacloprid": ["flumethrin", "imidacloprid"], "imidacloprid-pyriproxyfen": ["imidacloprid", "pyriproxyfen"],
         "imidacloprid-permethrin-pyriproxyfen": ["imidacloprid", "permethrin", "pyriproxyfen"],
         "nystatin-neomycin": ["nystatin", "neomycin"], "silybin-phosphatidylcholine": ["silybin"], "claro": ["florfenicol", "terbinafine", "mometasone"]}
VAGUE = {"flea", "tick", "anesthetic", "anesthesia", "antibiotic", "antibiotics", "prescription", "fish", "heartworm",
         "fluid", "fluids", "avocado", "allergy", "joint", "steroid", "steroids", "dewormer", "omega", "food",
         "subcutaneous", "immunotherapy", "dapp", "supplement", "supplements", "pain", "medicine", "shot", "shots",
         "treats", "treat", "shampoo", "chews", "worm", "wormer", "sedative", "sedation", "vaccines", "dental",
         "thyroid", "insecticide", "pesticide", "herbal", "homeopathic", "oil", "unk", "spot", "chewable",
         "fatty", "dish", "intravenous", "oxygen", "lactic", "lactate", "hydrogen", "hydrolyzed", "milk", "dimethyl",
         "dietary", "diet", "activated", "laser", "cough", "blood", "mineral", "antihistamine", "hypoallergenic", "acetic",
         "unsaponifiables", "ophytrium", "proviable", "vitamins", "multivitamin", "glycerin", "boric", "phenol", "aloe",
         "gluconate", "pectin", "kaolin", "dextrose", "enterococcus", "toluene", "n-methylpyrolidone",
         "minerals", "chemotherapy", "antifungal", "triple", "artificial", "anesthetics", "atlantic", "premise", "plasma",
         "cleanser", "whether", "pcmx", "crystalloid", "nacl", "chinese", "microchip", "animax", "chitosanide", "fortiflora",
         "nutraceutical", "divested", "heart", "pancreatic", "acupuncture", "soap", "antibacterial", "bbpi", "bone",
         "polysorbate", "nsaid", "urinary", "binder", "fragrance", "caduet", "multi-vitamin", "perna", "digestive",
         "noinformationsupplied", "lime", "natural", "appetite", "gastrointestinal", "alcohol", "anti-nausea", "welactin",
         "salmon", "decaffeinated", "carbonate", "trucan", "asit", "neopolydex", "phospholipid", "propectalin", "tris",
         "streptococcus", "coconut", "vitamin-mineral", "petrolatum", "haem", "ophiopogon", "follicle", "hemp", "n-butyl",
         "medications", "enema", "general", "anti-seizure", "anti-anxiety", "electrolytes", "amino", "baby", "antioxidants",
         "isopropyl", "deionized", "human", "parasite", "ceramides", "hypo", "herbals", "unspecifed", "buffered",
         "arthritis", "yunnan", "hyposensitization", "colloidal", "peppermint", "transdermal", "balanced", "manufacturer",
         "corticosteroid", "cephalosporin", "merial", "wet-milled", "support", "miconahex", "caninized", "squalane",
         "sorbitol", "fiber", "cannabis", "garlic", "isotonic", "citric", "immune", "anti-itch", "high-calorie", "emetic",
         "collagen", "zanthin", "biovaflex", "longum", "acidophilus", "herbs", "lambda-cyha", "betavet", "malic", "prebiotic",
         "sd-alcohol", "movoflex", "antidiarrheal", "cold", "apple", "concurrent", "sensitive", "royal", "hemoglobin",
         "therapeutic", "plasmalyte", "allergen-specific", "folic", "metabolic", "ethylene", "breaze", "suanovil",
         "dioctyl", "benzyl", "n-octyl", "lactobacillus", "bifidobacterium", "bacillus", "triz", "tri", "nystatin-neomycin",
         "skin", "somnus", "apos", "renal", "veterinary", "anti-inflammatory", "concomitant", "oatmeal", "essential",
         "green", "prebiotics", "nutritional", "antihistamines", "microorganisms", "kidney", "monoclonal", "edetate", "douxo", "silybin-phosphatidylcholine",
         "eicosapentaenoic", "docosahexaenoic", "trisilicate", "salicyloyl", "polyvinylpyrrolidone", "polyglactin"}


def med_names(raw_list: list[str]) -> set[str]:
    out = set()
    for raw in raw_list:
        if not isinstance(raw, str):
            continue
        low = raw.lower()
        if VACCINE_RE.search(low):
            specific = next((n for k, n in [("rabies", "rabies vaccine"), ("leptospir", "leptospirosis vaccine"),
                                            ("bordetell", "bordetella vaccine"), ("borrelia", "lyme vaccine"),
                                            ("lyme", "lyme vaccine"), ("influenza", "influenza vaccine"),
                                            ("distemper", "distemper/parvo vaccine"), ("parvo", "distemper/parvo vaccine"),
                                            ("panleuk", "feline core vaccine (FVRCP)"), ("calici", "feline core vaccine (FVRCP)"),
                                            ("rhinotrach", "feline core vaccine (FVRCP)"), ("leuk", "feline leukemia vaccine"),
                                            ("west nile", "west nile vaccine"), ("tetanus", "tetanus vaccine"),
                                            ("clostrid", "clostridial vaccine"), ("circovirus", "circovirus vaccine"),
                                            ("mannheim", "respiratory vaccine (cattle)"), ("brsv", "respiratory vaccine (cattle)"),
                                            ("bvd", "respiratory vaccine (cattle)"), ("ibr", "respiratory vaccine (cattle)")]
                             if k in low), "other vaccine")
            out.add(specific)
            continue
        for n in normalize(raw):
            for n in MULTI.get(n, [MED_SYNONYMS.get(n, n)]):
                if n in NOT_INGREDIENT or n in VAGUE or n.endswith("-"):
                    continue
                out.add(n)
    return out


def med_label(m: str) -> str:
    return m[0].upper() + m[1:]


# ----------------------------------------------------------------- breeds
BREED_NAMES = {
    "Retriever - Labrador": "Labrador Retriever", "Retriever - Golden": "Golden Retriever",
    "Shepherd Dog - German": "German Shepherd", "Terrier - Yorkshire": "Yorkshire Terrier",
    "Boxer (German Boxer)": "Boxer", "Dachshund (unspecified)": "Dachshund", "Shepherd Dog - Australian": "Australian Shepherd",
    "Terrier - Jack Russell": "Jack Russell Terrier", "Collie - Border": "Border Collie", "Spitz - German Pomeranian": "Pomeranian",
    "Spaniel - Cocker American": "American Cocker Spaniel", "Terrier - Bull - American Pit": "American Pit Bull Terrier",
    "Cattle Dog - Australian (blue heeler, red heeler, Queensland cattledog)": "Australian Cattle Dog",
    "Terrier - Boston": "Boston Terrier", "Poodle - Standard": "Standard Poodle", "Poodle - Miniature": "Miniature Poodle",
    "Poodle - Toy": "Toy Poodle", "Schnauzer - Miniature": "Miniature Schnauzer", "Bulldog - French": "French Bulldog",
    "Bulldog - English": "English Bulldog", "Spaniel - King Charles Cavalier": "Cavalier King Charles Spaniel",
    "Sheepdog - Shetland": "Shetland Sheepdog", "Terrier - West Highland White": "West Highland White Terrier",
    "Deutsche Dogge, Great Dane": "Great Dane", "Crossbred Canine/dog": "Mixed breed (dog)",
    "Belgian Shepherd Dog - Malinois": "Belgian Malinois", "Domestic Shorthair": "Domestic Shorthair",
    "Spaniel - Continental Toy (Papillon)": "Papillon", "Welsh Corgi - Pembroke": "Pembroke Welsh Corgi",
    "Mountain Dog - Bernese": "Bernese Mountain Dog", "Hungarian Short-haired Pointing Dog": "Vizsla",
    "Saint Bernard Dog": "Saint Bernard",
}
RENAME = {"Continental Toy Spaniel Papillon": "Papillon", "Hungarian Short-haired Pointing": "Vizsla",
          "American Eskimo Dog Spitz": "American Eskimo Dog", "Catahoula Leopard": "Catahoula Leopard Dog",
          "Bernese Mountain": "Bernese Mountain Dog", "Arab": "Arabian"}


ANIMAL_NAMES = {"Other Canids": "Other dog family", "Other Equids": "Other horse family", "White tailed deer": "White-tailed deer",
                "Other marine mammal": "Other marine mammals", "Budgerigar": "Budgie", "Crustacea": "Shrimp & crabs",
                "Cephalopoda": "Octopus & squid", "Prosimian": "Lemur & other prosimians", "Other Mustelids": "Other weasel family"}


def animal_label(v: str) -> str:
    v = ANIMAL_NAMES.get(v, v)
    return v[:6] + v[6:].lower() if v.startswith("Other ") else v


def breed_name(raw) -> str | None:
    if not isinstance(raw, str) or not raw.strip():
        return None
    if raw in BREED_NAMES:
        return BREED_NAMES[raw]
    low = raw.lower()
    if any(w in low for w in ("unknown", "unspecified", "(other)", "other)", "mixed (", "not specified")) or low in ("other", "dog", "cat"):
        return None
    m = re.match(r"Crossbred \w+/(\w+)", raw)
    if m:
        return f"Mixed breed ({m.group(1).lower()})"
    name = raw.split(" (")[0].strip()
    if " - " in name:
        name = " ".join(reversed([p.strip() for p in name.split(" - ")]))
    if name.endswith(" Dog") and not any(w in name for w in ("Mountain", "Cattle", "Eskimo", "Leopard", "Water")):
        name = name[:-4]
    if "Papillon" in name:
        name = "Papillon"
    return RENAME.get(name, name)


# ----------------------------------------------------------------- statistics
def ratio(a: int, n1: int, c: int, n0: int) -> tuple[float, float]:
    """Ratio of proportions a/n1 vs c/n0 and its lower 95% bound (log scale, 0.5 correction)."""
    if n1 <= 0 or n0 <= 0:
        return 0.0, 0.0
    a_, c_, n1_, n0_ = a + 0.5, c + 0.5, n1 + 0.5, n0 + 0.5
    rr = (a_ / n1_) / (c_ / n0_)
    se = math.sqrt(max(1 / a_ - 1 / n1_ + 1 / c_ - 1 / n0_, 0))
    return rr, math.exp(math.log(rr) - 1.96 * se)


def flag(rr: float, lo: float) -> bool:
    return lo > 1.0 and rr >= MIN_RATIO


def pct(a: int, b: int) -> float:
    return round(100 * a / b, 1) if b else 0.0


OUTCOMES = {"Recovered/Normal": "recovered", "Recovered with Sequela": "lasting", "Ongoing": "ongoing",
            "Died": "died", "Euthanized": "euthanised", "Outcome Unknown": "unknown"}


def outcome_of(os_: list) -> str:
    vals = {OUTCOMES.get(o, "unknown") for o in os_}
    for k in ("died", "euthanised", "lasting", "ongoing", "recovered"):
        if k in vals:
            return k
    return "unknown"


# ----------------------------------------------------------------- build
class Acc:
    def __init__(self):
        self.N = 0
        self.med = Counter(); self.sign = Counter(); self.med_sign = Counter(); self.breed = Counter()
        self.breed_sign = Counter(); self.out = Counter(); self.med_out = Counter(); self.sign_out = Counter()
        self.med_year = Counter(); self.year = Counter(); self.pair = Counter(); self.pair_med = Counter()
        self.pair_breed = Counter(); self.reporter = Counter(); self.med_rep = Counter()


def build() -> dict:
    meta = json.loads((BULK / "meta.json").read_text())
    accs = defaultdict(Acc)
    term_label: dict[str, str] = {}
    term_groups: dict[str, list[str]] = {}
    med_species = defaultdict(Counter)
    animal_n, animal_breeds = Counter(), defaultdict(Counter)   # by FDA species value
    t0 = time.time()
    for k, line in enumerate(gzip.open(BULK / "reports.jsonl.gz", "rt")):
        r = json.loads(line)
        sp = SP_OF.get(r.get("s"), "other") if r.get("s") else "unknown"
        terms = set()
        for t in r.get("rx") or []:
            if not isinstance(t, str) or SKIP_TERMS.match(t):
                continue
            tid = "t:" + t
            terms.add(tid)
            if tid not in term_groups:
                term_label[tid] = t
                term_groups[tid] = [g for g, rx in GROUP_RE if rx.search(t)]
        groups = {g for t in terms for g in term_groups[t]}
        signs = terms | groups
        meds = med_names([i for d in (r.get("d") or []) for i in (d.get("i") or [])])
        breeds = {b for b in (breed_name(x) for x in (r.get("br") or [])) if b}
        if r.get("s"):
            animal_n[r["s"]] += 1
            for b in breeds:
                animal_breeds[r["s"]][b] += 1
        year = (r.get("date") or "")[:4]
        oc = outcome_of(r.get("o") or [])
        rep = r.get("rep") or "Unknown"
        pairs = [a + "|" + b for a, b in combinations(sorted(g for g in groups if g in PAIR_GROUPS), 2)]
        targets = [sp] + ([] if sp == "human" else ["all"])
        for m in meds:
            med_species[m][sp] += 1
        for g in targets:
            A = accs[g]
            A.N += 1; A.out[oc] += 1; A.reporter[rep] += 1
            if year.isdigit():
                A.year[year] += 1
            for s in signs:
                A.sign[s] += 1; A.sign_out[(s, oc)] += 1
            for m in meds:
                A.med[m] += 1; A.med_out[(m, oc)] += 1; A.med_rep[(m, rep)] += 1
                if year.isdigit():
                    A.med_year[(m, year)] += 1
                for s in signs:
                    A.med_sign[(m, s)] += 1
                for p in pairs:
                    A.pair_med[(p, m)] += 1
            if g != "all":
                for b in breeds:
                    A.breed[b] += 1
                    for s in signs:
                        A.breed_sign[(b, s)] += 1
                    for p in pairs:
                        A.pair_breed[(p, b)] += 1
            for p in pairs:
                A.pair[p] += 1
        if k % 200000 == 0:
            print(f"  {k:,} reports ({time.time() - t0:.0f}s)", file=sys.stderr)

    species_meta = {s[0]: s for s in SPECIES}
    species_meta["all"] = ALL
    index = {"source": "U.S. FDA Center for Veterinary Medicine adverse event reports (openFDA)",
             "source_url": "https://open.fda.gov/apis/animalandveterinary/event/",
             "fda_export_date": meta["export_date"], "built": time.strftime("%Y-%m-%d"),
             "total_reports": meta["reports"], "min_cell": MIN_CELL, "min_ratio": MIN_RATIO,
             "groups": [{"id": g[0], "label": g[1], "phrases": g[3]} for g in GROUPS],
             "species": [], "medicines": {}}
    OUT.mkdir(parents=True, exist_ok=True)

    # medicines known anywhere: name -> species counts (published only above MIN_CELL)
    for m, c in med_species.items():
        shown = {s: n for s, n in c.items() if n >= MIN_CELL and s not in ("unknown", "other")}
        if sum(shown.values()) >= MIN_MED_REPORTS:
            index["medicines"][m] = {"label": med_label(m), "brands": BRANDS.get(m, []), "species": shown,
                                     "epa": m in EPA_LIKELY}

    for sid in ["all"] + [s[0] for s in SPECIES]:
        A = accs.get(sid)
        if not A or A.N < 50:
            continue
        _id, label, plural, _vals, words = species_meta[sid]
        N = A.N
        died_usual = A.out["died"] + A.out["euthanised"]

        def outcome_row(get, n):
            return {k: pct(get(k), n) for k in ("recovered", "lasting", "ongoing", "died", "euthanised", "unknown")}

        def breeds_for(sign_get, n_sign, n_hi=12, n_usual=10):
            rows = []
            for b, bt in A.breed.items():
                if bt < MIN_BREED_REPORTS:
                    continue
                c = sign_get(b)
                if c < MIN_CELL:
                    continue
                rr, lo = ratio(c, n_sign, bt - c, N - n_sign)
                rows.append({"breed": b, "reports": c, "share": pct(c, n_sign), "usual": pct(bt, N),
                             "ratio": round(rr, 2), "higher": flag(rr, lo)})
            hi = sorted((x for x in rows if x["higher"]), key=lambda x: -x["ratio"])[:n_hi]
            usual = sorted((x for x in rows if not x["higher"]), key=lambda x: -x["reports"])[:n_usual]
            return hi + usual

        def meds_for(med_get, n_sign, n_hi=12, n_common=6):
            rows = []
            for m, mt in A.med.items():
                if mt < MIN_MED_REPORTS or m not in index["medicines"]:
                    continue
                c = med_get(m)
                if c < MIN_CELL:
                    continue
                rr, lo = ratio(c, mt, n_sign - c, N - mt)
                rows.append({"m": m, "reports": c, "share": pct(c, n_sign), "usual": pct(mt, N),
                             "ratio": round(rr, 2), "more": flag(rr, lo)})
            hi = sorted((x for x in rows if x["more"]), key=lambda x: -x["ratio"])[:n_hi]
            common = sorted((x for x in rows if not x["more"]), key=lambda x: -x["reports"])[:n_common]
            return hi + common

        signs_out = []
        sign_ids = [g[0] for g in GROUPS] + sorted(t for t in A.sign if t.startswith("t:") and A.sign[t] >= MIN_TERM_REPORTS)
        for s in sign_ids:
            n = A.sign.get(s, 0)
            if n < MIN_CELL:
                continue
            died = A.sign_out[(s, "died")] + A.sign_out[(s, "euthanised")]
            entry = {"id": s, "reports": n, "per100": pct(n, N),
                     "died_pct": pct(died, n) if died >= MIN_CELL else None,
                     "meds": meds_for(lambda m, s=s: A.med_sign[(m, s)], n,
                                      *((12, 6) if not s.startswith("t:") else (8, 3)))}
            if s.startswith("t:"):
                entry["label"] = term_label[s]
                entry["groups"] = term_groups[s]
            if A.breed:
                entry["breeds"] = breeds_for(lambda b, s=s: A.breed_sign[(b, s)], n,
                                             *((12, 10) if not s.startswith("t:") else (8, 4)))
            signs_out.append(entry)

        pairs_out = {}
        for p, n in A.pair.items():
            if n < MIN_CELL:
                continue
            e = {"reports": n, "per100": pct(n, N), "meds": meds_for(lambda m, p=p: A.pair_med[(p, m)], n)}
            if A.breed:
                e["breeds"] = breeds_for(lambda b, p=p: A.pair_breed[(p, b)], n)
            pairs_out[p] = e

        meds_out = {}
        for m, mt in A.med.items():
            if mt < MIN_MED_REPORTS or m not in index["medicines"]:
                continue
            rows = []
            for s in sign_ids:
                c = A.med_sign[(m, s)]
                if c < MIN_CELL:
                    continue
                rr, lo = ratio(c, mt, A.sign[s] - c, N - mt)
                rows.append({"s": s, "reports": c, "per100": pct(c, mt), "usual": pct(A.sign[s] - c, N - mt),
                             "ratio": round(rr, 2), "more": flag(rr, lo)})
            groups_rows = [x for x in rows if not x["s"].startswith("t:")]
            term_rows = sorted((x for x in rows if x["s"].startswith("t:") and x["more"]), key=lambda x: -x["ratio"])[:15]
            m_died = A.med_out[(m, "died")] + A.med_out[(m, "euthanised")]
            meds_out[m] = {
                "reports": mt, "groups": sorted(groups_rows, key=lambda x: -x["per100"]), "terms": term_rows,
                "outcomes": outcome_row(lambda k, m=m: A.med_out[(m, k)], mt),
                "died_ratio": round(ratio(m_died, mt, died_usual - m_died, N - mt)[0], 2),
                "years": [A.med_year[(m, str(y))] if A.med_year[(m, str(y))] >= MIN_CELL else 0 for y in YEARS],
                "vet_pct": pct(A.med_rep[(m, "Veterinarian")], mt),
                "owner_pct": pct(A.med_rep[(m, "Animal Owner")], mt),
            }

        data = {"id": sid, "label": label, "plural": plural, "reports": N,
                "outcomes": outcome_row(lambda k: A.out[k], N), "years": YEARS,
                "signs": signs_out, "pairs": pairs_out, "meds": meds_out,
                "has_breeds": bool(A.breed),
                # every animal type in this group, and every breed reported for it
                "animals": [{"name": animal_label(v), "reports": animal_n[v],
                             "breeds": sorted(animal_breeds[v].items(), key=lambda x: (-x[1], x[0]))}
                            for v in sorted(_vals or (), key=lambda v: -animal_n[v]) if animal_n[v]]}
        (OUT / f"{sid}.json").write_text(json.dumps(data, separators=(",", ":")))
        index["species"].append({"id": sid, "label": label, "plural": plural, "reports": N, "words": words,
                                 "meds": len(meds_out), "signs": len(signs_out),
                                 "animals": [[animal_label(v), animal_n[v]] for v in sorted(_vals or (), key=lambda v: -animal_n[v])
                                             if animal_n[v]]})
        print(f"  {sid}: {N:,} reports, {len(meds_out)} medicines, {len(signs_out)} signs, "
              f"{(OUT / f'{sid}.json').stat().st_size // 1024} KB", file=sys.stderr)

    unmapped = {v: n for v, n in animal_n.items() if v not in SP_OF}
    if unmapped:
        print(f"  animal types not in any group: {unmapped}", file=sys.stderr)
    (OUT / "index.json").write_text(json.dumps(index, separators=(",", ":")))
    return index


def main() -> int:
    idx = build()
    old = OUT / "fda.json"
    if old.exists():
        old.unlink()
    print(f"index: {len(idx['species'])} species, {len(idx['medicines'])} medicines", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
