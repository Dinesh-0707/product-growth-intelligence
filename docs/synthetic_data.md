# Synthetic B2B SaaS data: generator and assumptions

Source: [`src/growth/simulate.py`](../src/growth/simulate.py). Same seed, same data.

**Everything here is invented.** The coefficients were chosen to create a realistic and instructive problem, not
estimated from any company. A model that performs well on this data has only shown that it can recover this
generator.

## Scope

- 16,000 accounts signing up between 2024-01-01 and 2026-11-30, with volume rising over time
- Observation cutoff 2026-11-30: nothing after it is recorded (right censoring)
- Tables: `accounts`, `users`, `feature_events`, `plans`, `plan_changes`, `invoices`, `support_tickets`,
  `cancellations`, `experiment_assignments`

## Hidden variables

| Variable | Effect | Visible to models? |
|---|---|---|
| `intent` (how serious the buyer is; shifted by channel) | more feature use, more teammates, less churn, more expansion | **No** |
| `tech` (technical maturity) | more integration, automation and API use | Only as a noisy `has_technical_admin` flag |
| `engagement` (monthly, autocorrelated) | drives usage volume and churn | Only through usage |

`intent` is the confounder: it makes adopters of almost any feature look more loyal.

## Causal structure of churn

Monthly log-odds of cancelling, from the second billing month:

| Driver | Coefficient |
|---|---|
| Baseline | -2.95 |
| Intent (per SD) | -0.55 |
| Integrations adopted | **-0.80** |
| Collaboration adopted | **-0.40** |
| Automation adopted | **-0.30** |
| Reports, dashboards, API access | **0** (placebo features) |
| SMB / enterprise | +0.25 / -0.50 |
| First three months | +0.35 |
| Engagement (per unit) | -0.85 |
| Each unresolved ticket this month (max 2) | +0.35 |

## The randomised experiment

Accounts signing up between 2025-06-01 and 2026-04-30 were assigned 50/50 to `control` or `guided_setup`.

- Raises the log-odds of adopting integrations by 1.6 (no technical admin), 0.35 (technical admin) or 0.10
  (enterprise)
- Adds friction for enterprise accounts (+0.30 on monthly churn log-odds)

So the true effect is positive for non-technical SMB and mid-market accounts, near zero for technical ones and
negative for enterprise. This is a **simulated** experiment: it demonstrates the analysis, not a real result.

## Simplifications that matter

- No cancellation before day 30 (the first month is prepaid). This gives a clean landmark for survival and value
  models. Real products see earlier cancellations and refunds.
- Features are adopted, or not, in the first 30 days and the churn effect is permanent from then.
- No seasonality, price changes, competitors, reactivation or downgrades.
- Expansion is applied at the start of a billing period; failed payments do not cause churn.
- Acquisition cost is drawn independently per account; there are no diminishing returns to spend.

## Deliberate data quality problems

- 0.5% of feature events are delivered twice
- 2% of channel values have inconsistent capitalisation
- 3% of industry values are missing

The dbt staging models fix these and tests guard the result.

## Ground truth

`data/ground_truth/` holds each account's `latent_intent`, its expected 6-month retention under both arms and the
true average effect of each feature (Monte Carlo under do-interventions). These files are **never loaded into the
warehouse or used as model inputs**. They are used only to score the causal and uplift methods.
