# Data warehouse and lineage

PostgreSQL, transformed with dbt (`sql/`). Column-level meanings are in the [data dictionary](data_dictionary.md). Column tests are in
[`sql/models/schema.yml`](../sql/models/schema.yml); cross-table invariants in
[`sql/tests/`](../sql/tests/).

## Lineage (synthetic)

```mermaid
flowchart LR
  gen[src/growth/simulate.py] --> raw[(raw schema)]
  raw --> stg[stg_accounts, stg_users, stg_feature_events,<br>stg_invoices, stg_support_tickets,<br>stg_cancellations, stg_plan_changes,<br>stg_experiment_assignments]
  stg --> early[fct_account_early]
  stg --> month[fct_account_month]
  month --> snap[fct_churn_snapshots]
  early --> snap
  early --> cohort[mart_cohort_retention]
  month --> growthm[mart_monthly_growth]
  stg --> growthm
  early --> models[activation, survival, value,<br>uplift, causal]
  snap --> churn[churn model]
```

## Lineage (real GA4, separate)

```mermaid
flowchart LR
  bq[(BigQuery public sample)] -->|ga4_extract.sql| raw[(raw_ga4.sessions)]
  raw --> stg[stg_ga4_sessions] --> users[mart_ga4_users] --> py[growth/ga4.py]
```

## Tables

| Table | Grain | Used for |
|---|---|---|
| `fct_account_early` | account | signup attributes, early behaviour windows, outcomes |
| `fct_account_month` | account x billing month | usage, support, revenue and trailing features |
| `fct_churn_snapshots` | account x month end, still active | churn features and 90-day label |
| `mart_cohort_retention` | signup month x month number | cohort heatmap |
| `mart_monthly_growth` | calendar month | signups, cancellations, MRR |
| `mart_ga4_users` | GA4 user | first-session behaviour and 14-day outcomes |

## Leakage and censoring rules

| Rule | Where |
|---|---|
| Activation features use days 0-2 only; label uses days 0-13 | `fct_account_early` |
| Value and survival features use days 0-29; outcomes start at day 30 | `fct_account_early` |
| Outcomes are null until the whole window is observable, for churners and survivors alike | all outcome columns |
| Churn snapshot features only look backwards | `fct_account_month` window functions |
| Uplift features are fixed at signup, before treatment | `src/growth/modeling/uplift.py` |
| Train, validation and test are split by time (churn has 3-month gaps) | `src/growth/modeling/classifiers.py` |

To browse dbt's own documentation:

```powershell
dbt docs generate --project-dir sql --profiles-dir sql
```

```powershell
dbt docs serve --project-dir sql --profiles-dir sql
```
