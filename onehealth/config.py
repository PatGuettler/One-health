"""Runtime configuration.

In the demo, secrets have insecure defaults so it runs out of the box. In a
live deployment they come from a secrets manager / KMS and the defaults are
refused (see ``require_production_secrets``).
"""

from __future__ import annotations

import os
from pathlib import Path

DATA_DIR = Path(os.environ.get("ONEHEALTH_DATA_DIR", "data"))

# Network-wide linkage key: turns microchip numbers into tokens that match
# across clinics. Held by the tokenizer only, never by the analytics tier.
NETWORK_KEY = os.environ.get("ONEHEALTH_NETWORK_KEY", "demo-network-key-not-secret")

# Separate key used to derive per-patient date shifts.
DATE_SHIFT_KEY = os.environ.get("ONEHEALTH_DATE_SHIFT_KEY", "demo-date-shift-key-not-secret")

# Signs owner/caregiver app sessions.
SESSION_KEY = os.environ.get("ONEHEALTH_SESSION_KEY", "demo-session-key-not-secret")
SESSION_DAYS = 30

MAX_DATE_SHIFT_DAYS = 180
EXPOSURE_WINDOW_DAYS = 30  # follow-up window after an administration


def is_production() -> bool:
    return os.environ.get("ONEHEALTH_ENV") == "production"


def require_production_secrets() -> None:
    if "not-secret" in NETWORK_KEY or "not-secret" in DATE_SHIFT_KEY or "not-secret" in SESSION_KEY:
        raise RuntimeError("Demo secrets in use; set ONEHEALTH_NETWORK_KEY and "
                           "ONEHEALTH_DATE_SHIFT_KEY from a secrets manager.")
