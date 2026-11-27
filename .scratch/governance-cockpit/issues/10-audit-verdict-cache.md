# 10: Audit verdict cache and force re-audit

**What to build:** Re-running the checks reuses earlier AI verdicts for descriptions that haven't
changed, so manual re-runs are fast, cheap and consistent. The Data Governor can tick "force
re-audit" to re-evaluate everything.

**Blocked by:** 08 (Description Audit — Data Product descriptions)

**Status:** ready-for-agent

- [ ] Verdicts are stored in Unity Catalog, keyed by asset, a hash of the evaluated text (including sibling context for ports), the criteria version and the model name
- [ ] Any change to the text, the criteria version or the model triggers re-evaluation
- [ ] "Force re-audit" bypasses the cache for that run
- [ ] Engine-seam tests: a cache hit doesn't call the AI; changed text calls it; force calls it
