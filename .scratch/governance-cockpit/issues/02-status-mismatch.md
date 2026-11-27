# 02: Status Mismatch check

**What to build:** After a run, the Data Governor sees Status Mismatch Findings: every Production
Product Port that has at least one directly linked DQ Metric whose Status is not Production. The
check has its own grid column and KPI tile, and each Finding lists the offending metrics with
their Statuses.

**Blocked by:** 01 (Walking skeleton)

**Status:** ready-for-agent

- [ ] The Estate includes each linked DQ Metric's Status
- [ ] A Fail for each Production port with any non-Production metric (Test, Pre-Production, Development, decommissioning), even when Production metrics are also present
- [ ] Ports not in Production are never flagged by this check
- [ ] Finding details list the offending metrics' names, Statuses and links
- [ ] The grid column and KPI tile appear on the Overview
- [ ] Engine-seam tests: Production port with Production + Test metrics → Fail; Production port with a decommissioned metric → Fail; Test port with mixed metrics → no Finding; Production port with only Production metrics → no Finding
