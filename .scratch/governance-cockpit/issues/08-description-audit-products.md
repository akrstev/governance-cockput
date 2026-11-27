# 08: Description Audit — Data Product descriptions

**What to build:** After a run, the Data Governor sees Description Audit Findings for every Data
Product in any Status. An AI model, acting as a Dummy Reader, grades each description against the
product criteria and explains what is missing. The grid shows separate Fail and Warning counts.

**Blocked by:** 01 (Walking skeleton)

**Status:** ready-for-agent

- [ ] An AI adapter with a "judge" operation backed by a Databricks Foundation Model API chat endpoint (model name is a setting; Claude by default if available), returning structured output
- [ ] Product criteria: what it does and what need it serves; who it's for; no unexplained acronyms or jargon; says more than the title, with no placeholder or template text; does not contradict its category or the number and names of its ports
- [ ] Each criterion is graded Met / Partly met / Not met with a one-line explanation, stored in Finding details
- [ ] Severity is derived by the engine: any Not met → Fail; else any Partly met → Warning; else no Finding
- [ ] An empty description → Fail without calling the AI
- [ ] Grid cells show Fail and Warning counts separately
- [ ] Engine-seam tests with a scripted fake AI: an empty description (AI not called), a Not met criterion → Fail, a Partly met criterion only → Warning, all Met → no Finding
