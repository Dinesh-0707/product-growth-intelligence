"""Write docs/data_dictionary.md from the live warehouse.

    python -m growth.dictionary

Column names and types come from PostgreSQL, meanings from this file. A column
without a description is an error, so the document cannot silently fall behind.
"""
from __future__ import annotations

import re

import pandas as pd

from . import config, db

TABLES = {
    "raw.accounts": "One row per customer account at signup, as generated (synthetic).",
    "raw.users": "People inside an account (synthetic).",
    "raw.feature_events": "Feature use per user per day, including injected duplicates (synthetic).",
    "raw.plans": "Price list (synthetic).",
    "raw.plan_changes": "Seat and plan expansions (synthetic).",
    "raw.invoices": "One invoice per 30-day billing period (synthetic).",
    "raw.support_tickets": "Support interactions (synthetic).",
    "raw.cancellations": "At most one cancellation per account (synthetic).",
    "raw.experiment_assignments": "Randomised arm for the guided setup test (synthetic).",
    "raw_ga4.sessions": "One row per session, extracted from Google's obfuscated GA4 sample.",
    "analytics.stg_accounts": "Cleaned accounts.",
    "analytics.stg_users": "Typed users.",
    "analytics.stg_feature_events": "Deduplicated feature events.",
    "analytics.stg_plan_changes": "Typed expansions.",
    "analytics.stg_invoices": "Typed invoices.",
    "analytics.stg_support_tickets": "Typed tickets.",
    "analytics.stg_cancellations": "Typed cancellations.",
    "analytics.stg_experiment_assignments": "Typed experiment assignments.",
    "analytics.stg_ga4_sessions": "GA4 sessions with a tidy channel grouping.",
    "analytics.fct_account_early": "One row per account: signup attributes, early behaviour and outcomes.",
    "analytics.fct_account_month": "One row per account per billing period.",
    "analytics.fct_churn_snapshots": "Active accounts at each period end, with the 90-day churn label.",
    "analytics.mart_cohort_retention": "Logo retention by signup month.",
    "analytics.mart_monthly_growth": "Signups, cancellations and revenue by month.",
    "analytics.mart_ga4_users": "One row per GA4 user: first observed session and the following 14 days.",
}

COLUMNS = {
    "account_id": "Account identifier", "user_id": "User identifier", "event_id": "Event row identifier",
    "invoice_id": "Invoice identifier", "ticket_id": "Ticket identifier", "signup_date": "Date the account signed up",
    "channel": "Acquisition channel (GA4 tables: grouped from the first traffic medium)",
    "company_size": "smb, mid_market or enterprise", "industry": "Industry; 'unknown' when missing",
    "initial_plan": "Plan chosen at signup", "plan": "starter, growth or scale", "old_plan": "Plan before the change",
    "new_plan": "Plan after the change", "initial_seats": "Seats bought at signup", "seats": "Paid seats",
    "old_seats": "Seats before the change", "new_seats": "Seats after the change",
    "has_technical_admin": "Whether the account has a technical administrator",
    "acquisition_cost": "USD spent to acquire the account", "price_per_seat": "USD per seat per month",
    "created_date": "Date the user was created", "role": "admin or member", "event_date": "Date of use",
    "feature": "Product feature used", "event_count": "Uses of the feature by that user on that day",
    "change_date": "Date the expansion took effect", "invoice_date": "Invoice date (start of billing period)",
    "amount": "Invoice amount, USD", "status": "paid or failed", "opened_date": "Date the ticket was opened",
    "category": "Ticket category", "resolved": "Whether the ticket was resolved",
    "hours_to_response": "Hours until first response", "cancelled_date": "Cancellation date; null if still active",
    "reason": "Stated cancellation reason", "experiment": "Experiment name", "arm": "control or guided_setup",
    "assigned_date": "Date of random assignment", "experiment_arm": "Experiment arm; null outside the test",
    "initial_mrr": "Monthly recurring revenue at signup, USD", "mrr": "Monthly recurring revenue, USD",
    "activated": "1 if >=3 active days, >=2 active users and a core feature in days 0-13; null if not observable",
    "churned": "1 if the account has cancelled by the observation cutoff",
    "tenure_days": "Days from signup to cancellation or cutoff",
    "retained_6m": "1 if no cancellation before day 210; null if not observable",
    "expanded_6m": "1 if expanded before day 210; null if not observable",
    "margin_m1_12": "Gross margin from paid invoices in days 30-389, USD; null if not observable",
    "margin_to_date": "Gross margin from all paid invoices, USD", "month_index": "Billing period number, 0 = first",
    "period_start": "First day of the billing period", "period_end": "Last day of the billing period",
    "failed_payment": "1 if the period's invoice failed", "events": "Number of events in the window or period",
    "active_users": "Distinct users active in the period", "active_days": "Distinct days with use in the period",
    "features_used": "Distinct features used in the period", "tickets": "Tickets opened in the period",
    "unresolved_tickets": "Tickets in the period left unresolved",
    "cancelled_in_period": "Whether cancellation fell in this period",
    "is_complete": "Whether the whole period is before the observation cutoff",
    "events_prev": "Events in the previous period", "events_avg_prev3": "Mean events over the three previous periods",
    "usage_trend": "Events now divided by the recent average plus one",
    "active_days_avg3": "Mean active days over the last three periods",
    "tickets_3m": "Tickets in the last three periods", "unresolved_3m": "Unresolved tickets in the last three periods",
    "failed_payments_3m": "Failed invoices in the last three periods", "seats_added": "Seats gained since signup",
    "snapshot_date": "As-of date of the prediction (period end)",
    "churn_90d": "1 if cancelled within 90 days of the snapshot; null if not observable",
    "cohort_month": "Signup month", "month_number": "Months since signup", "accounts": "Accounts in the cohort",
    "retention": "Share of the cohort still subscribed", "month": "Calendar month",
    "new_accounts": "Signups in the month", "cancellations": "Cancellations in the month",
    "active_accounts": "Accounts active at month end",
    "user_pseudo_id": "Anonymous GA4 user identifier", "session_id": "GA4 session number",
    "session_key": "User and session identifier combined", "session_date": "Date of the session",
    "session_start_us": "Session start, microseconds since 1970", "first_source": "User's first traffic source",
    "first_medium": "User's first traffic medium", "device": "Device category", "country": "Country",
    "page_views": "page_view events", "item_views": "view_item events", "searches": "view_search_results events",
    "add_to_carts": "add_to_cart events", "checkouts": "begin_checkout events", "purchases": "purchase events",
    "revenue": "Purchase revenue, USD", "engagement_seconds": "Engaged time in seconds",
    "first_date": "Date of the first session in the sample", "first_session_purchases": "Purchases in that session",
    "first_session_revenue": "Revenue in that session, USD", "returned_14d": "1 if another session within 14 days",
    "purchased_later_14d": "1 if a purchase in a later session within 14 days",
    "revenue_total_14d": "Revenue from the first session and the next 14 days, USD",
}

