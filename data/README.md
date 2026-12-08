# Data

No data files are committed. Both sources are rebuilt or downloaded.

| Folder | Contents | How to get it |
|---|---|---|
| `raw/` | Synthetic SaaS tables | `python -m growth.pipeline` |
| `ground_truth/` | The simulator's hidden variables, used only to score methods | same |
| (your choice) | GA4 session export, about 40 MB | run [`sql/ga4_extract.sql`](../sql/ga4_extract.sql) in BigQuery |

Sources, licences and limitations: [docs/datasets.md](../docs/datasets.md).
