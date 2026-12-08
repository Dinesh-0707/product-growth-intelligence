"""Fast tests with no database or trained artifacts."""
import numpy as np
import pandas as pd
import pytest

from growth import decisions, simulate
from growth.modeling import causal, uplift


@pytest.fixture(scope="module")
def sim():
    return simulate.simulate(n_accounts=600, seed=7)


def test_generator_is_reproducible(sim):
    again = simulate.simulate(n_accounts=600, seed=7)
    for name, frame in sim.tables.items():
        pd.testing.assert_frame_equal(frame, again.tables[name])


def test_generator_respects_time_order(sim):
    accounts = sim.tables["accounts"].set_index("account_id")
    cancels = sim.tables["cancellations"]
    tenure = (cancels.cancelled_date - accounts.signup_date.loc[cancels.account_id].to_numpy()).dt.days
    assert (tenure >= 30).all()
    events = sim.tables["feature_events"].merge(cancels, on="account_id")
    assert (events.event_date <= events.cancelled_date).all()
    assert sim.tables["invoices"].invoice_date.max() <= pd.Timestamp("2026-11-30")


def test_no_latent_variables_leak_into_raw_tables(sim):
    for frame in sim.tables.values():
        assert not {"intent", "latent_intent", "tech", "true_uplift"} & set(frame.columns)


def test_placebo_features_have_zero_true_effect(sim):
    effects = sim.truth_feature_effects.set_index("feature").true_effect_retention_6m
    assert effects["reports"] == pytest.approx(0, abs=1e-9)
    assert effects["integrations"] > 0.08


def test_aipw_removes_observed_confounding():
    rng = np.random.default_rng(0)
    n = 20_000
    z = rng.normal(size=n)
    treated = (rng.random(n) < simulate.sigmoid(1.5 * z)).astype(int)
    outcome = (rng.random(n) < simulate.sigmoid(1.5 * z)).astype(float)  # no treatment effect
    data = pd.DataFrame({"z": z, "t": treated, "y": outcome, "channel": "a", "company_size": "a",
                         "industry": "a", "initial_plan": "a"})
    naive = causal.difference(outcome[treated == 1], outcome[treated == 0])[0]
    adjusted = causal.aipw(data, "t", "y", ["z"])[0]
    assert naive > 0.25
    assert abs(adjusted) < 0.03


def test_qini_rewards_a_good_ranking():
    rng = np.random.default_rng(0)
    n = 8000
    responsive = rng.random(n) < 0.5
    treated = rng.integers(0, 2, n)
    y = (rng.random(n) < 0.4 + 0.3 * responsive * treated).astype(float)
    good = uplift.qini_coefficient(y, treated, responsive.astype(float))
    bad = uplift.qini_coefficient(y, treated, -responsive.astype(float))
    assert good > 0 > bad


def test_expected_value_and_budget():
    frame = pd.DataFrame({"initial_mrr": [100.0, 5000.0], "company_size": ["smb", "mid_market"]})
    table = decisions.economics(frame, [0.05, 0.05])
    # 100 * 12 * 0.8 * 0.5 = 480; 0.05 * 480 - 80 = -56
    assert table.expected_value.iloc[0] == pytest.approx(-56)
    assert table.expected_value.iloc[1] == pytest.approx(1050)
    assert list(decisions.prioritise(table).index) == [1]
    assert decisions.prioritise(table, budget=100).empty


def test_sample_size_matches_textbook_value():
    assert 1500 < decisions.sample_size(0.5, 0.05) < 1600
    assert decisions.sample_size(0.7, 0.03) > decisions.sample_size(0.7, 0.08)
