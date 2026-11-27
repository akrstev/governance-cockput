# Spec: Governance Cockpit (mock-up)

Status: ready-for-agent
Vocabulary: [CONTEXT.md](../CONTEXT.md) · Design and diagrams: [design.md](./design.md)

## Problem Statement

As the central Data Governor of the data mesh estate in Collibra, I have no single place that
tells me how healthy the estate's governance metadata is. Today I have one script that checks
whether Data Contract manifests are aligned with their Collibra assets, and it produces a CSV
in its own format. Everything else I'd have to find by hand:

- which live Product Ports have no DQ Metric at all,
- which Production ports are backed by DQ Metrics from a lower or different environment,
- which Data Product and Product Port descriptions a newcomer (a Dummy Reader) could not
  understand,
- which Data Products and ports look so alike that a consumer can't tell which one to use.

These problems are hard to see. Nobody knows how many there are, who owns them, or whether
they are getting better or worse.

## Solution

A Governance Cockpit: a Databricks App that I open in the dev workspace. When I press "Run
checks", it reads the estate from Collibra and runs five Governance Checks: Contract
Misalignment, Unmonitored Port, Status Mismatch, Description Audit and Distinctness Check. Every
check reports in the same Finding shape, with a Severity of Fail or Warning. The two
AI-evaluated checks use Databricks Foundation Model APIs.

Results are stored in Unity Catalog with their run, so I can compare runs. The main page shows
one row per Data Product and one column per Governance Check, with Fail/Warning counts, KPI
tiles and filters. I can drill into the Findings, download them, and see the run history.

## User Stories

### Running and history

1. As a Data Governor, I want a "Run checks" button, so that I decide when the estate is audited.
2. As a Data Governor, I want to see a progress indicator while a run is in progress, so that I know the app is working and roughly how far along it is.
3. As a Data Governor, I want the app to stay usable and show the last completed run while a new run is in progress, so that I'm not blocked.
4. As a Data Governor, I want every run stored with its timestamp, so that I can compare runs over time.
5. As a Data Governor, I want a Run history tab listing past runs with Finding counts per Governance Check, so that I can see whether governance is improving.
6. As a Data Governor, I want to choose which run the pages display, so that I can look at an earlier state of the estate.
7. As a Data Governor, I want a run that fails partway to be recorded as failed, with the reason, so that I don't mistake partial results for a complete picture.
8. As a Data Governor, I want a "force re-audit" option, so that I can re-evaluate every description even when it hasn't changed.

### Overview page

9. As a Data Governor, I want KPI tiles showing Fail and Warning counts per Governance Check, so that I see the health of the estate at a glance.
10. As a Data Governor, I want each KPI tile to show the change since the previous run, so that I can see the trend at a glance.
11. As a Data Governor, I want a grid with one row per Data Product and one column per Governance Check, so that I see all Findings per Data Product on one page.
12. As a Data Governor, I want each grid row to show the product's domain, Status and Owner, so that I know who to follow up with.
13. As a Data Governor, I want each grid cell to show separate Fail and Warning counts, so that I can tell serious problems from minor ones.
14. As a Data Governor, I want to click a grid cell and see the Findings for that product and check, so that I can drill down without leaving the page.
15. As a Data Governor, I want to filter the grid by domain, Status and Owner, so that I can focus on one part of the estate.
16. As a Data Governor, I want a filter showing only products that have Findings, so that clean products don't clutter the view.
17. As a Data Governor, I want to download all Findings of a run as Excel or CSV, so that I can share them with Owners.

### Findings tab

18. As a Data Governor, I want a flat, filterable table of all Findings in the selected run, so that I can work across products.
19. As a Data Governor, I want every Finding to link to the asset in Collibra, so that I can inspect or fix it directly.
20. As a Data Governor, I want every Finding to show its check, Severity, asset, asset type, asset Status, Data Product, domain, Owner and message, so that it can be understood without more context.

### Ownership

21. As a Data Governor, I want every Finding attributed to the Owner of its Data Product, so that I know who to contact even when the Finding is about a port, metric or contract.
22. As a Data Governor, I want Findings on products with no Owner to show "Unassigned", so that ownership gaps are visible without a separate check.

