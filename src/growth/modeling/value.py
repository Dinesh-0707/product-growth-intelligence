"""Survival analysis (time to cancellation) and 12-month customer value."""
from __future__ import annotations

import numpy as np
import pandas as pd
from catboost import CatBoostRegressor
from lifelines import CoxPHFitter, KaplanMeierFitter
from lifelines.statistics import proportional_hazard_test
from lifelines.utils import concordance_index
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from .. import config
from . import common

LANDMARK_NUMERIC = common.SIGNUP_NUMERIC + common.ADOPTED + [
    "active_days_d0_29", "active_users_d0_29", "events_d0_29", "tickets_d0_29", "unresolved_d0_29",
]


def landmark(accounts: pd.DataFrame) -> pd.DataFrame:
    """Accounts that have completed their first 30 days (no cancellation is possible earlier)."""
    cutoff = pd.Timestamp(config.OBSERVATION_CUTOFF)
    return accounts[accounts.signup_date + pd.Timedelta(days=30) <= cutoff].copy()


def _design(frame: pd.DataFrame, columns: list[str] | None = None) -> pd.DataFrame:
    x = pd.get_dummies(frame[LANDMARK_NUMERIC + ["channel", "company_size", "initial_plan"]],
                       columns=["channel", "company_size", "initial_plan"], dtype=float).astype(float)
    x["initial_seats"] = np.log(x.initial_seats)
    x["events_d0_29"] = np.log1p(x.events_d0_29)
    if columns is None:
        columns = [c for c in x.columns if c not in ("channel_organic", "company_size_smb", "initial_plan_starter")]
    return x.reindex(columns=columns, fill_value=0.0)


def survival(accounts: pd.DataFrame) -> dict:
    data = landmark(accounts)
    data["duration"] = ((data.tenure_days - 30) / 30).clip(lower=0.03)
    train = data[data.signup_date < "2025-07-01"]
    test = data[data.signup_date >= "2025-07-01"]

    x_train = _design(train)
    columns = list(x_train.columns)
    fit_frame = x_train.assign(duration=train.duration.values, churned=train.churned.values)
    model = CoxPHFitter(penalizer=0.01).fit(fit_frame, "duration", "churned")

    x_test = _design(test, columns)
    risk = model.predict_partial_hazard(x_test)
    c_index = float(concordance_index(test.duration, -risk, test.churned))

    predicted = model.predict_survival_function(x_test, times=[6.0]).T.iloc[:, 0].to_numpy()
    groups = pd.qcut(pd.Series(predicted).rank(method="first"), 10, labels=False)
    rows = []
    for g in range(10):
        mask = (groups == g).to_numpy()
        km = KaplanMeierFitter().fit(test.duration[mask], test.churned[mask])
        rows.append((g, float(predicted[mask].mean()), float(km.predict(6.0)), int(mask.sum())))
    calibration = pd.DataFrame(rows, columns=["bin", "predicted", "observed", "n"])

    ph = proportional_hazard_test(model, fit_frame, time_transform="rank").summary
    violations = [str(name) for name, p in ph.p.items() if p < 0.01]

    ratios = model.summary[["exp(coef)", "exp(coef) lower 95%", "exp(coef) upper 95%", "p"]].reset_index()
    ratios.columns = ["covariate", "hazard_ratio", "lower", "upper", "p"]

    curves = []
    full = _design(data, columns)
    s = model.predict_survival_function(full, times=list(range(0, 19)))
    for size in ["smb", "mid_market", "enterprise"]:
        mask = (data.company_size == size).to_numpy()
        mean = s.values[:, mask].mean(axis=1)
        km = KaplanMeierFitter().fit(data.duration[mask], data.churned[mask])
        for t, value in zip(s.index, mean):
            curves.append((size, float(t), float(value), float(km.predict(t))))

    return {
        "metrics": {
            "c_index": c_index,
            "calibration_error_6m": float((np.abs(calibration.predicted - calibration.observed)
                                           * calibration.n).sum() / calibration.n.sum()),
            "proportional_hazard_violations": violations,
            "split": {"train": len(train), "test": len(test)},
        },
        "calibration": calibration,
        "hazard_ratios": ratios,
        "curves": pd.DataFrame(curves, columns=["company_size", "month", "cox", "kaplan_meier"]),
        "bundle": {"model": model, "columns": columns},
    }


def survival_curve(bundle: dict, frame: pd.DataFrame, months: list[int]) -> np.ndarray:
    x = _design(frame, bundle["columns"])
    return bundle["model"].predict_survival_function(x, times=months).values.T


CLV_CATEGORICAL = common.CATEGORICAL
CLV_NUMERIC = LANDMARK_NUMERIC


def _run_rate(frame: pd.DataFrame) -> np.ndarray:
    """Margin over 12 months if nothing changed after signup."""
    return frame.initial_mrr.to_numpy(float) * 12 * config.GROSS_MARGIN


def _regressor(loss: str) -> CatBoostRegressor:
    return CatBoostRegressor(loss_function=loss, iterations=500, learning_rate=0.03, depth=4,
                             l2_leaf_reg=8, random_seed=config.SEED, verbose=False,
                             allow_writing_files=False, cat_features=CLV_CATEGORICAL)


