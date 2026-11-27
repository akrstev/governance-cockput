# 04: Startup ID validation and failed runs

**What to build:** Before a run evaluates anything, the cockpit checks that every configured
Collibra ID (asset types, relation types, statuses, the Owner role) exists. If one doesn't, or the
run fails for any other reason, the run is recorded as failed with a clear reason that the Data
Governor sees in the app. Failed runs never look like clean runs.

**Blocked by:** 01 (Walking skeleton)

**Status:** ready-for-agent

- [ ] Each configured ID is looked up in Collibra at run start; a missing ID fails the run, naming the setting and the ID
- [ ] The run record has a status (running / succeeded / failed) and a failure reason
- [ ] A failed run shows its reason in the app and is not treated as the latest successful run
- [ ] Partial Findings of a failed run are not shown as a complete result