### Contract Misalignment

23. As a Data Governor, I want a Finding when a contract manifest's purpose differs from the Data Contract's Description, so that contract metadata stays consistent.
24. As a Data Governor, I want a Finding when a contract manifest's limitations differ from the Data Contract's Limitation, so that consumers see the true limitations.
25. As a Data Governor, I want one Finding per governed Product Port whose Description differs from the manifest purpose, so that I know exactly which ports are out of sync.
26. As a Data Governor, I want a Finding when a contract's manifest can't be read, so that broken contracts don't silently drop out of the audit.
27. As a Data Governor, I want differences in whitespace alone to be ignored, so that formatting doesn't create false Findings.

### Unmonitored Port

28. As a Data Governor, I want a Finding for every Product Port in Test, Pre-Production or Production that has no DQ Metric directly linked to it, so that unmonitored live ports are visible.
29. As a Data Governor, I want ports in Development or a decommissioning status to be ignored by this check, so that unfinished or retiring ports don't create noise.
30. As a Data Governor, I want the port's own Status to decide whether the check applies, regardless of its Data Product's Status, so that a new port on a Production product isn't flagged prematurely.
31. As a Data Governor, I want metrics reachable only through technical assets not to count, so that only the direct port-to-metric link is accepted as monitoring.

### Status Mismatch

32. As a Data Governor, I want a Finding for every Production Product Port that has any linked DQ Metric not in Production, so that production quality signals come from production.
33. As a Data Governor, I want the Finding to list the offending metrics and their Statuses, so that I know which ones to clean up.
34. As a Data Governor, I want a port that has both Production and non-Production metrics to be flagged, so that leftover lower-environment metrics are caught.
35. As a Data Governor, I want ports that aren't in Production to be excluded from this check, so that the check targets what consumers rely on.

### Description Audit

36. As a Data Governor, I want every Data Product and Product Port description, in any Status, to be judged by an AI model as a Dummy Reader would read it, so that descriptions are understandable to newcomers.
37. As a Data Governor, I want an empty description to be an immediate Fail, without an AI call, so that missing descriptions are caught cheaply and reliably.
38. As a Data Governor, I want a product description judged on: what it does and what need it serves; who it's for; no unexplained acronyms or jargon; saying more than the title, with no placeholder text; and not contradicting its category or the number and names of its ports. That way product descriptions meet one shared standard.
39. As a Data Governor, I want a port description judged on: what data and at what granularity; scope (time, geography, entities); format or access method and refresh frequency; and how it differs from its sibling ports. That way port descriptions tell consumers what they will get.
40. As a Data Governor, I want the model to see the sibling ports' names and descriptions when judging a port, so that the "differs from other ports" criterion can be evaluated.
41. As a Data Governor, I want a single-port product to automatically meet the "differs from other ports" criterion, so that it isn't flagged unfairly.
42. As a Data Governor, I want each criterion graded Met, Partly met or Not met, with a one-line explanation, so that Owners know what to improve.
43. As a Data Governor, I want a description to Fail when any criterion is Not met, and to be a Warning when none are Not met but some are Partly met, so that severity reflects how bad the gap is.
44. As a Data Governor, I want verdicts reused until the description text, the criteria or the model change, so that re-runs are cheap and the same text always gets the same result.
45. As a Data Governor, I don't want the audit to rewrite descriptions, so that no invented facts are proposed to Owners.

### Distinctness Check

46. As a Data Governor, I want Lookalike Pairs detected between products, between ports of different products, and between a port and a product, so that every kind of confusing overlap is covered.
47. As a Data Governor, I want candidate pairs found by name and description similarity using embeddings, so that accidental duplicates are found even without lineage.
48. As a Data Governor, I want candidate pairs found from lineage, where one asset is an Input of the other or both share an Input, so that derived products like ADSB Flights vs Avionix are compared.
49. As a Data Governor, I want a port and its own exposing product excluded as a pair, so that the Distinctness Check doesn't repeat the Description Audit.
50. As a Data Governor, I want an AI model, acting as a Dummy Reader, to judge whether the two descriptions make clear how the assets differ and which one to choose, so that only unexplained similarity becomes a Finding.
51. As a Data Governor, I want shared Inputs shown as context on a Distinctness Finding, but not to be a Finding in themselves, so that normal reuse in the mesh isn't penalised.
52. As a Data Governor, I want a Distinctness Finding to show in both Data Products' rows and to be attributed to both Owners, so that both sides own the clarification.
53. As a Data Governor, I want a pair Finding counted once in the KPI totals, so that pairs don't inflate the numbers.
54. As a Data Governor, I want assets of every Status included, so that duplicates are caught while still in Development.
55. As a Data Governor, I want the similarity threshold to be a setting, so that I can tune how many candidate pairs reach the AI.

