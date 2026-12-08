"""Uplift models for the randomised guided-setup experiment, with holdout evaluation."""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.model_selection import StratifiedKFold, train_test_split

from .. import config
from . import common

# Pre-treatment attributes only. Anything observed after signup may have been
# changed by the treatment itself.
NUMERIC = ["log_seats", "has_technical_admin"]
CATEGORICAL = ["channel", "company_size", "industry", "initial_plan", "size_x_technical"]


def features(frame: pd.DataFrame) -> pd.DataFrame:
    out = frame.copy()
    out["log_seats"] = np.log(out.initial_seats.astype(float))
    out["has_technical_admin"] = out.has_technical_admin.astype(int)
    out["size_x_technical"] = out.company_size + "_" + out.has_technical_admin.astype(str)
    return out[NUMERIC + CATEGORICAL]


class SegmentRule:
    """Difference in retention rates per size x technical cell, shrunk to the average."""

    def fit(self, x, treated, y, strength: float = 200.0):
        overall = y[treated == 1].mean() - y[treated == 0].mean()
        table = {}
        for cell in x.size_x_technical.unique():
            mask = (x.size_x_technical == cell).to_numpy()
            a, b = y[mask & (treated == 1)], y[mask & (treated == 0)]
            n = min(len(a), len(b))
            effect = a.mean() - b.mean() if n else overall
            table[cell] = (n * effect + strength * overall) / (n + strength)
        self.table, self.overall = table, overall
        return self

    def predict(self, x):
        return x.size_x_technical.map(self.table).fillna(self.overall).to_numpy(float)


class TLearner:
    """One outcome model per arm; uplift is the difference of their predictions."""

    def __init__(self, factory):
        self.factory = factory

    def fit(self, x, treated, y):
        self.models = {arm: self.factory().fit(x[treated == arm], y[treated == arm].astype(int)) for arm in (0, 1)}
        return self

    def predict(self, x):
        return self.models[1].predict_proba(x)[:, 1] - self.models[0].predict_proba(x)[:, 1]


LEARNERS = {
    "segment_rule": SegmentRule,
    "t_logistic": lambda: TLearner(lambda: common.logistic(NUMERIC, CATEGORICAL, C=0.1)),
    "t_catboost": lambda: TLearner(lambda: common.catboost(
        CATEGORICAL, iterations=150, depth=3, l2_leaf_reg=20, early_stopping_rounds=None)),
}


def qini_curve(y: np.ndarray, treated: np.ndarray, score: np.ndarray) -> np.ndarray:
    """Incremental retained accounts when targeting in descending score order."""
    order = np.argsort(-score, kind="stable")
    y, treated = y[order], treated[order]
    n_t, n_c = np.cumsum(treated), np.cumsum(1 - treated)
    y_t, y_c = np.cumsum(y * treated), np.cumsum(y * (1 - treated))
    return y_t - y_c * np.divide(n_t, n_c, out=np.zeros(len(y)), where=n_c > 0)


def qini_coefficient(y, treated, score) -> float:
    """Mean gap between the Qini curve and random targeting, per account."""
    curve = qini_curve(y, treated, score)
    n = len(curve)
    random = curve[-1] * np.arange(1, n + 1) / n
    return float((curve - random).mean() / n)


def _tie_break(score: np.ndarray, seed: int = config.SEED) -> np.ndarray:
    return score + np.random.default_rng(seed).uniform(0, 1e-9, len(score))


