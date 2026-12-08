# Technical report

All numbers refer to the synthetic data with seed 42. Full tables are in [model_report.md](model_report.md),
which the pipeline regenerates; if the data or code changes, treat that file as correct and revisit the prose here
and the "What to test next" panel on the dashboard.

## 1. Approach

| Task | Method | Baseline | Validation |
|---|---|---|---|
| Activation (day 3 -> day 14) | CatBoost, Platt calibrated | Logistic regression | Later signup cohorts |
| Churn (next 90 days) | CatBoost, Platt calibrated | Logistic regression | Later months, 3-month gaps |
| Time to cancellation | Cox proportional hazards from day 30 | - | Later cohorts |
| Value (months 1-12 margin) | CatBoost on value / run-rate, conformalised quantiles | Run-rate x average; ridge | Later cohorts |
| Feature effects | Naive, doubly robust (AIPW), experiment | Naive | Simulator truth |
| Intervention targeting | Segment rule, T-learners | Treat all / nobody | 40% randomised holdout, Qini |

Explanations use TreeSHAP values as computed by CatBoost.

## 2. What the models can and cannot do

- **Activation** is usefully predictable by day 3 (ROC-AUC about 0.80, well calibrated).
- **Churn is hard.** ROC-AUC is about 0.73 and PR-AUC about 0.24 against a 9% base rate. Contacting the riskiest
  10% reaches under a third of churners, and fewer than a third of those contacted would have cancelled. The median
  warning is about seven weeks.
- **CatBoost does not beat logistic regression on churn** in any way that matters. The simpler model is an equally
  defensible choice.
- **Value** predictions are unbiased in total and the 80% interval covers about 80%, but the interval for a single
  account is wide. Use them for segments and ranking, not for promises about one customer.
- **Survival** ranks reasonably (C-index about 0.75). `active_days_d0_29` violates proportional hazards: early
  activity matters less as accounts age.

## 3. Correlation is not causation

Effect on 6-month retention, percentage points:

| Feature | Naive | Adjusted (signup only) | Adjusted (+ early activity) | **Truth** |
|---|---|---|---|---|
| Reports | +21 | +20 | +14 | **0** |
| Integrations | +24 | +24 | +20 | **+15** |
| Automation | +18 | +18 | +14 | **+6** |
| Collaboration | +13 | +12 | +6 | **+8** |

What this shows:

1. **A confident, precise and completely wrong answer is easy to produce.** The adjusted interval for `reports`
   (about +12 to +17) excludes zero. A product team would have invested in it.
2. **Adjustment only removes what you measure.** Adding the hidden intent variable (impossible outside a
   simulation) brings `reports` to about 0 and `integrations` to about 15.
3. **More controls are not always better.** First-3-day activity can include use of the feature being studied.
   Controlling for it moved `collaboration` below the truth.
4. **An E-value is a prompt for judgement, not a pass mark.** `reports` has an E-value of about 2: a confounder of
   roughly that strength would explain it, and here one exists.
5. **Randomisation settles it, within its precision.** The experiment shows guided setup raises integration
   adoption by about 22 points and retention by about 3 (95% CI about 1 to 6).

The instrumental-variable figure in `metrics.json` (retention effect per induced adoption) assumes setup affects
retention only through adoption. The enterprise friction breaks that assumption, and its uncertainty is large, so
it is not used for decisions.

## 4. Intervention decision

`expected value = uplift x value of a saved account - cost`

Assumed, not measured: 80% gross margin; a saved account is worth half a year of run-rate margin; assisted setup
costs $80 (SMB), $150 (mid-market) or $400 (enterprise).

- The clearest benefit is in **non-technical SMB** accounts, but a typical one is too small to repay $80 of
  assistance.
- Under the base assumptions only a handful of recent signups clear break-even. The conclusion is sensitive: more
  uplift, lower cost or a higher account value changes the count a great deal. Use the dashboard sliders.
- **Enterprise:** no evidence of benefit and some of harm. Do not roll out.
- On the randomised holdout, the dollar intervals for all policies overlap widely. A few large accounts dominate
  revenue. The experiment can say the setup helps retention on average, **not** which targeting policy earns most.
- Segment effects are noisy. Non-technical mid-market accounts showed no effect although the true effect is about
  +4.5 points: an underpowered subgroup, not proof of no effect.

## 5. Recommended experiments

1. **Self-serve integration setup, non-technical SMB.** Randomise at account level, 50/50. Primary metric:
   6-month retention. Early indicator: integration adoption at day 30. A self-serve version is a different
   treatment, so its effect must be measured again.
2. **Assisted setup, non-technical mid-market only.** About 1,200 accounts per arm detects 5 points. At current
   volume this takes many months of recruitment plus seven months of follow-up; consider day-30 adoption as a
   gating metric.
3. **Retention outreach to high-risk accounts.** The churn model says who may leave, not who can be persuaded. Hold
   out a random control group from the first day, then fit uplift on the result.
4. **Do not build more `reports` features for retention** without a test, for example a randomised prompt to use
   them.
5. **Channel budget:** move spend in steps by region or week and measure the marginal value per dollar.

Fix the sample size, primary metric and analysis date in advance. Check that arm sizes match the planned split.

## 6. Real data: GA4 sample

A separate analysis of Google Merchandise Store sessions, 1 November 2020 to 31 January 2021. It is e-commerce
data and supports no conclusion about the SaaS questions above.

- Extract: 360,129 sessions, 270,154 users, 4,295,584 events. 230,014 users have a full 14-day follow-up.
- First-session funnel (steps counted separately, not strictly nested): 20% viewed an item, 3.5% added to cart,
  2.6% began checkout, 0.8% purchased.
- 16.7% returned within 14 days; 0.7% purchased in a later session within 14 days.
- **Channels barely differ.** 14-day revenue per user runs from $1.12 to $1.37 and all 95% intervals overlap.
  About one user in five has an obfuscated or deleted channel.

| Predicting from the first session (test period) | Model | ROC-AUC | PR-AUC | Base rate |
|---|---|---|---|---|
| Returns within 14 days | Logistic regression | 0.59 | 0.21 | 13.5% |
| Returns within 14 days | CatBoost | 0.63 | 0.25 | 13.5% |
| Buys later within 14 days | Logistic regression | 0.79 | 0.033 | 0.28% |
| Buys later within 14 days | CatBoost | 0.88 | 0.041 | 0.28% |

Returning is only weakly predictable. Later purchase ranks well, but it is so rare that precision stays very low.
The test period has far fewer later purchases than the three months as a whole (0.28% against 0.70%), consistent
with a shift in shopping behaviour after the holiday season, so a model trained on one season needs rechecking on
the next.

## 7. Limitations

- The subscription data is simulated. Effect sizes, rankings and money values carry no real-world information.
- The generator is simpler than reality (see [synthetic_data.md](synthetic_data.md)), which flatters models.
- Value is a 12-month horizon from day 30, not an unbounded lifetime value, and is not discounted.
- Cohort splits for value and survival are not a strict "as-of date" backtest: some training outcomes complete
  after the first test signups. The churn split is strict.
- One seed and one holdout split. Repeating over seeds would show how much conclusions move.
- Channel comparisons are observational averages.
- GA4 is e-commerce data from late 2020 with obfuscated fields. "First session" means first within the sample.
  It demonstrates event-data engineering and says nothing about SaaS behaviour.
- The API has no authentication, rate limiting or monitoring. Models are retrained by hand.