### Configuration and safety

56. As a Data Governor, I want Collibra IDs (asset types, relation types, statuses, the Owner role) to be settings with sensible defaults, so that metamodel changes don't require code changes.
57. As a Data Governor, I want the configured Collibra IDs checked at the start of a run, with a clear message if one doesn't match, so that a wrong ID can't silently produce zero Findings.
58. As a Data Governor, I want Collibra credentials read from a Databricks secret scope, so that no secrets live in code or app settings.
59. As a Data Governor, I want the AI judge model, the embedding model, the Unity Catalog catalog and schema, and the SQL warehouse to be settings, so that the app runs in whatever the dev workspace provides.
60. As a Data Governor, I want the cockpit to read Collibra without ever writing to it, so that running checks can't change the estate.

## Implementation Decisions

- **Deployment:** a Databricks App (Streamlit) in the dev workspace. It's a mock-up; production hardening is not a goal.
- **Execution:** manual only. "Run checks" runs all Governance Checks inside the app as a background task, reporting progress. No Databricks Job or schedule.
- **Modules:**
  - **Estate reader (Collibra adapter):** read-only REST client (basic auth, retry/backoff, cursor pagination, as in the existing alignment script). It loads a single in-memory **Estate** snapshot per run: Data Products (status, domain, description, category, Owner), Product Ports (status, description, exposing product), Inputs, Data Contracts (manifest, Description, Limitation, governed ports) and DQ Metrics (status, linked port). All checks read this snapshot; no check calls Collibra itself.
  - **Governance Check engine:** the single entry point. Given an Estate, an AI adapter, the settings and the previous audit verdicts, it runs the five Governance Checks and returns a list of Findings. It contains all rule logic.
  - **Governance Checks:** Contract Misalignment, Unmonitored Port, Status Mismatch, Description Audit and Distinctness Check. Each is a pure function of the Estate (plus the AI adapter for the last two) and returns Findings.
  - **AI adapter:** two operations: *judge(prompt, structured-output schema) → verdict* and *embed(texts) → vectors*, backed by Databricks Foundation Model APIs. Defaults: a Claude chat model if available, and `databricks-gte-large-en` for embeddings. Both are settings.
  - **Findings store (Unity Catalog adapter):** writes and reads runs, Findings and the audit verdict cache through a SQL warehouse, in a configurable catalog and schema.
  - **App UI:** Overview page (KPI tiles, product × check grid, drill-down, filters, download), Findings tab and Run history tab.
- **Collibra ID defaults** (copied from the sync repo config; all overridable):
  - Asset types: Data Product `…050000`, Product Port `…050004`, Data Contract `…050003`, DQ Metric `…031107`.
  - Relations: Data Product exposes Product Port `…050040`; Product Port is input port for Data Product `…050041`; Data Contract governs Product Port `…050044`; Product Port → DQ Metric `…007018`. The last is a generic "complies to governance asset" relation, so only targets of the DQ Metric asset type count.
  - Attributes: Description `…003114`; Limitation `0198f06b-cc9a-7e10-93b2-2ae334255ac8`.
  - Statuses: Development `…005082`; Test `01990e93-b81f-7fae-9e73-69958f553eee`; Pre-Production `01990e95-8cf7-7561-bb0e-a0642e5d6df0`; Production `01990e97-fa5d-704b-8f85-2635917fad89`; To Be Decommissioned `019a0c0f-624d-7d1a-abdd-d18e6d6a5056`; Decommissioned `64f30e46-a43d-44a0-abe8-dda647399252`.
  - Responsibility role: "Owner".
