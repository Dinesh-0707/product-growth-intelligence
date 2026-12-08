"""Correlation vs causation: naive, adjusted and experimental estimates side by side."""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.model_selection import StratifiedKFold

from .. import config
from . import common

# Two adjustment sets, because neither is clean without knowing adoption timing:
# * signup only: strictly pre-treatment, but misses user intent entirely;
# * plus first-3-day activity: a proxy for intent, but that activity can include
#   use of the feature itself, which biases the estimate (post-treatment/collider).
SIGNUP_ONLY = common.SIGNUP_NUMERIC
CONFOUNDERS_NUMERIC = common.SIGNUP_NUMERIC + ["events_d0_2", "active_days_d0_2", "active_users_d0_2"]


def aipw(data: pd.DataFrame, treatment: str, outcome: str, numeric: list[str], folds: int = 5):
    """Cross-fitted augmented inverse probability weighting (doubly robust)."""
    x = data[numeric + common.CATEGORICAL]
    t = data[treatment].to_numpy(int)
    y = data[outcome].to_numpy(float)
    propensity, mu1, mu0 = (np.zeros(len(data)) for _ in range(3))
    splitter = StratifiedKFold(folds, shuffle=True, random_state=config.SEED)
    for train, test in splitter.split(x, t):
        model = common.logistic(numeric, common.CATEGORICAL).fit(x.iloc[train], t[train])
        propensity[test] = model.predict_proba(x.iloc[test])[:, 1]
        for arm, store in [(1, mu1), (0, mu0)]:
            rows = train[t[train] == arm]
            fit = common.logistic(numeric, common.CATEGORICAL).fit(x.iloc[rows], y[rows].astype(int))
            store[test] = fit.predict_proba(x.iloc[test])[:, 1]
    propensity = np.clip(propensity, 0.02, 0.98)
    influence = mu1 - mu0 + t * (y - mu1) / propensity - (1 - t) * (y - mu0) / (1 - propensity)
    estimate = float(influence.mean())
    error = float(influence.std(ddof=1) / np.sqrt(len(influence)))
    return estimate, estimate - 1.96 * error, estimate + 1.96 * error


def difference(a: np.ndarray, b: np.ndarray):
    estimate = float(a.mean() - b.mean())
    error = float(np.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b)))
    return estimate, estimate - 1.96 * error, estimate + 1.96 * error


def e_value(p1: float, p0: float) -> float:
    """How strong (risk ratio) an unmeasured confounder must be to explain the association away."""
    ratio = p1 / p0
    ratio = ratio if ratio >= 1 else 1 / ratio
    return float(ratio + np.sqrt(ratio * (ratio - 1)))


def feature_effects(accounts: pd.DataFrame, truth_effects: pd.DataFrame | None,
                    truth_accounts: pd.DataFrame | None) -> pd.DataFrame:
    # Non-experiment accounts only: the experiment deliberately shifts adoption.
    base = accounts[accounts.experiment_arm.isna()]
    if truth_accounts is not None:
        base = base.merge(truth_accounts[["account_id", "latent_intent"]], on="account_id", how="left")
    rows = []
    for feature in config.FEATURES:
        column = f"adopted_{feature}"
        for outcome in ["retained_6m", "expanded_6m"]:
            data = base[base[outcome].notna()]
            on = data[data[column] == 1][outcome].to_numpy(float)
            off = data[data[column] == 0][outcome].to_numpy(float)
            naive = difference(on, off)
            adjusted = aipw(data, column, outcome, CONFOUNDERS_NUMERIC)
            signup_only = aipw(data, column, outcome, SIGNUP_ONLY)
            row = {
                "feature": feature, "outcome": outcome, "adoption_rate": float(data[column].mean()),
                "naive": naive[0], "naive_low": naive[1], "naive_high": naive[2],
                "adjusted_signup": signup_only[0],
                "adjusted": adjusted[0], "adjusted_low": adjusted[1], "adjusted_high": adjusted[2],
                "e_value": e_value(on.mean(), off.mean()),
                "oracle": np.nan, "truth": np.nan,
            }
            if outcome == "retained_6m":
                if truth_accounts is not None:
                    # Only possible in a simulation: adjust for the hidden confounder too.
                    row["oracle"] = aipw(data, column, outcome, CONFOUNDERS_NUMERIC + ["latent_intent"])[0]
                if truth_effects is not None:
                    row["truth"] = float(truth_effects.set_index("feature")
                                         .loc[feature, "true_effect_retention_6m"])
            rows.append(row)
    return pd.DataFrame(rows)


def experiment(accounts: pd.DataFrame) -> tuple[dict, pd.DataFrame]:
    """Intention-to-treat analysis of the randomised guided integration setup."""
    data = accounts[accounts.experiment_arm.notna() & accounts.retained_6m.notna()]
    treated = data[data.experiment_arm == "guided_setup"]
    control = data[data.experiment_arm == "control"]
    adoption = difference(treated.adopted_integrations.to_numpy(float), control.adopted_integrations.to_numpy(float))
    retention = difference(treated.retained_6m.to_numpy(float), control.retained_6m.to_numpy(float))

    balance = {}
    for column in ["initial_seats", "has_technical_admin", "initial_mrr"]:
        pooled = np.sqrt((treated[column].var() + control[column].var()) / 2)
        balance[column] = float((treated[column].mean() - control[column].mean()) / pooled)

    rows = []
    for (size, technical), group in data.groupby(["company_size", "has_technical_admin"]):
        a = group[group.experiment_arm == "guided_setup"]
        b = group[group.experiment_arm == "control"]
        effect = difference(a.retained_6m.to_numpy(float), b.retained_6m.to_numpy(float))
        lift = difference(a.adopted_integrations.to_numpy(float), b.adopted_integrations.to_numpy(float))
        rows.append({"company_size": size, "technical_admin": bool(technical), "n": len(group),
                     "control_retention": b.retained_6m.mean(), "treated_retention": a.retained_6m.mean(),
                     "effect": effect[0], "low": effect[1], "high": effect[2], "adoption_lift": lift[0]})

    summary = {
        "n_treated": len(treated), "n_control": len(control),
        "control_retention_6m": float(control.retained_6m.mean()),
        "treated_retention_6m": float(treated.retained_6m.mean()),
        "itt_retention": retention, "itt_adoption": adoption,
        # Effect of adoption among those the setup persuaded; assumes the setup
        # affects retention only through adoption.
        "iv_adoption_effect": float(retention[0] / adoption[0]),
        "standardised_mean_differences": balance,
    }
    return summary, pd.DataFrame(rows)
