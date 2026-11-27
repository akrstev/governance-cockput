# 06: Run history and KPI deltas

**What to build:** The Data Governor can open a Run history tab listing past runs with Finding
counts per Governance Check and Severity. They can pick any run for the app to display, and the
Overview KPI tiles show the change since the previous successful run.

**Blocked by:** 01 (Walking skeleton)

**Status:** ready-for-agent

- [ ] The run record stores Finding counts per check and Severity, plus a snapshot of the settings
- [ ] The Run history tab lists runs (time, status, counts) and shows counts over time
- [ ] A run selector changes which run the Overview and Findings views display
- [ ] KPI tiles show the change since the previous successful run (none for the first run)
