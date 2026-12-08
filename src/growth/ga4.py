"""Real behavioural data: Google's public GA4 sample.

    python -m growth.ga4 --project YOUR_GCP_PROJECT   # query BigQuery (needs `gcloud auth application-default login`)
    python -m growth.ga4 --file sessions.csv          # or load an export of sql/ga4_extract.sql

Kept completely separate from the synthetic SaaS data: own raw schema, own dbt
models, own outputs. Nothing here is joined to or mixed with simulated records.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

import pandas as pd

from . import config, db
from .modeling import common

NUMERIC = ["events", "page_views", "item_views", "searches", "add_to_carts", "checkouts",
           "first_session_purchases", "engagement_seconds"]
CATEGORICAL = ["channel", "device", "country"]


def extract(project: str) -> pd.DataFrame:
    from google.cloud import bigquery

    sql = (config.DBT_DIR / "ga4_extract.sql").read_text()
    job = bigquery.Client(project=project).query(
        sql, job_config=bigquery.QueryJobConfig(maximum_bytes_billed=20 * 1024**3)
    )
    return job.result().to_dataframe()


def build(sessions: pd.DataFrame) -> None:
    db.copy_frame(db.engine(), sessions, "raw_ga4", "sessions")
    dbt = Path(sys.executable).with_name("dbt.exe" if sys.platform == "win32" else "dbt")
    subprocess.run(
        [str(dbt), "build", "--project-dir", str(config.DBT_DIR), "--profiles-dir", str(config.DBT_DIR),
         "--vars", "{ga4_enabled: true}", "--select", "path:models/ga4"],
        check=True,
    )


def analyse(users: pd.DataFrame) -> tuple[dict, dict[str, pd.DataFrame]]:
    users = users.copy()
    users["first_date"] = pd.to_datetime(users.first_date)
    for column in ["engagement_seconds", "first_session_revenue", "revenue_total_14d"]:
        users[column] = users[column].astype(float)
    top = users.country.value_counts().head(15).index
    users["country"] = users.country.where(users.country.isin(top), "other")

    channels = users.groupby("channel").agg(
        users=("user_pseudo_id", "size"), return_rate=("returned_14d", "mean"),
        later_purchase_rate=("purchased_later_14d", "mean"), revenue_per_user=("revenue_total_14d", "mean"),
    ).reset_index().sort_values("revenue_per_user", ascending=False)

    intervals = [common.bootstrap_ci(users.revenue_total_14d[users.channel == c].to_numpy())
                 for c in channels.channel]
    channels["revenue_low"] = [low for low, _ in intervals]
    channels["revenue_high"] = [high for _, high in intervals]

    columns = NUMERIC + CATEGORICAL
    q1, q2 = users.first_date.quantile([0.6, 0.8])
    train = users[users.first_date <= q1]
    valid = users[(users.first_date > q1) & (users.first_date <= q2)]
    test = users[users.first_date > q2]
    metrics: dict = {"users": int(len(users)), "split": {"train": len(train), "valid": len(valid), "test": len(test)}}
    importance = []
    for target in ["returned_14d", "purchased_later_14d"]:
        base = common.logistic(NUMERIC, CATEGORICAL).fit(train[columns], train[target])
        boost = common.catboost(CATEGORICAL).fit(train[columns], train[target],
                                                 eval_set=(valid[columns], valid[target]))
        metrics[target] = {}
        for name, model in [("logistic_regression", base), ("catboost", boost)]:
            calibrator = common.Platt().fit(model.predict_proba(valid[columns])[:, 1], valid[target])
            probability = calibrator.transform(model.predict_proba(test[columns])[:, 1])
            metrics[target][name] = common.classification_metrics(test[target], probability)
        sample = test.sample(min(4000, len(test)), random_state=config.SEED)
        values = abs(common.shap_values(boost, sample[columns], CATEGORICAL)).mean(axis=0)
        importance += [(target, c, float(v)) for c, v in zip(columns, values)]

    funnel = pd.DataFrame({
        "step": ["Visited", "Viewed an item", "Added to cart", "Began checkout", "Purchased"],
        "users": [len(users), int((users.item_views > 0).sum()), int((users.add_to_carts > 0).sum()),
                  int((users.checkouts > 0).sum()), int((users.first_session_purchases > 0).sum())],
    })
    return metrics, {
        "ga4_channels": channels,
        "ga4_funnel": funnel,
        "ga4_importance": pd.DataFrame(importance, columns=["target", "feature", "mean_abs_shap"]),
    }


def read_export(path: str) -> pd.DataFrame:
    if path.endswith(".parquet"):
        return pd.read_parquet(path)
    # GA4 user ids look like decimals ("1234.5670"); parsing them as numbers would corrupt them.
    return pd.read_csv(path, dtype={"user_pseudo_id": str})


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--project", help="Google Cloud project that runs the query")
    source.add_argument("--file", help="CSV or parquet export of the extract query")
    args = parser.parse_args()
    if args.project:
        sessions = extract(args.project)
    else:
        sessions = read_export(args.file)
    print(f"{len(sessions):,} sessions")
    build(sessions)
    metrics, tables = analyse(db.read_table("mart_ga4_users"))
    config.ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    for name, frame in tables.items():
        frame.to_parquet(config.ARTIFACTS_DIR / f"{name}.parquet", index=False)
    (config.ARTIFACTS_DIR / "ga4_metrics.json").write_text(json.dumps(metrics, indent=2, default=float))
    print("GA4 outputs written to", config.ARTIFACTS_DIR)


if __name__ == "__main__":
    main()
