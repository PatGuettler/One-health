"""Turn FDA's free-text active-ingredient strings into clean ingredient names.

"Ivermectin/Pyrantel Pamoate Chewable 272Mcg/652Mg" -> ["ivermectin", "pyrantel"]
"Fluralaner 13.64% 12-Week Chew"                   -> ["fluralaner"]
"Anti-Il31 Mab Mcs Lot #1283563"                    -> ["lokivetmab"]
"""

from __future__ import annotations

import re

# Salt / form / filler words removed from ingredient names.
NOISE = set("""
hydrochloride hcl hydrobromide hyclate sodium potassium calcium magnesium maleate pamoate embonate citrate
mesylate tartrate acetate phosphate sulfate sulphate succinate dihydrochloride dipropionate propionate
valerate besylate fumarate bromide chloride oxime salt as base anhydrous monohydrate dihydrate trihydrate
disodium trometamol tromethamine meglumine benzathine procaine penicillin_g usp bp ph eur
chewable chewables chew chews tablet tablets tab tabs capsule capsules cap caps injection injectable inj
solution soln suspension susp oral topical spot on spot-on pour-on pour collar shampoo spray ointment cream
gel paste powder granules premix medicated feed liquid drops drop otic ophthalmic sterile vial vials
flavored flavoured beef chicken liver soft extended release er sr la plus for dogs dog cats cat puppies
puppy kittens kitten horses horse cattle small medium large extra xl xs toy giant lbs lb kg mg mcg ug
g ml iu units unit week weeks month months day daily dose doses mab lot no unknown nos other combination
and with in of the a an
""".split())

SYNONYMS = {
    "cyclosporine": "ciclosporin", "cyclosporin": "ciclosporin", "ciclosporine": "ciclosporin",
    "il31": "lokivetmab", "il-31": "lokivetmab", "anti-il31": "lokivetmab", "lokivetmab": "lokivetmab",
    "milbemcyin": "milbemycin", "milbemycine": "milbemycin", "praziquantal": "praziquantel",
    "pzq": "praziquantel", "prednisolone": "prednisolone", "amoxycillin": "amoxicillin",
    "clavulanic": "clavulanate", "clavulanate": "clavulanate", "cephalexin": "cefalexin",
    "phenobarbitone": "phenobarbital", "frusemide": "furosemide", "permethrins": "permethrin",
    "pyrethrin": "pyrethrins", "s-methoprene": "methoprene", "(s)-methoprene": "methoprene",
    "pyriproxifen": "pyriproxyfen", "fluralener": "fluralaner", "afoxolaner": "afoxolaner",
    "selamectine": "selamectin", "moxidectine": "moxidectin", "carprofene": "carprofen",
    "glycosaminoglycan": "polysulfated glycosaminoglycan", "glycosaminoglycans": "polysulfated glycosaminoglycan",
    "polysulfated": "polysulfated glycosaminoglycan", "psgag": "polysulfated glycosaminoglycan",
    "levothyroxine": "levothyroxine", "l-thyroxine": "levothyroxine", "thyroxine": "levothyroxine",
    "dexmedetomidine": "dexmedetomidine", "medetomidine": "medetomidine",
    "insulin": "insulin", "isophane": "insulin", "zinc": "zinc",
    "rabies": "rabies vaccine", "leptospira": "leptospirosis vaccine", "leptospirosis": "leptospirosis vaccine",
    "bordetella": "bordetella vaccine", "distemper": "distemper vaccine", "parvovirus": "parvovirus vaccine",
    "borrelia": "lyme vaccine", "lyme": "lyme vaccine", "feline leukemia": "feline leukemia vaccine",
    "influenza": "influenza vaccine", "west nile": "west nile vaccine", "tetanus": "tetanus vaccine",
}
# Multi-word ingredients kept together.
PHRASES = ["polysulfated glycosaminoglycan", "feline leukemia", "west nile", "trimethoprim sulfa",
           "potassium bromide", "omega 3", "hyaluronic acid", "zinc oxide", "propylene glycol",
           "phenylpropanolamine", "sodium hyaluronate"]
KEEP_PREFIX = {"potassium bromide": "potassium bromide", "sodium hyaluronate": "hyaluronic acid",
               "hyaluronic acid": "hyaluronic acid", "trimethoprim sulfa": "trimethoprim"}

_SPLIT = re.compile(r"\s*(?:[,;/+&|]|\band\b|\bwith\b)\s*")
_DOSE = re.compile(r"\b\d[\d.,]*\s*(?:%|mg|mcg|µg|ug|g|ml|iu|lb|lbs|kg|x|week|weeks|month|months)?\b", re.I)


def normalize(raw) -> list[str]:
    if not raw or not isinstance(raw, str):
        return []
    s = raw.lower()
    s = re.sub(r"\(.*?\)", " ", s)
    s = re.sub(r"lot\s*#?\s*\w+", " ", s)
    s = s.replace("anti-il31", " il31 ").replace("anti il31", " il31 ").replace("anti-il-31", " il31 ")
    out: list[str] = []
    for part in _SPLIT.split(s):
        part = _DOSE.sub(" ", part)
        part = re.sub(r"[^a-z\- ]", " ", part)
        part = re.sub(r"\s+", " ", part).strip(" -")
        if not part:
            continue
        hit = next((p for p in PHRASES if p in part), None)
        if hit:
            out.append(KEEP_PREFIX.get(hit, SYNONYMS.get(hit, hit)))
            continue
        words = [w for w in part.split() if w not in NOISE and len(w) > 2]
        if not words:
            continue
        name = None
        for w in words:
            if w in SYNONYMS:
                name = SYNONYMS[w]
                break
        if name is None:
            # the ingredient is normally the first real word ("ivermectin chewable" -> ivermectin)
            name = words[0]
        out.append(name)
    seen, res = set(), []
    for n in out:
        if n not in seen and n.isascii() and len(n) > 3:
            seen.add(n); res.append(n)
    return res
