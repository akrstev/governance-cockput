# 05: Background run with progress

**What to build:** Pressing "Run checks" starts the run in the background. The Data Governor sees
a progress indicator (current phase and how far along it is) and can keep browsing the last
completed run while the new one is in progress.

**Blocked by:** 01 (Walking skeleton)

**Status:** ready-for-agent

- [ ] The run executes without blocking the UI
- [ ] Progress shows the phase (reading Collibra, each Governance Check, saving) and a completion fraction
- [ ] The Overview keeps showing the last completed run until the new run finishes
- [ ] A second "Run checks" press while a run is in progress is refused with a message
