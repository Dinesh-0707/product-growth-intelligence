"""GA4 transformation test on a tiny made-up fixture (needs PostgreSQL).

Runs only when GA4_TEST=1 because it writes to the `raw_ga4` schema. It skips
itself if that schema already holds an extract.
"""
import os

import numpy as np
import pandas as pd
import pytest
from sqlalchemy import text

from growth import db, ga4

pytestmark = pytest.mark.skipif(os.getenv("GA4_TEST") != "1", reason="set GA4_TEST=1 with PostgreSQL running")


def fixture_sessions(users: int = 3000) -> pd.DataFrame:
    rng = np.random.default_rng(0)
    rows = []
    for u in range(users):
        first = pd.Timestamp("2020-11-01") + pd.Timedelta(days=int(rng.integers(0, 90)))
        for s in range(1 + rng.poisson(0.7)):
            date = min(first + pd.Timedelta(days=int(s * rng.integers(1, 9))), pd.Timestamp("2021-01-31"))
            rows.append({
                "user_pseudo_id": f"{u}.{u}", "session_id": u * 100 + s, "session_date": date.date(),
                "session_start_us": int(date.timestamp() * 1e6) + s, "first_source": "google",
                "first_medium": rng.choice(["organic", "cpc", "(none)", "<Other>"]),
                "device": rng.choice(["desktop", "mobile"]), "country": rng.choice(["United Kingdom", "India"]),
                "events": int(rng.integers(1, 30)), "page_views": int(rng.integers(1, 10)),
                "item_views": int(rng.poisson(1)), "searches": 0, "add_to_carts": int(rng.poisson(0.3)),
                "checkouts": int(rng.poisson(0.1)), "purchases": int(rng.random() < 0.08),
                "revenue": float(rng.random() < 0.08) * 40, "engagement_seconds": float(rng.exponential(30)),
            })
    return pd.DataFrame(rows)


def test_ga4_models_and_analysis():
    # This test drops the schema afterwards, so never run it over a real extract.
    with db.engine().connect() as conn:
        if conn.execute(text("select to_regclass('raw_ga4.sessions')")).scalar():
            pytest.skip("raw_ga4.sessions already holds data")
    sessions = fixture_sessions()
    try:
        ga4.build(sessions)
        users = db.read_table("mart_ga4_users")
        assert users.user_pseudo_id.is_unique
        assert pd.to_datetime(users.first_date).max() <= pd.Timestamp("2021-01-17")
        metrics, tables = ga4.analyse(users)
        assert metrics["users"] == len(users)
        assert tables["ga4_funnel"].users.iloc[0] == len(users)
    finally:
        with db.engine().begin() as conn:
            conn.execute(text("drop schema if exists raw_ga4 cascade"))
            conn.execute(text("drop table if exists analytics.mart_ga4_users"))
