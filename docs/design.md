# Governance Cockpit — Design (mock-up)

Vocabulary is defined in [CONTEXT.md](../CONTEXT.md).

## Purpose

Give a central Data Governor one page showing every Finding across the data mesh estate in
Collibra, produced by a set of Governance Checks run on demand.

## Collibra model the checks read

```mermaid
erDiagram
    DATA_PRODUCT ||--o{ PRODUCT_PORT : "exposes (050040)"
    PRODUCT_PORT }o--o{ DATA_PRODUCT : "is input port for (050041)"
    DATA_CONTRACT ||--o{ PRODUCT_PORT : "governs (050044)"
    PRODUCT_PORT ||--o{ DQ_METRIC : "complies to (007018, target type 031107)"
    DATA_PRODUCT }o--|| OWNER : "Owner responsibility"
```

## Governance Checks

| Check | Scope | Finding when | Severity |
|---|---|---|---|
| Contract Misalignment | All Data Contracts | Manifest purpose/limitations differ from contract Description/Limitation, or from a governed port's Description; manifest unreadable. One Finding per mismatch. | Fail |
| Unmonitored Port | Ports in Test, Pre-Production, Production | No DQ Metric linked directly to the port | Fail |
| Status Mismatch | Ports in Production | Any linked DQ Metric not in Production | Fail |
| Description Audit (AI) | All Data Products and Ports, any Status | Empty description, or any criterion Not met (Fail); any criterion Partly met (Warning) | Fail / Warning |
| Distinctness Check (AI) | All Data Products and Ports, any Status | A Lookalike Pair whose descriptions don't explain how they differ | Fail |

### Description Audit criteria (judged as a Dummy Reader)

- **Data Product:** what it does and what need it serves; who it is for; no unexplained acronyms
  or jargon; says more than the title, no placeholder/template text; does not contradict its
  category or the number/names of its ports.
- **Product Port:** what data and at what granularity; scope (time, geography, entities); format
  or access method and refresh frequency; how it differs from sibling ports (Met by default for
  single-port products). Sibling port names and descriptions are given to the model.

Each criterion: Met / Partly met / Not met + one-line explanation. Verdicts are cached by
(description text, criteria version, model) and reused until one changes; "force re-audit"
bypasses the cache.

### Distinctness Check pipeline

```mermaid
flowchart LR
    A[All Data Products + Ports] --> B[Embeddings<br/>databricks-gte-large-en]
    A --> C[Lineage<br/>Input relations]
    B -- similarity >= threshold --> D[Candidate pairs]
    C -- one is Input of other,<br/>or shared Input --> D
    D -- drop port vs its own product --> E[LLM judge<br/>as Dummy Reader]
    E -- difference not explained --> F[Finding<br/>under both products]
```

Pairs compared: product↔product, port↔port (different products), port↔product. Shared Inputs are
shown as context on the Finding, not a Finding by themselves.

## Finding shape

run_id, run_at, check, severity, data_product_id/name, domain, product_status, owner(s),
asset_id, asset_type, asset_name, asset_status, related_asset_id/name (pairs), message,
details (criterion verdicts / offending metrics), collibra_link.

## Architecture

```mermaid
flowchart LR
    U[Data Governor] --> APP[Databricks App<br/>Streamlit, dev workspace]
    APP -- Run checks<br/>background + progress --> CHK[Governance Checks]
    CHK -- REST, creds from secret scope --> COL[(Collibra)]
    CHK -- AI judge + embeddings --> FM[Databricks Foundation<br/>Model APIs]
    CHK -- Findings, runs, audit cache --> UC[(Unity Catalog<br/>catalog.schema via SQL warehouse)]
    APP -- read --> UC
```

All Collibra IDs, model names, similarity threshold, catalog/schema and secret scope are
settings. IDs are validated against Collibra on first run.

## App layout

- **Overview (main page):** KPI tiles per check (Fail / Warning, delta vs previous run) and a
  "Run checks" button; product × check grid (row = Data Product with domain, Status, Owner; cell
  = Fail/Warning counts); click a cell to see its Findings below; filters for domain, Status,
  Owner, "only with Findings"; Excel/CSV download.
- **Findings tab:** flat filterable table of all Findings of the selected run.
- **Run history tab:** past runs with Finding counts over time.

## Out of scope

Scheduling, demo/fake-data mode, per-product pages, rewriting descriptions, any change outside
this folder.
