"""Analytics store: de-identified data only.

Holds tokens, shifted dates, coarse attributes (species, breed, age, region)
and redacted note text. It must never contain a value from the vault; the
canary leak test enforces this on every build.

Demo: SQLite. Production: PostgreSQL (OMOP-style core) + DuckDB/ClickHouse for
cohort analytics.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS clinics (clinic_token TEXT PRIMARY KEY, region TEXT);
CREATE TABLE IF NOT EXISTS patients (
  patient_token TEXT PRIMARY KEY, species TEXT, breed TEXT, sex TEXT, n_clinics INTEGER);
CREATE TABLE IF NOT EXISTS visits (
  visit_token TEXT PRIMARY KEY, patient_token TEXT, clinic_token TEXT,
  visit_date TEXT, age_years INTEGER, note_redacted TEXT, n_redactions INTEGER);
CREATE TABLE IF NOT EXISTS exposures (
  id INTEGER PRIMARY KEY AUTOINCREMENT, patient_token TEXT, clinic_token TEXT,
  visit_token TEXT, product TEXT, lot TEXT, admin_date TEXT);
CREATE TABLE IF NOT EXISTS mentions (
  visit_token TEXT, preferred TEXT, soc TEXT, term TEXT, sentence TEXT,
  product_in_sentence TEXT, temporal_cue INTEGER, onset_days INTEGER,
  PRIMARY KEY (visit_token, preferred));
CREATE TABLE IF NOT EXISTS cases (
  case_id INTEGER PRIMARY KEY AUTOINCREMENT, visit_token TEXT, patient_token TEXT,
  clinic_token TEXT, product TEXT, lot TEXT, preferred TEXT, soc TEXT, sentence TEXT,
  days_since_dose INTEGER, onset_days INTEGER, confidence TEXT,
  status TEXT DEFAULT 'suspected', outcome TEXT, reviewed_at TEXT, source TEXT DEFAULT 'note',
  event_date TEXT, episode TEXT);
CREATE TABLE IF NOT EXISTS feedback (
  visit_token TEXT, product TEXT, lot TEXT, preferred TEXT, source TEXT, sentence TEXT,
  reason TEXT, comment TEXT, created_at TEXT, PRIMARY KEY (visit_token, product, lot, preferred));
CREATE TABLE IF NOT EXISTS findings (
  record_token TEXT, patient_token TEXT, clinic_token TEXT, record_date TEXT,
  source TEXT, preferred TEXT, soc TEXT, detail TEXT, age_years INTEGER,
  PRIMARY KEY (record_token, preferred));
CREATE TABLE IF NOT EXISTS observations (
  record_token TEXT PRIMARY KEY, patient_token TEXT, clinic_token TEXT, record_date TEXT, kind TEXT);
CREATE INDEX IF NOT EXISTS ix_obs_kind ON observations(kind, patient_token, record_date);
CREATE INDEX IF NOT EXISTS ix_findings_patient ON findings(patient_token, record_date);
CREATE UNIQUE INDEX IF NOT EXISTS ux_exposures ON exposures(visit_token, product, lot, admin_date);
CREATE INDEX IF NOT EXISTS ix_visits_patient ON visits(patient_token, visit_date);
CREATE INDEX IF NOT EXISTS ix_exposures_patient ON exposures(patient_token, admin_date);
CREATE INDEX IF NOT EXISTS ix_cases_clinic ON cases(clinic_token, status);
"""


def connect(path: Path) -> sqlite3.Connection:
    db = sqlite3.connect(path, check_same_thread=False)
    db.row_factory = sqlite3.Row
    db.executescript(SCHEMA)
    cols = {r[1] for r in db.execute("PRAGMA table_info(cases)")}
    if "source" not in cols:  # databases made before record areas were added
        db.execute("ALTER TABLE cases ADD COLUMN source TEXT DEFAULT 'note'")
    for col in ("event_date", "episode"):  # ... or before reviews were grouped by animal and day
        if col not in cols:
            db.execute(f"ALTER TABLE cases ADD COLUMN {col} TEXT")
    db.execute("CREATE INDEX IF NOT EXISTS ix_cases_episode ON cases(episode)")
    return db
