"""Turn predictions into money: who to target, what it is worth, how fragile that is."""
from __future__ import annotations

from statistics import NormalDist

import numpy as np
import pandas as pd

from . import config

SIZE_LABEL = {"smb": "SMB", "mid_market": "mid-market", "enterprise": "enterprise"}


def economics(frame: pd.DataFrame, uplift, cost_multiplier: float = 1.0, uplift_multiplier: float = 1.0,
              save_value_factor: float = config.SAVE_VALUE_FACTOR) -> pd.DataFrame:
    """Expected value of offering guided setup to each account.

    expected_value = uplift in 6-month retention x value of a saved account - cost
    """
    value = frame.initial_mrr.to_numpy(float) * 12 * config.GROSS_MARGIN * save_value_factor
    cost = frame.company_size.map(config.INTERVENTION_COST).to_numpy(float) * cost_multiplier
    uplift = np.asarray(uplift, float) * uplift_multiplier
    return pd.DataFrame(
        {"value_if_saved": value, "cost": cost, "expected_value": uplift * value - cost,
         "break_even_uplift": cost / value},
        index=frame.index,
    )


def prioritise(queue: pd.DataFrame, budget: float | None = None) -> pd.DataFrame:
    """Positive-EV accounts ranked by return per dollar, within an optional budget."""
    chosen = queue[queue.expected_value > 0].copy()
    chosen["return_per_dollar"] = chosen.expected_value / chosen.cost
    chosen = chosen.sort_values("return_per_dollar", ascending=False)
    if budget is not None:
        chosen = chosen[chosen.cost.cumsum() <= budget]
    return chosen


def sensitivity(frame: pd.DataFrame, uplift) -> pd.DataFrame:
    rows = []
    for cost_multiplier in [0.5, 1.0, 1.5, 2.0]:
        for uplift_multiplier in [0.25, 0.5, 1.0, 1.5]:
            for factor in [0.25, 0.5, 1.0]:
                table = economics(frame, uplift, cost_multiplier, uplift_multiplier, factor)
                positive = table[table.expected_value > 0]
                rows.append({"cost_multiplier": cost_multiplier, "uplift_multiplier": uplift_multiplier,
                             "save_value_factor": factor, "accounts_targeted": len(positive),
                             "spend": positive.cost.sum(), "expected_value": positive.expected_value.sum()})
    return pd.DataFrame(rows)


def policy_value(holdout: dict) -> pd.DataFrame:
    """Value per account of targeting policies, estimated on the randomised holdout.

    Uses inverse propensity weighting; the assignment probability is 0.5 by design.
    """
    frame, y, treated, score = (holdout[k] for k in ("frame", "y", "treated", "score"))
    table = economics(frame, score)
    value, cost = table.value_if_saved.to_numpy(), table.cost.to_numpy()
    policies = {
        "treat_nobody": np.zeros(len(y), bool),
        "treat_everyone": np.ones(len(y), bool),
        "model_positive_ev": table.expected_value.to_numpy() > 0,
    }
    rng = np.random.default_rng(config.SEED)
    baseline = None
    rows = []
    for name, treat in policies.items():
        match = (treated == 1) == treat
        reward = match / 0.5 * (y * value - cost * treat)
        baseline = reward if baseline is None else baseline
        gain = reward - baseline
        draws = [gain[rng.integers(len(gain), size=len(gain))].mean() for _ in range(500)]
        rows.append({"policy": name, "share_treated": treat.mean(), "gain_per_account": gain.mean(),
                     "low": np.percentile(draws, 2.5), "high": np.percentile(draws, 97.5)})
    return pd.DataFrame(rows)


def sample_size(baseline: float, minimum_effect: float, alpha: float = 0.05, power: float = 0.8) -> int:
    """Accounts per arm to detect an absolute change in a proportion."""
    z = NormalDist().inv_cdf
    p2 = baseline + minimum_effect
    pooled = (baseline + p2) / 2
    numerator = (z(1 - alpha / 2) * np.sqrt(2 * pooled * (1 - pooled))
                 + z(power) * np.sqrt(baseline * (1 - baseline) + p2 * (1 - p2))) ** 2
    return int(np.ceil(numerator / minimum_effect ** 2))


def action(row) -> str:
    """Plain-language recommendation for one account."""
    if row.get("expected_value") is not None and pd.notna(row.get("expected_value")):
        if row["expected_value"] > 0:
            return "Offer guided integration setup (positive expected value from experiment-based uplift)."
        return "Do not offer guided setup: expected benefit does not cover its cost."
    if row.get("churn_probability", 0) >= row.get("risk_threshold", 1):
        return "High cancellation risk: candidate for a randomised retention outreach test (effect not yet measured)."
    return "No action; monitor."
