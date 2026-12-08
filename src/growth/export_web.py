"""Export the numbers behind the React dashboard to one static JSON file.

    python -m growth.export_web

Needs the outputs of `python -m growth.pipeline` (data/raw and models/).
Everything exported is SYNTHETIC, except the GA4 block (aggregates only).

Revenue movements compare two month ends, `window` months apart:
    NRR = (starting MRR + expansion - churned MRR) / starting MRR
over the accounts that were active at the start. The simulator has no
downgrades or reactivations, so contraction is always zero.
"""
from __future__ import annotations

import json

import pandas as pd

from . import config, store

OUTPUT = config.ROOT / "dashboard" / "web" / "public" / "data.json"
SIZES = ["smb", "mid_market", "enterprise"]
WINDOWS = {"monthly": 1, "quarterly": 3, "annual": 12}
PRICE = {"starter": 15.0, "growth": 30.0, "scale": 55.0}


def snapshots(accounts: pd.DataFrame, invoices: pd.DataFrame, cancels: pd.DataFrame) -> dict:
    """Active accounts and their latest invoice at each month end."""
    invoices = invoices.sort_values("invoice_date")
    cancelled = cancels.set_index("account_id").cancelled_date
    size = accounts.set_index("account_id").company_size
    signup = accounts.set_index("account_id").signup_date
    result = {}
    for end in pd.date_range(config.SIM_START, config.OBSERVATION_CUTOFF, freq="ME"):
        latest = invoices[invoices.invoice_date <= end].groupby("account_id").last()
        gone = cancelled[cancelled <= end].index
        latest = latest.loc[~latest.index.isin(gone), ["plan", "seats", "amount"]]
        result[end] = latest.assign(company_size=size.reindex(latest.index),
                                    signup_date=signup.reindex(latest.index))
    return result


def movement(before: pd.DataFrame, after: pd.DataFrame, start: pd.Timestamp) -> dict:
    stayed = before.index.intersection(after.index)
    old, new = before.loc[stayed], after.loc[stayed]
    lost = before.drop(stayed)
    upgrade = new.seats * (new.plan.map(PRICE) - old.plan.map(PRICE))
    seats = (new.seats - old.seats) * old.plan.map(PRICE)
    return {
        "start_mrr": float(before.amount.sum()),
        "start_accounts": int(len(before)),
        "retained_mrr": float(old.amount.sum()),
        "churned_mrr": float(lost.amount.sum()),
        "churned_accounts": int(len(lost)),
        "upgrade_mrr": float(upgrade.sum()),
        "seat_mrr": float(seats.sum()),
        "new_mrr": float(after[after.signup_date > start].amount.sum()),
        "end_mrr": float(after.amount.sum()),
    }


def revenue() -> dict:
    raw = config.DATA_DIR / "raw"
    accounts = pd.read_parquet(raw / "accounts.parquet")
    invoices = pd.read_parquet(raw / "invoices.parquet")
    cancels = pd.read_parquet(raw / "cancellations.parquet")
    for frame, column in [(accounts, "signup_date"), (invoices, "invoice_date"), (cancels, "cancelled_date")]:
        frame[column] = pd.to_datetime(frame[column])
    months = snapshots(accounts, invoices, cancels)
    ends = list(months)

    result: dict = {}
    for segment in ["all", *SIZES]:
        view = {e: f if segment == "all" else f[f.company_size == segment] for e, f in months.items()}
        result[segment] = {
            name: [{"month": ends[i].strftime("%Y-%m"), **movement(view[ends[i - k]], view[ends[i]], ends[i - k])}
                   for i in range(k, len(ends))]
            for name, k in WINDOWS.items()
        }
    return result


def records(frame: pd.DataFrame) -> list[dict]:
    return json.loads(frame.to_json(orient="records", date_format="iso", double_precision=4))


def build() -> dict:
    health = store.table("account_health")
    top = health.sort_values("margin_at_risk", ascending=False).head(100)
    top = records(top[["account_id", "company_size", "channel", "plan", "mrr", "churn_probability",
                       "margin_at_risk", "health", "drivers"]])
    for row in top:
        row["drivers"] = json.loads(row["drivers"])
    metrics = store.metrics()
    ga4_path = config.ARTIFACTS_DIR / "ga4_metrics.json"
    return {
        "as_of": metrics["observation_cutoff"],
        "revenue": revenue(),
        "channels": records(store.table("channel_value")),
        "health": {"counts": health.health.value_counts().to_dict(), "top": top},
        "queue": records(store.table("intervention_queue")[
            ["account_id", "company_size", "channel", "initial_plan", "initial_mrr", "uplift"]]),
        "assumptions": {"gross_margin": config.GROSS_MARGIN, "save_value_factor": config.SAVE_VALUE_FACTOR,
                        "cost": config.INTERVENTION_COST},
        "models": {name: metrics[name] for name in ["activation", "churn"]},
        "ga4": None if not ga4_path.exists() else {
            "metrics": json.loads(ga4_path.read_text()),
            "funnel": records(store.table("ga4_funnel")),
            "channels": records(store.table("ga4_channels")),
        },
    }


def main() -> None:
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(build(), separators=(",", ":")), encoding="utf-8")
    print(f"{OUTPUT} ({OUTPUT.stat().st_size / 1e3:.0f} kB)")


if __name__ == "__main__":
    main()
