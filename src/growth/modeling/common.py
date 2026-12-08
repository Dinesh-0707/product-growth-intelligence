"""Shared feature lists, estimators and metrics."""
from __future__ import annotations

import numpy as np
import pandas as pd
from catboost import CatBoostClassifier, Pool
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from .. import config

CATEGORICAL = ["channel", "company_size", "industry", "initial_plan"]
SIGNUP_NUMERIC = ["initial_seats", "has_technical_admin"]
ADOPTED = [f"adopted_{f}" for f in config.FEATURES]


def prepare(frame: pd.DataFrame) -> pd.DataFrame:
    out = frame.copy()
    for column in out.columns:
        if out[column].dtype == bool:
            out[column] = out[column].astype(int)
    for column in ["initial_mrr", "mrr", "acquisition_cost", "margin_m1_12", "margin_to_date",
                   "usage_trend", "active_days_avg3", "tickets_3m", "unresolved_3m", "failed_payments_3m",
                   "activated", "retained_6m", "expanded_6m", "churn_90d"]:
        if column in out:
            out[column] = out[column].astype(float)
    for column in ["signup_date", "snapshot_date", "cancelled_date"]:
        if column in out:
            out[column] = pd.to_datetime(out[column])
    return out


def logistic(numeric: list[str], categorical: list[str], C: float = 1.0) -> Pipeline:
    transform = ColumnTransformer(
        [("num", StandardScaler(), numeric),
         ("cat", OneHotEncoder(handle_unknown="ignore"), categorical)]
    )
    return Pipeline([("prep", transform), ("model", LogisticRegression(C=C, max_iter=2000))])


def catboost(categorical: list[str], **overrides) -> CatBoostClassifier:
    params = dict(iterations=600, learning_rate=0.04, depth=5, l2_leaf_reg=6, random_seed=config.SEED,
                  verbose=False, allow_writing_files=False, cat_features=categorical,
                  early_stopping_rounds=60)
    params.update(overrides)
    return CatBoostClassifier(**params)


def shap_values(model, frame: pd.DataFrame, categorical: list[str]) -> np.ndarray:
    """TreeSHAP values in log-odds units (last column, the base value, removed)."""
    pool = Pool(frame, cat_features=categorical)
    return model.get_feature_importance(pool, type="ShapValues")[:, :-1]


class Platt:
    """Logistic recalibration of scores, fitted on a validation period."""

    def fit(self, probability, y):
        self.model = LogisticRegression(C=1e6).fit(self._logit(probability), y)
        return self

    def transform(self, probability):
        return self.model.predict_proba(self._logit(probability))[:, 1]

    @staticmethod
    def _logit(p):
        p = np.clip(np.asarray(p, float), 1e-6, 1 - 1e-6)
        return np.log(p / (1 - p)).reshape(-1, 1)


def calibration_table(y, p, bins: int = 10) -> pd.DataFrame:
    data = pd.DataFrame({"y": np.asarray(y, float), "p": np.asarray(p, float)})
    data["bin"] = pd.qcut(data.p.rank(method="first"), bins, labels=False)
    return data.groupby("bin").agg(predicted=("p", "mean"), observed=("y", "mean"), n=("y", "size")).reset_index()


def classification_metrics(y, p) -> dict:
    table = calibration_table(y, p)
    ece = float((np.abs(table.predicted - table.observed) * table.n).sum() / table.n.sum())
    return {
        "n": int(len(y)),
        "base_rate": float(np.mean(y)),
        "pr_auc": float(average_precision_score(y, p)),
        "roc_auc": float(roc_auc_score(y, p)),
        "brier": float(brier_score_loss(y, p)),
        "ece": ece,
    }


def bootstrap_ci(values: np.ndarray, statistic=np.mean, draws: int = 500, seed: int = config.SEED):
    rng = np.random.default_rng(seed)
    values = np.asarray(values)
    stats = [statistic(values[rng.integers(len(values), size=len(values))]) for _ in range(draws)]
    return float(np.percentile(stats, 2.5)), float(np.percentile(stats, 97.5))
