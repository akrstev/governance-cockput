# 03: Contract Misalignment as a Governance Check

**What to build:** The existing contract alignment logic (the copied check_contract_alignment
script) becomes the Contract Misalignment Governance Check inside the cockpit. Its Findings use
the common Finding shape and appear in their own grid column and KPI tile.

**Blocked by:** 01 (Walking skeleton)

**Status:** ready-for-agent

- [ ] The Estate includes every Data Contract with its active manifest (or a read failure), its Description, its Limitation, and the Product Ports it governs
- [ ] One Fail per mismatch: manifest purpose vs contract Description; manifest limitations vs contract Limitation; manifest purpose vs each governed port's Description (one Finding per port)
- [ ] An unreadable or invalid manifest gives one Fail on the contract
- [ ] Comparisons ignore whitespace differences only
- [ ] Findings are attributed to the Data Product (and Owner) exposing the governed port
- [ ] The original script outside this folder is not modified
- [ ] Engine-seam tests cover each mismatch type, two differing ports → two Findings, an unreadable manifest, and whitespace-only differences → no Finding
