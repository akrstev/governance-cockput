# 09: Description Audit — Product Port descriptions

**What to build:** The Description Audit also covers every Product Port in any Status. The AI
judges each port description against the port criteria, given the sibling ports' names and
descriptions, so it can tell whether the port explains how it differs from them.

**Blocked by:** 08 (Description Audit — Data Product descriptions)

**Status:** ready-for-agent

- [ ] Port criteria: what data and at what granularity; scope (time, geography, entities); format or access method and refresh frequency; how it differs from the product's other ports
- [ ] Sibling port names and descriptions are passed to the AI
- [ ] For a single-port product, the "differs from other ports" criterion is Met by default
- [ ] Empty port description → Fail without calling the AI; severity rules are the same as for products
- [ ] Port Findings are attributed to the exposing Data Product and its Owner
- [ ] Engine-seam tests: the single-port default, a sibling-context port Fail, an empty port description
