"""Paths, dates and business assumptions shared by the whole project."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = Path(os.getenv("GROWTH_DATA_DIR", ROOT / "data"))
ARTIFACTS_DIR = Path(os.getenv("GROWTH_ARTIFACTS_DIR", ROOT / "models"))
DBT_DIR = ROOT / "sql"
REPORTS_DIR = ROOT / "docs"

DATABASE_URL = os.getenv(
    "DATABASE_URL", "postgresql+psycopg://growth:growth@127.0.0.1:5433/growth"
)

SEED = 42
N_ACCOUNTS = 16_000
SIM_START = "2024-01-01"
OBSERVATION_CUTOFF = "2026-11-30"
EXPERIMENT_START = "2025-06-01"
EXPERIMENT_END = "2026-04-30"

# Business assumptions. These are inputs to the decision layer, not findings.
GROSS_MARGIN = 0.80
INTERVENTION_COST = {"smb": 80.0, "mid_market": 150.0, "enterprise": 400.0}
# Value of preventing one early cancellation, as a share of first-year margin run-rate.
SAVE_VALUE_FACTOR = 0.5

FEATURES = [
    "dashboards",
    "reports",
    "integrations",
    "automation",
    "api_access",
    "collaboration",
]