WINDOWS = {"d0_2": "days 0-2", "d0_13": "days 0-13", "d0_29": "days 0-29"}
MEASURES = {"events": "Feature events", "active_days": "Distinct active days", "active_users": "Distinct active users",
            "features_used": "Distinct features used", "used_core": "1 if a core feature was used",
            "tickets": "Support tickets", "unresolved": "Unresolved tickets"}


def describe(column: str) -> str:
    if column in COLUMNS:
        return COLUMNS[column]
    if match := re.fullmatch(r"used_(.+)_(d0_2)", column):
        return f"1 if {match[1]} was used in {WINDOWS[match[2]]}"
    if match := re.fullmatch(r"adopted_(.+)", column):
        return f"1 if {match[1]} was used in days 0-29"
    if match := re.fullmatch(r"(.+)_(d0_2|d0_13|d0_29)", column):
        return f"{MEASURES[match[1]]} in {WINDOWS[match[2]]}"
    raise KeyError(f"No description for column '{column}'. Add it to growth/dictionary.py.")


def main() -> None:
    columns = pd.read_sql(
        "select table_schema, table_name, column_name, data_type from information_schema.columns "
        "where table_schema in ('raw', 'raw_ga4', 'analytics') order by ordinal_position", db.engine())
    columns["table"] = columns.table_schema + "." + columns.table_name
    lines = ["# Data dictionary", "",
             "Generated by `python -m growth.dictionary`. Transformations are in [`sql/models/`](../sql/models/); "
             "lineage is in [warehouse.md](warehouse.md). `raw` and `analytics` account tables are synthetic; "
             "`raw_ga4` and `*ga4*` tables come from Google's sample and are never joined to them.", ""]
    for table, summary in TABLES.items():
        rows = columns[columns["table"] == table]
        if rows.empty:
            raise RuntimeError(f"{table} is not in the warehouse. Run the pipeline and the GA4 load first.")
        lines += [f"## `{table}`", "", summary, "", "| Column | Type | Meaning |", "|---|---|---|"]
        lines += [f"| `{r.column_name}` | {r.data_type} | {describe(r.column_name)} |" for r in rows.itertuples()]
        lines.append("")
    undocumented = sorted(set(columns["table"]) - set(TABLES))
    if undocumented:
        raise RuntimeError(f"Tables missing from the dictionary: {undocumented}")
    path = config.REPORTS_DIR / "data_dictionary.md"
    path.write_text("\n".join(lines), encoding="utf-8")
    print(f"{len(TABLES)} tables -> {path}")


if __name__ == "__main__":
    main()
