"""End-to-end run: generate -> load -> dbt -> model -> score -> report.

    python -m growth.pipeline                # everything
    python -m growth.pipeline --skip-data    # reuse the warehouse, retrain only
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from . import config, db, decisions, report, simulate
from .modeling import causal, classifiers, common, uplift, value


def build_warehouse() -> None:
    print("loading raw tables:", db.load_raw())
    dbt = Path(sys.executable).with_name("dbt.exe" if sys.platform == "win32" else "dbt")
    subprocess.run(
        [str(dbt), "build", "--project-dir", str(config.DBT_DIR), "--profiles-dir", str(config.DBT_DIR)],
        check=True,
    )


def score_accounts(accounts, snapshots, models) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Current health of active accounts, and the guided-setup queue for new signups."""
    cutoff = pd.Timestamp(config.OBSERVATION_CUTOFF)
    churn_bundle = models["churn"]

    latest = (snapshots[snapshots.cancelled_date.isna()]
              .sort_values("month_index").groupby("account_id").tail(1))
    latest = latest[latest.snapshot_date >= cutoff - pd.Timedelta(days=30)].reset_index(drop=True)
    health = latest[["account_id", "snapshot_date", "channel", "company_size", "plan", "seats", "mrr",
                     "events", "active_days", "usage_trend", "unresolved_3m"]].copy()
    health["churn_probability"] = classifiers.predict(churn_bundle, latest)
    health["margin_at_risk"] = health.churn_probability * health.mrr * 12 * config.GROSS_MARGIN
    health["health"] = np.select(
        [health.churn_probability >= churn_bundle["threshold"],
         health.churn_probability >= churn_bundle["threshold"] / 2],
        ["at_risk", "watch"], "healthy")
    health["drivers"] = [json.dumps(d) for d in classifiers.explain(churn_bundle, latest)]

    by_id = accounts.set_index("account_id").loc[health.account_id].reset_index()
    predicted = value.predict_clv(models["clv"], by_id)
    health[["clv_12m", "clv_low", "clv_high"]] = predicted.to_numpy()
    months = value.survival_curve(models["survival"], by_id, [3, 6, 12])
    health[["survival_3m", "survival_6m", "survival_12m"]] = months

    recent = accounts[(accounts.signup_date > cutoff - pd.Timedelta(days=45))
                      & accounts.cancelled_date.isna()].reset_index(drop=True)
    queue = recent[["account_id", "signup_date", "channel", "company_size", "industry", "initial_plan",
                    "initial_seats", "has_technical_admin", "initial_mrr", "adopted_integrations"]].copy()
    queue = queue.join(uplift.predict(models["uplift"], recent))
    queue = queue.join(decisions.economics(queue, queue.uplift))
    queue["activation_probability"] = classifiers.predict(models["activation"], recent)
    # An account already using integrations has nothing to gain from setup help.
    queue = queue[queue.adopted_integrations == 0].reset_index(drop=True)
    return health, queue


def run(skip_data: bool = False) -> None:
    if not skip_data:
        simulate.write(simulate.simulate())
        build_warehouse()

    accounts = common.prepare(db.read_table("fct_account_early"))
    snapshots = common.prepare(db.read_table("fct_churn_snapshots"))
    truth_dir = config.DATA_DIR / "ground_truth"
    truth_accounts = pd.read_parquet(truth_dir / "accounts.parquet")
    truth_effects = pd.read_csv(truth_dir / "feature_effects.csv")

    tables: dict[str, pd.DataFrame] = {
        "cohort_retention": db.read_table("mart_cohort_retention"),
        "monthly_growth": db.read_table("mart_monthly_growth"),
    }
    metrics: dict = {"observation_cutoff": config.OBSERVATION_CUTOFF, "data": "synthetic"}
    models: dict = {}

    for name, step in [("activation", lambda: classifiers.activation(accounts)),
                       ("churn", lambda: classifiers.churn(snapshots)),
                       ("survival", lambda: value.survival(accounts)),
                       ("clv", lambda: value.clv(accounts)),
                       ("uplift", lambda: uplift.fit(accounts, truth_accounts))]:
        print("fitting", name)
        out = step()
        metrics[name], models[name] = out.pop("metrics"), out.pop("bundle")
        holdout = out.pop("holdout", None)
        if holdout:
            tables["policy_value"] = decisions.policy_value(holdout)
        tables.update({f"{name}_{key}": frame for key, frame in out.items()})

    print("causal analysis")
    metrics["experiment"], tables["experiment_segments"] = causal.experiment(accounts)
    # Simulation-only column: the real average effect in each experiment segment.
    known = accounts[["account_id", "company_size", "has_technical_admin"]].merge(truth_accounts, on="account_id")
    known = known.groupby(["company_size", "has_technical_admin"]).true_uplift.mean()
    segments = tables["experiment_segments"]
    segments["true_effect"] = [known.loc[(r.company_size, int(r.technical_admin))] for r in segments.itertuples()]
    tables["feature_effects"] = causal.feature_effects(accounts, truth_effects, truth_accounts)
    tables["behaviour_drivers"] = classifiers.behaviour_drivers(accounts)
    tables["channel_value"] = value.channel_value(accounts)
    tables["clv_segments"] = value.segments(accounts, models["clv"])

    print("scoring")
    tables["account_health"], tables["intervention_queue"] = score_accounts(accounts, snapshots, models)
    queue = tables["intervention_queue"]
    tables["sensitivity"] = decisions.sensitivity(queue, queue.uplift)
    baseline = metrics["experiment"]["control_retention_6m"]
    metrics["next_experiment"] = {
        "baseline_retention_6m": baseline,
        "accounts_per_arm": {f"{int(e * 100)}pp": decisions.sample_size(baseline, e) for e in (0.03, 0.05, 0.08)},
        "monthly_signups_recent": float(tables["monthly_growth"].new_accounts.tail(6).mean()),
    }
    health = tables["account_health"]
    mature = accounts[accounts.activated.notna()]
    metrics["kpis"] = {
        "accounts_total": int(len(accounts)),
        "accounts_active": int(len(health)),
        "mrr": float(tables["monthly_growth"].mrr.iloc[-1]),
        "activation_rate": float(mature.activated.mean()),
        "retention_6m": float(accounts.retained_6m.mean()),
        "margin_at_risk": float(health.margin_at_risk.sum()),
        "at_risk_accounts": int((health.health == "at_risk").sum()),
    }

    config.ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    for name, frame in tables.items():
        frame.to_parquet(config.ARTIFACTS_DIR / f"{name}.parquet", index=False)
    joblib.dump(models, config.ARTIFACTS_DIR / "models.joblib", compress=3)
    (config.ARTIFACTS_DIR / "metrics.json").write_text(json.dumps(metrics, indent=2, default=float))
    report.write(metrics, tables)
    print("done ->", config.ARTIFACTS_DIR)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skip-data", action="store_true", help="reuse the existing warehouse")
    run(parser.parse_args().skip_data)
