# Governance Cockpit

A Databricks App (Streamlit) that gives the central Data Governor a 360° view of the health of the
data mesh estate in Collibra. Runs are started manually from the app; results and run history are
stored in Unity Catalog.

- Domain language: [CONTEXT.md](CONTEXT.md)
- Spec and diagrams: [docs/spec.md](docs/spec.md), [docs/design.md](docs/design.md)
- Tickets: [.scratch/governance-cockpit/issues](.scratch/governance-cockpit/issues)

## Governance Checks

| Check | What it flags |
| --- | --- |
| Contract Misalignment | Contract manifest purpose/limitations that differ from the contract's or its ports' descriptions |
| Unmonitored Port | Ports in Test, Pre-Production or Production with no DQ Metric linked directly |
| Status Mismatch | Production ports with a linked DQ Metric not in Production |
| Description Audit | Product and port descriptions a Dummy Reader can't understand (AI judge) |
| Distinctness Check | Lookalike Pairs (lineage or embedding similarity) whose descriptions don't explain how they differ (AI judge) |

## Layout

- `app.py`: the Streamlit app (Overview grid, Findings, Run history)
- `governance_cockpit/engine.py`: the Governance Check engine, the single tested seam
- `governance_cockpit/rules.py`, `audit.py`, `distinctness.py`: the checks
- `governance_cockpit/collibra.py` (read-only reader), `store.py` (Unity Catalog), `ai.py` (Databricks
  Foundation Model APIs), `runner.py` (background runs), `settings.py` (all IDs and options, env-overridable)

## Deploy to Databricks Apps (dev workspace)

1. Create the secret scope `governance-cockpit` with keys `collibra-user` and `collibra-password`.
2. Create an app from this folder. Under **App resources**, add the SQL warehouse as `sql-warehouse` and
   the two secrets as `collibra-user` and `collibra-password` (see [app.yaml](app.yaml)).
3. Grant the app's service principal `USE CATALOG` and `CREATE SCHEMA` on the catalog set in
   `COCKPIT_CATALOG` (default `main`), and `CAN QUERY` on the judge and embedding serving endpoints.
4. Deploy, open the app and press **Run checks**.

The app's workspace must be able to reach Collibra over HTTPS.

## Develop

```powershell
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt pytest mypy types-requests types-PyYAML
.\.venv\Scripts\python -m pytest -q
.\.venv\Scripts\python -m mypy governance_cockpit app.py --ignore-missing-imports
```

Tests exercise the engine with an in-memory Estate and a scripted AI; nothing reaches Collibra or
Databricks.
