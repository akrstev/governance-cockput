# 01: Walking skeleton — Unmonitored Port end-to-end

**What to build:** The Data Governor opens the Governance Cockpit (a Streamlit Databricks App in
the dev workspace), presses "Run checks" and sees the Unmonitored Port Findings for the whole
estate. The run reads a read-only Estate snapshot from Collibra: Data Products with Status, domain
and Owner; Product Ports with Status and exposing product; and DQ Metrics linked directly to
ports. The Governance Check engine produces Findings, which are stored with their run in Unity
Catalog. The Overview page shows one KPI tile for the check and the product × check grid with
Fail counts. Clicking a cell shows that product's Findings below the grid, each with a Collibra
link. See docs/spec.md and CONTEXT.md.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] Settings exist for Collibra URL and IDs (defaults from the spec), the secret scope, the SQL warehouse, and the catalog/schema; Collibra credentials are read from the secret scope
- [ ] The Collibra reader is read-only and uses retry/backoff and cursor pagination; all checks read only the in-memory Estate
- [ ] The engine entry point takes the Estate and settings and returns Findings in the common Finding shape (run id, run timestamp, check, Severity, Data Product, domain, product Status, Owner(s), asset id/type/name/Status, message, details, Collibra link)
- [ ] Unmonitored Port: a Fail for every Product Port with a Live Status (Test, Pre-Production, Production) that has no DQ Metric directly linked; the port's own Status decides; only relation targets of the DQ Metric asset type count
- [ ] A Finding is attributed to the Owner of its Data Product; "Unassigned" when there is no Owner
- [ ] The run record and Findings are written to Unity Catalog, and the Overview reads the latest run from there
- [ ] Overview shows the KPI tile, the grid (rows: Data Product with domain, Status, Owner) and a cell drill-down
- [ ] pytest engine-seam tests with an in-memory Estate cover: live vs Development/decommissioned ports; a port in Development on a Production product; indirect-only metrics not counting; Owner and "Unassigned"
