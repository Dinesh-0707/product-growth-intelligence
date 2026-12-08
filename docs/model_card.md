# Model card

Version 1.0. Trained on synthetic data (seed 42). Full numbers: [model_report.md](model_report.md).

## Intended use

Demonstrating how a subscription business could prioritise retention work. Intended users are described in the
[README](../README.md#who-it-is-for).

**Not for use** on real customers, for pricing, credit or eligibility decisions, for judging individual employees,
or for any automated action without a person reviewing it. The models have never seen real subscription data.

## Models

| Model | Predicts | Type | Inputs available at |
|---|---|---|---|
| Activation | activated by day 14 | CatBoost + Platt calibration | day 3 |
| Churn | cancellation within 90 days | CatBoost + Platt calibration | any month end |
| Survival | time to cancellation | Cox proportional hazards | day 30 |
| Value | gross margin, months 1-12 | CatBoost mean and conformalised quantiles | day 30 |
| Uplift | change in 6-month retention from guided setup | shrunk segment differences | signup |

## Performance on later, unseen data

| Model | Result | Baseline |
|---|---|---|
| Activation | PR-AUC 0.81, ROC-AUC 0.80 | logistic regression 0.76 / 0.76 |
| Churn | PR-AUC 0.24, ROC-AUC 0.73 (base rate 9%) | logistic regression 0.24 / 0.73 |
| Survival | concordance 0.75 | none |
| Value | MAE $1,711, 80% interval covers 79% | run-rate average, MAE $2,036 |
| Uplift | Qini above zero on the randomised holdout | random targeting |

## Inputs and sensitive attributes

Company size, industry, plan, seats, acquisition channel, technical-administrator flag, product usage, support and
billing history. No personal names, contact details or protected characteristics. Company size strongly affects
value, so any value-based ranking will favour large accounts.

## Risks

| Risk | What could happen | Mitigation here |
|---|---|---|
| Reading predictions as causes | Investing in a feature that only correlates with loyalty | Causal analysis page; `reports` placebo example |
| Reading SHAP as causes | "Raise active days and churn will fall" | Labelled on the dashboard as explaining the model only |
| Neglecting small accounts | Service is steered to high-value segments | Show risk and value separately; review the policy |
| Intervention harm | Guided setup appears to hurt enterprise accounts | Expected value uses the sign of uplift; do not roll out there |
| Noisy segment estimates | Dropping a segment that does benefit | Intervals shown; underpowered segments called out |
| Drift | Behaviour changes and calibration degrades | No automatic monitoring exists; retrain and re-validate by hand |
| Unprotected API | Anyone with access can read account scores | Local use only; add authentication before exposing it |

## Limitations

See [technical_report.md](technical_report.md#7-limitations). The most important: all training data is simulated,
and the money values rest on assumed margin, cost and account value.
