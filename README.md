# Product Growth Intelligence

**Which behaviours lead to long-term customer value, and where should a subscription business invest next?**

A data warehouse, validated models, a causal analysis, a prediction API and an interactive decision simulator.

**[Open the live dashboard](https://dinesh-0707.github.io/product-growth-intelligence/)** (React, hosted on GitHub Pages)

> **The subscription data is synthetic.** It comes from a documented generator with known cause and effect, so the
> methods can be checked against the truth. None of those results are evidence about a real business. A separate
> analysis uses Google's obfuscated GA4 e-commerce sample.

![Dashboard walkthrough](docs/demo/demo.gif)

[Full demonstration video](docs/demo/demo.webm)

## Business problem

A subscription software company is acquiring users but does not know which behaviours lead to long-term value.
Marketing wants better acquisition decisions. Product wants to know which features improve activation and
retention. Spending on the wrong one is easy, because features used by loyal customers look as if they create
loyalty.

## Who it is for

| User | Decision | Where to look |
|---|---|---|
| Marketing lead | Which channels deserve budget | Channels tab |
| Product manager | Which features to invest in or test | [Notebook 02](notebooks/02_correlation_vs_causation.ipynb) |
| Customer success | Which accounts to contact first | Account health tab, `GET /accounts` |
| Growth or finance lead | Whether an intervention pays for itself | Decision simulator tab |

## Answers

| Question | Answer | How much to trust it |
|---|---|---|
| Which channels bring valuable customers? | Referral and organic return the most per acquisition dollar; paid social the least. | Observed averages, not marginal returns |
| Which early behaviours predict activation and retention? | Activation: teammates active and breadth of features in the first 3 days. Retention: days active in the first 30 and integration adoption. | Prediction, not cause |
| Which features relate to expansion or cancellation? | Automation goes with expansion, integrations with staying. `reports` *looks* protective and does nothing. | [Correlation vs causation](docs/technical_report.md#3-correlation-is-not-causation) |
| Which segments have the greatest value? | Enterprise by a wide margin, then mid-market. | 12-month margin with intervals |
| What should the company test? | A cheaper, self-serve integration setup for non-technical SMB accounts. | The assisted version works but mostly costs more than it returns |

## Architecture

```mermaid
flowchart TD
  subgraph sources [Sources, never joined]
    ga4[(Google GA4 sample<br>obfuscated e-commerce)]
    gen[Synthetic SaaS generator]
  end
  ga4 -->|sql/ga4_extract.sql| pg
  gen --> pg[(PostgreSQL raw schemas)]
  pg --> dbt[dbt: staging and marts<br>with data quality tests]
  dbt --> train[Training and validation<br>activation, churn, survival,<br>value, uplift, causal]
  train --> art[models/]
  art --> api[FastAPI]
  art --> web[React dashboard on GitHub Pages<br>and decision simulator]
  art --> dash[Streamlit analysis app]
```

## Repository layout

| Folder | Contents |
|---|---|
| `data/` | Where data is generated; nothing committed |
| `sql/` | dbt project: transformations, tests, GA4 extract query |
| `notebooks/` | Executed walk-throughs of the main findings |
| `src/growth/` | Generator, loading, modelling, decisions, reports |
| `models/` | Trained models, metrics and scored tables the apps read |
| `api/` | FastAPI prediction service |
| `dashboard/` | React dashboard (`web/`) and Streamlit analysis app |
| `tests/` | Unit, API, dashboard and GA4 tests |
| `docs/` | Reports, data dictionary, model card, demo |

## Validation and results

Every score is on data the model did not train on. Splits are by time; churn uses three-month gaps so one period's
label window cannot reach the next. Champions are chosen on validation data, never on test. Causal and uplift
methods are also scored against the simulator's known truth.

| Task | Baseline | Advanced model |
|---|---|---|
| Activation (ROC-AUC / PR-AUC) | Logistic 0.76 / 0.76 | CatBoost **0.80 / 0.81** |
| Churn within 90 days (ROC-AUC / PR-AUC) | Logistic 0.73 / 0.24 | CatBoost 0.73 / 0.24 (no real gain) |
| 12-month value (MAE) | Run-rate average $2,036 | CatBoost **$1,711** |
| Time to cancellation | - | Cox, concordance 0.75 |
| Guided setup experiment | - | +3.3 points retention (95% CI 0.9 to 5.7) |
| GA4: returns within 14 days (ROC-AUC) | Logistic 0.59 | CatBoost **0.63** |

Full tables: [model report](docs/model_report.md). Interpretation, limitations and recommended experiments:
[technical report](docs/technical_report.md).

## Run it

### React dashboard

Requires Node 20 or later. It is a static site that reads `dashboard/web/public/data.json`.

```powershell
cd dashboard/web
```

```powershell
npm install
```

```powershell
npm run dev
```

After retraining, refresh its data with `python -m growth.export_web`, then publish from `dashboard/web` with
`npm run deploy` (builds and pushes to the `gh-pages` branch).

### Python apps

Requires Python 3.12. Docker is needed to rebuild the data and models; the dashboard and API run from the
committed `models/` folder without it.

```powershell
py -3.12 -m venv "$env:USERPROFILE\.venvs\growth"
```

```powershell
& "$env:USERPROFILE\.venvs\growth\Scripts\Activate.ps1"
```

```powershell
pip install -r requirements.txt
```

```powershell
streamlit run dashboard/app.py
```

```powershell
uvicorn api.main:app --port 8000
```

### Reproduce the training

Generates the data, loads PostgreSQL, runs dbt, trains and validates every model and rewrites the model report.
Fixed seed; about 7 minutes on a laptop.

```powershell
docker compose up -d --wait postgres
```

```powershell
python -m growth.pipeline
```

### GA4 data (optional)

Run [`sql/ga4_extract.sql`](sql/ga4_extract.sql) in the BigQuery sandbox (no payment card needed), choose
**Save results > CSV (Google Drive)**, download the file, then:

```powershell
python -m growth.ga4 --file path\to\export.csv
```

The direct local download is size-limited and gives only part of the extract.

### Tests

```powershell
pytest
```

The GA4 transformation test runs only with `GA4_TEST=1`, and skips itself if real GA4 data is already loaded.

## API

| Endpoint | Returns |
|---|---|
| `GET /accounts` | Active accounts by margin at risk |
| `GET /accounts/{id}` | Churn risk, SHAP drivers, value interval, survival, recommended action |
| `POST /predict/uplift` | Expected effect and value of guided setup for a new signup |
| `GET /interventions?budget=` | Prioritised target list within a budget |

There is no authentication. Do not expose it publicly.

## Documentation

- [Datasets, licences and limitations](docs/datasets.md)
- [Data dictionary](docs/data_dictionary.md) and [warehouse lineage](docs/warehouse.md)
- [Synthetic data generator and assumptions](docs/synthetic_data.md)
- [Model comparison and validation report](docs/model_report.md)
- [Technical report](docs/technical_report.md)
- [Model card](docs/model_card.md)
