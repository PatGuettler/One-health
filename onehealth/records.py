"""Every part of the clinic record we read, beyond visit notes and doses.

Visit notes (``Visit``) and every dose, prescription, dispense and vaccine
(``Administration``) live in ``synth``. These add the structured and document
areas a practice system holds. Each becomes *findings*: a dated, coded event
for one animal that can be linked to a recent dose like a note mention.

    LabResult  in-house and reference-lab results with reference ranges
    Vital      weight, temperature, heart and breathing rate
    Diagnosis  problem list and diagnosis codes, with their text
    Document   referral letters, discharge summaries, imaging and lab reports,
               callback and phone notes (text already extracted)
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class LabResult:
    clinic_id: str
    local_patient_id: str
    result_id: str
    date: str
    test: str
    value: str
    unit: str = ""
    low: str = ""
    high: str = ""


@dataclass
class Vital:
    clinic_id: str
    local_patient_id: str
    vital_id: str
    date: str
    kind: str          # weight_kg, temp_c, heart_rate, resp_rate
    value: str


@dataclass
class Diagnosis:
    clinic_id: str
    local_patient_id: str
    diagnosis_id: str
    date: str
    text: str
    code: str = ""


@dataclass
class Document:
    clinic_id: str
    local_patient_id: str
    doc_id: str
    date: str
    kind: str          # referral, discharge, imaging, lab_report, callback, phone
    text: str