- **Live Status** = Test, Pre-Production and Production.
- **Finding record:** run id, run timestamp, check, Severity (Fail/Warning), Data Product id/name, domain, product Status, Owner(s), asset id, asset type, asset name, asset Status, related asset id/name (pairs only), message, structured details (criterion verdicts, offending metrics, shared Inputs) and Collibra link.
- **Run record:** run id, start and end time, status (running/succeeded/failed), failure reason, settings snapshot (models, threshold, criteria version) and Finding counts per check and Severity.
- **Audit verdict cache:** keyed by asset id, a hash of the description text (plus sibling context for ports, and the pair's texts for distinctness), the criteria version and the model name. Bypassed by "force re-audit".
- **Description Audit output contract:** the model returns structured output: for each criterion, a grade (Met / Partly met / Not met) and a one-line explanation. Severity is derived from these grades by the engine, not by the model.
- **Distinctness pipeline:** candidate pairs are the union of (a) pairs whose embedding similarity is at or above a threshold setting and (b) lineage pairs, where one asset is an Input of the other or the two share an Input. Port-vs-own-product pairs are dropped. Each candidate goes to the model, which returns "explained / not explained" plus a reason. "Not explained" becomes one Finding, shown under both Data Products. KPI totals count it once.
- **Contract Misalignment:** the existing alignment logic is reused (whitespace-normalised comparison of manifest purpose and limitations), but it produces one Finding per mismatch instead of one row per contract.
- **Startup validation:** before checks run, configured asset type, relation type, status and role IDs are looked up in Collibra. A missing ID fails the run with a clear message.
- **Credentials:** Collibra user and password come from a Databricks secret scope. Databricks access uses the app's own identity.

## Testing Decisions

- **One seam:** the Governance Check engine entry point (Estate + AI adapter + settings + previous verdicts → Findings). Tests build a small in-memory Estate describing a scenario, use a scripted fake AI adapter (fixed verdicts and vectors per input), and assert on the Findings returned: which checks fire, on which assets, with which Severity, Owner and related asset.
- **Good tests check external behaviour only:** given an estate scenario, these are the Findings. They don't assert on internal helpers, prompt wording or query shapes.
- **Scenarios to cover:**
  - Unmonitored Port: live vs Development/decommissioned ports; port Status deciding rather than product Status; metrics reachable only indirectly not counting.
  - Status Mismatch: a Production port with Production + Test metrics; a Production port with a decommissioned metric; a Test port with mixed metrics (not flagged).
  - Contract Misalignment: each mismatch type; multiple ports giving one Finding each; an unreadable manifest; whitespace-only differences.
  - Description Audit: an empty description (Fail, AI not called); a Not met criterion (Fail); a Partly met criterion only (Warning); the single-port default; a cache hit skipping the AI and a text change re-auditing.
  - Distinctness: an embedding-only pair; a lineage-only pair (Input of the other, shared Input); port-vs-own-product excluded; an "explained" verdict giving no Finding; one Finding appearing under both products and counted once.
  - Ownership: Owner attribution for port, metric and contract Findings; "Unassigned" when there is no Owner.
- **Not unit-tested:** the Streamlit UI and the real Collibra, Foundation Model and Unity Catalog adapters. These are verified manually against the dev workspace.
- **Prior art:** none in this folder; the existing alignment script has no tests. Use pytest.

## Out of Scope

- Scheduling or automatic runs
- Demo/fake-data mode
- Per-Data-Product detail pages
- AI-suggested rewrites of descriptions
- A Missing Owner Governance Check
- Writing anything back to Collibra
- Production-grade hardening (auth model, scaling, alerting)
- Any change outside the Data Governance Monitoring folder, including the sync repo and the original alignment script

## Further Notes

- Connectivity from the Databricks App to Collibra is assumed but unverified. The startup validation will surface it immediately if it doesn't work.
- The Unity Catalog catalog name is not yet known and is left as a setting.
- A full run makes one AI call per product and port description, plus one per distinctness candidate pair. Caching keeps repeat runs cheap.
- Real-world motivating example: "ADSB Flights" claims two output ports but has five, calls itself consumer-aligned while its category is Source-Aligned, and re-exposes Avionix data alongside the Avionix Data Product.
