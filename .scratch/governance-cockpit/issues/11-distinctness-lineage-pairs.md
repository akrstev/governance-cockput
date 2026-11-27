# 11: Distinctness Check — lineage pairs

**What to build:** After a run, the Data Governor sees Distinctness Findings for Lookalike Pairs
found through lineage (e.g. the ADSB Flights "ADSB Avionix Tracks" port vs the Avionix Data
Product) whose descriptions don't make clear how they differ and which to choose. Each Finding
appears in both Data Products' grid rows but is counted once in KPI totals.

**Blocked by:** 08 (Description Audit — Data Product descriptions, for the AI adapter)

**Status:** ready-for-agent

- [ ] The Estate includes Inputs (Product Port "is input port for" Data Product, relation 050041)
- [ ] Candidate pairs: one asset is an Input of the other, or the two share an Input; pair types are product↔product, port↔port (different products) and port↔product, in any Status
- [ ] A port paired with its own exposing product is excluded
- [ ] The AI judges each pair as a Dummy Reader and returns explained / not explained with a reason; not explained → Fail
- [ ] The Finding carries the related asset, and shared Inputs as context in its details
- [ ] The Finding appears in both products' rows and is attributed to both Owners; KPI totals count it once
- [ ] Engine-seam tests: an Input-of pair, a shared-Input pair, an "explained" verdict → no Finding, own-product exclusion, both-rows / counted-once