def clv(accounts: pd.DataFrame) -> dict:
    data = accounts[accounts.margin_m1_12.notna()].copy()
    columns = CLV_NUMERIC + CLV_CATEGORICAL
    train = data[data.signup_date < "2025-04-01"]
    calib = data[(data.signup_date >= "2025-04-01") & (data.signup_date < "2025-07-01")]
    test = data[data.signup_date >= "2025-07-01"]
    # Model value relative to run-rate so a few very large accounts do not dominate.
    y_train = train.margin_m1_12.to_numpy() / _run_rate(train)
    y_calib = calib.margin_m1_12.to_numpy() / _run_rate(calib)

    mean = _regressor("RMSE").fit(train[columns], y_train)
    low = _regressor("Quantile:alpha=0.1").fit(train[columns], y_train)
    high = _regressor("Quantile:alpha=0.9").fit(train[columns], y_train)
    # Conformalised quantile regression: widen the interval by the calibration error.
    score = np.maximum(low.predict(calib[columns]) - y_calib, y_calib - high.predict(calib[columns]))
    adjust = float(np.quantile(score, min(1.0, 0.8 * (1 + 1 / len(score)))))
    bundle = {"mean": mean, "low": low, "high": high, "adjust": adjust, "columns": columns}

    ridge = make_pipeline(
        ColumnTransformer([("n", StandardScaler(), CLV_NUMERIC),
                           ("c", OneHotEncoder(handle_unknown="ignore"), CLV_CATEGORICAL)]),
        Ridge(alpha=1.0)).fit(train[columns], y_train)

    actual = test.margin_m1_12.to_numpy()
    prediction = predict_clv(bundle, test)
    candidates = {
        "run_rate_x_average": _run_rate(test) * y_train.mean(),
        "ridge": _run_rate(test) * np.clip(ridge.predict(test[columns]), 0, None),
        "catboost": prediction.clv.to_numpy(),
    }
    metrics = {
        name: {"mae": float(np.mean(np.abs(p - actual))),
               "rmse": float(np.sqrt(np.mean((p - actual) ** 2))),
               "total_predicted_over_actual": float(p.sum() / actual.sum())}
        for name, p in candidates.items()
    }
    table = pd.DataFrame({"actual": actual, "predicted": prediction.clv.to_numpy()})
    table["bin"] = pd.qcut(table.predicted.rank(method="first"), 10, labels=False)
    calibration = table.groupby("bin").agg(predicted=("predicted", "mean"), observed=("actual", "mean"),
                                           n=("actual", "size")).reset_index()
    coverage = float(((actual >= prediction.clv_low.to_numpy() - 1e-6)
                      & (actual <= prediction.clv_high.to_numpy() + 1e-6)).mean())
    return {
        "metrics": {"models": metrics, "interval_target": 0.8, "interval_coverage": coverage,
                    "split": {"train": len(train), "calibration": len(calib), "test": len(test)}},
        "calibration": calibration,
        "bundle": bundle,
    }


def predict_clv(bundle: dict, frame: pd.DataFrame) -> pd.DataFrame:
    """Expected gross margin in months 1-12 after signup, with an 80% interval."""
    x = frame[bundle["columns"]]
    rate = _run_rate(frame)
    centre = np.clip(bundle["mean"].predict(x), 0, None)
    low = np.clip(bundle["low"].predict(x) - bundle["adjust"], 0, None)
    high = np.clip(bundle["high"].predict(x) + bundle["adjust"], 0, None)
    return pd.DataFrame(
        {"clv": rate * centre, "clv_low": rate * low, "clv_high": rate * np.maximum(high, low)},
        index=frame.index,
    )


def segments(accounts: pd.DataFrame, bundle: dict) -> pd.DataFrame:
    data = landmark(accounts)
    data = data.join(predict_clv(bundle, data))
    rows = []
    for (size, channel), group in data.groupby(["company_size", "channel"]):
        lower, upper = common.bootstrap_ci(group.clv.to_numpy(), draws=300)
        rows.append({
            "company_size": size, "channel": channel, "accounts": len(group),
            "mean_clv": group.clv.mean(), "mean_clv_ci_low": lower, "mean_clv_ci_high": upper,
            "typical_account_low": group.clv_low.mean(), "typical_account_high": group.clv_high.mean(),
            "total_clv": group.clv.sum(), "mean_acquisition_cost": group.acquisition_cost.mean(),
        })
    return pd.DataFrame(rows).sort_values("mean_clv", ascending=False)


def channel_value(accounts: pd.DataFrame) -> pd.DataFrame:
    """Observed (not predicted) first-13-month value per channel, for mature cohorts."""
    data = accounts[accounts.margin_m1_12.notna()].copy()
    data["value_13m"] = data.margin_m1_12 + data.initial_mrr * config.GROSS_MARGIN
    rng = np.random.default_rng(config.SEED)
    rows = []
    for size in ["all", "smb", "mid_market", "enterprise"]:
        subset = data if size == "all" else data[data.company_size == size]
        for channel, group in subset.groupby("channel"):
            value, cost = group.value_13m.to_numpy(), group.acquisition_cost.to_numpy()
            draws = rng.integers(len(group), size=(500, len(group)))
            ratios = value[draws].sum(axis=1) / cost[draws].sum(axis=1)
            rows.append({
                "company_size": size, "channel": channel, "accounts": len(group),
                "activation_rate": group.activated.mean(), "retention_6m": group.retained_6m.mean(),
                "value_13m": value.mean(), "acquisition_cost": cost.mean(),
                "value_to_cac": value.sum() / cost.sum(),
                "value_to_cac_low": np.percentile(ratios, 2.5),
                "value_to_cac_high": np.percentile(ratios, 97.5),
            })
    return pd.DataFrame(rows)
