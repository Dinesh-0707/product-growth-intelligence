"""Read-only access to pipeline outputs for the API and dashboard."""
from __future__ import annotations

import json
from functools import lru_cache

import joblib
import pandas as pd

from . import config


class ArtifactsMissing(RuntimeError):
    pass


def _path(name: str):
    path = config.ARTIFACTS_DIR / name
    if not path.exists():
        raise ArtifactsMissing(f"{name} not found. Run `python -m growth.pipeline` first.")
    return path


@lru_cache(maxsize=None)
def metrics() -> dict:
    return json.loads(_path("metrics.json").read_text())


@lru_cache(maxsize=None)
def table(name: str) -> pd.DataFrame:
    return pd.read_parquet(_path(f"{name}.parquet"))


@lru_cache(maxsize=1)
def models() -> dict:
    # models.joblib is produced locally by the pipeline; never load one from elsewhere.
    return joblib.load(_path("models.joblib"))