def fit(accounts: pd.DataFrame, truth_accounts: pd.DataFrame | None = None) -> dict:
    data = accounts[accounts.experiment_arm.notna() & accounts.retained_6m.notna()].reset_index(drop=True)
    x = features(data)
    treated = (data.experiment_arm == "guided_setup").to_numpy(int)
    y = data.retained_6m.to_numpy(float)
    strata = treated * 2 + y.astype(int)
    train, hold = train_test_split(np.arange(len(data)), test_size=0.4, stratify=strata, random_state=config.SEED)

    # Pick the learner by cross-validated Qini on the training part only.
    cv_scores = {}
    for name, factory in LEARNERS.items():
        scores = []
        for repeat in range(3):
            splitter = StratifiedKFold(4, shuffle=True, random_state=config.SEED + repeat)
            out = np.zeros(len(train))
            for a, b in splitter.split(train, strata[train]):
                model = factory().fit(x.iloc[train[a]], treated[train[a]], y[train[a]])
                out[b] = model.predict(x.iloc[train[b]])
            scores.append(qini_coefficient(y[train], treated[train], _tie_break(out)))
        cv_scores[name] = float(np.mean(scores))
    champion = max(cv_scores, key=cv_scores.get)

    rng = np.random.default_rng(config.SEED)
    results, predictions = {}, {}
    for name, factory in LEARNERS.items():
        score = _tie_break(factory().fit(x.iloc[train], treated[train], y[train]).predict(x.iloc[hold]))
        predictions[name] = score
        draws = []
        for _ in range(400):
            idx = rng.integers(len(hold), size=len(hold))
            draws.append(qini_coefficient(y[hold][idx], treated[hold][idx], score[idx]))
        results[name] = {
            "cv_qini": cv_scores[name],
            "holdout_qini": qini_coefficient(y[hold], treated[hold], score),
            "holdout_qini_low": float(np.percentile(draws, 2.5)),
            "holdout_qini_high": float(np.percentile(draws, 97.5)),
        }
        if truth_accounts is not None:
            truth = truth_accounts.set_index("account_id").loc[data.account_id.iloc[hold], "true_uplift"]
            results[name]["correlation_with_true_uplift"] = float(np.corrcoef(score, truth)[0, 1])

    score = predictions[champion]
    n = len(hold)
    curve = qini_curve(y[hold], treated[hold], score)
    points = np.unique(np.linspace(1, n, 100).astype(int)) - 1
    qini = pd.DataFrame({"share_targeted": (points + 1) / n, "model": curve[points],
                         "random": curve[-1] * (points + 1) / n})

    quintile = pd.qcut(pd.Series(-score).rank(method="first"), 5, labels=False).to_numpy()
    rows = []
    for q in range(5):
        mask = quintile == q
        t, c = y[hold][mask & (treated[hold] == 1)], y[hold][mask & (treated[hold] == 0)]
        error = np.sqrt(t.var(ddof=1) / len(t) + c.var(ddof=1) / len(c))
        rows.append({"quintile": q + 1, "predicted_uplift": score[mask].mean(), "observed_uplift": t.mean() - c.mean(),
                     "low": t.mean() - c.mean() - 1.96 * error, "high": t.mean() - c.mean() + 1.96 * error,
                     "n": int(mask.sum())})

    # Refit the champion on the whole experiment for scoring new signups, with a
    # bootstrap ensemble to express uncertainty in each account's uplift.
    ensemble = []
    for _ in range(40):
        idx = rng.integers(len(data), size=len(data))
        ensemble.append(LEARNERS[champion]().fit(x.iloc[idx], treated[idx], y[idx]))
    bundle = {"model": LEARNERS[champion]().fit(x, treated, y), "ensemble": ensemble, "name": champion}

    return {
        "metrics": {"champion": champion, "models": results, "split": {"train": len(train), "holdout": len(hold)}},
        "qini": qini,
        "quintiles": pd.DataFrame(rows),
        "bundle": bundle,
        "holdout": {"y": y[hold], "treated": treated[hold], "score": score, "frame": data.iloc[hold]},
    }


def predict(bundle: dict, frame: pd.DataFrame) -> pd.DataFrame:
    x = features(frame)
    draws = np.stack([m.predict(x) for m in bundle["ensemble"]])
    return pd.DataFrame(
        {"uplift": bundle["model"].predict(x),
         "uplift_low": np.percentile(draws, 10, axis=0),
         "uplift_high": np.percentile(draws, 90, axis=0)},
        index=frame.index,
    )
