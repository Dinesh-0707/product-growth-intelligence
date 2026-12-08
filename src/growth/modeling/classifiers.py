"""Activation and churn prediction: logistic regression baseline vs CatBoost."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .. import config
from . import common

ACTIVATION_NUMERIC = common.SIGNUP_NUMERIC + [
    "events_d0_2", "active_days_d0_2", "active_users_d0_2", "features_used_d0_2",
] + [f"used_{f}_d0_2" for f in config.FEATURES]

CHURN_CATEGORICAL = ["channel", "company_size", "industry", "plan"]
CHURN_NUMERIC = [
    "month_index", "has_technical_admin", "seats", "mrr", "events", "active_users", "active_days",
    "features_used", "events_prev", "usage_trend", "active_days_avg3", "tickets_3m",
    "unresolved_3m", "failed_payments_3m", "seats_added",
] + common.ADOPTED


def _compare(train, valid, test, target, numeric, categorical):
    columns = numeric + categorical
    base = common.logistic(numeric, categorical).fit(train[columns], train[target].astype(int))
    boost = common.catboost(categorical).fit(
        train[columns], train[target].astype(int), eval_set=(valid[columns], valid[target].astype(int))
    )
    results, fitted = {}, {}
    for name, model in [("logistic_regression", base), ("catboost", boost)]:
        calibrator = common.Platt().fit(model.predict_proba(valid[columns])[:, 1], valid[target])
        valid_p = calibrator.transform(model.predict_proba(valid[columns])[:, 1])
        test_p = calibrator.transform(model.predict_proba(test[columns])[:, 1])
        results[name] = common.classification_metrics(test[target], test_p)
        results[name]["valid_pr_auc"] = common.classification_metrics(valid[target], valid_p)["pr_auc"]
        fitted[name] = (model, calibrator, valid_p, test_p)
    # Champion chosen on validation, never on the test period.
    champion = max(results, key=lambda k: results[k]["valid_pr_auc"])
    return results, fitted, champion


def _bundle(fitted, champion, numeric, categorical):
    model, calibrator, *_ = fitted[champion]
    return {
        "model": model, "calibrator": calibrator, "name": champion,
        "numeric": numeric, "categorical": categorical,
        # CatBoost is always kept for SHAP explanations.
        "explainer": fitted["catboost"][0],
    }


def predict(bundle: dict, frame: pd.DataFrame) -> np.ndarray:
    columns = bundle["numeric"] + bundle["categorical"]
    return bundle["calibrator"].transform(bundle["model"].predict_proba(frame[columns])[:, 1])


def explain(bundle: dict, frame: pd.DataFrame, top: int = 4) -> list[list[dict]]:
    columns = bundle["numeric"] + bundle["categorical"]
    values = common.shap_values(bundle["explainer"], frame[columns], bundle["categorical"])
    explanations = []
    for row, shap_row in zip(frame[columns].itertuples(index=False), values):
        order = np.argsort(-np.abs(shap_row))[:top]
        explanations.append([
            {"feature": columns[i], "value": _plain(row[i]), "shap": round(float(shap_row[i]), 3)}
            for i in order
        ])
    return explanations


def _plain(value):
    if isinstance(value, str):
        return value
    return round(float(value), 2)


def _importance(bundle, frame):
    columns = bundle["numeric"] + bundle["categorical"]
    values = common.shap_values(bundle["explainer"], frame[columns], bundle["categorical"])
    return (pd.DataFrame({"feature": columns, "mean_abs_shap": np.abs(values).mean(axis=0)})
            .sort_values("mean_abs_shap", ascending=False))


def activation(accounts: pd.DataFrame) -> dict:
    data = accounts[accounts.activated.notna()]
    # Accounts already activated by day 2 need no prediction.
    done = (data.active_days_d0_2 >= 3) & (data.active_users_d0_2 >= 2) & (data.activated == 1)
    data = data[~done]
    train = data[data.signup_date < "2025-10-01"]
    valid = data[(data.signup_date >= "2025-10-01") & (data.signup_date < "2026-03-01")]
    test = data[data.signup_date >= "2026-03-01"]
    results, fitted, champion = _compare(train, valid, test, "activated", ACTIVATION_NUMERIC, common.CATEGORICAL)
    bundle = _bundle(fitted, champion, ACTIVATION_NUMERIC, common.CATEGORICAL)
    return {
        "metrics": {"champion": champion, "models": results, "excluded_already_activated": int(done.sum()),
                    "split": {"train": len(train), "valid": len(valid), "test": len(test)}},
        "calibration": common.calibration_table(test.activated, fitted[champion][3]),
        "importance": _importance(bundle, test),
        "bundle": bundle,
    }


def churn(snapshots: pd.DataFrame) -> dict:
    data = snapshots[snapshots.churn_90d.notna()]
    date = data.snapshot_date
    # Three-month gaps keep each period's 90-day label window out of the next.
    train = data[date < "2025-09-01"]
    valid = data[(date >= "2025-12-01") & (date < "2026-03-01")]
    test = data[(date >= "2026-06-01") & (date <= "2026-09-01")]
    results, fitted, champion = _compare(train, valid, test, "churn_90d", CHURN_NUMERIC, CHURN_CATEGORICAL)

    for name, (_, _, valid_p, test_p) in fitted.items():
        threshold = float(np.quantile(valid_p, 0.90))  # capacity: contact the riskiest 10%
        flagged = test_p >= threshold
        actual = test.churn_90d.to_numpy() == 1
        hits = test[flagged & actual]
        lead = (hits.cancelled_date - hits.snapshot_date).dt.days.groupby(hits.account_id).max()
        churners = test[actual].account_id.nunique()
        results[name].update({
            "threshold": threshold,
            "precision": float(actual[flagged].mean()) if flagged.any() else 0.0,
            "recall": float(flagged[actual].mean()),
            "flagged_share": float(flagged.mean()),
            "accounts_caught_share": float(len(lead) / churners),
            "median_lead_time_days": float(lead.median()) if len(lead) else 0.0,
        })

    bundle = _bundle(fitted, champion, CHURN_NUMERIC, CHURN_CATEGORICAL)
    bundle["threshold"] = results[champion]["threshold"]
    return {
        "metrics": {"champion": champion, "models": results,
                    "split": {"train": len(train), "valid": len(valid), "test": len(test)}},
        "calibration": common.calibration_table(test.churn_90d, fitted[champion][3]),
        "importance": _importance(bundle, test.sample(min(4000, len(test)), random_state=config.SEED)),
        "bundle": bundle,
    }


def behaviour_drivers(accounts: pd.DataFrame) -> pd.DataFrame:
    """Odds ratios per standard deviation of early behaviour. Associations only."""
    rows = []
    specs = [
        ("activation", "activated", ACTIVATION_NUMERIC),
        ("retention_6m", "retained_6m", common.SIGNUP_NUMERIC + common.ADOPTED
         + ["active_days_d0_29", "active_users_d0_29", "events_d0_29", "tickets_d0_29", "unresolved_d0_29"]),
    ]
    for outcome, target, numeric in specs:
        data = accounts[accounts[target].notna()]
        model = common.logistic(numeric, common.CATEGORICAL).fit(
            data[numeric + common.CATEGORICAL], data[target].astype(int))
        coefficients = model.named_steps["model"].coef_[0][: len(numeric)]
        for feature, coefficient in zip(numeric, coefficients):
            if feature not in common.SIGNUP_NUMERIC:
                rows.append((outcome, feature, float(np.exp(coefficient))))
    return pd.DataFrame(rows, columns=["outcome", "behaviour", "odds_ratio_per_sd"])
