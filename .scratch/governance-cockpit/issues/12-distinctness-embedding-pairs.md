# 12: Distinctness Check — embedding pairs

**What to build:** The Distinctness Check also finds Lookalike Pairs that have no lineage between
them, by comparing name and description embeddings. The Data Governor can tune the similarity
threshold in settings.

**Blocked by:** 11 (Distinctness Check — lineage pairs)

**Status:** ready-for-agent

- [ ] The AI adapter gains an "embed" operation backed by a Databricks embedding endpoint (default `databricks-gte-large-en`, a setting)
- [ ] Pairs at or above the similarity threshold (a setting) become candidates, using the same pair types and exclusions as lineage pairs
- [ ] Candidates are the union of embedding and lineage pairs, with no duplicate pair judged twice
- [ ] The threshold used is recorded in the run's settings snapshot
- [ ] Engine-seam tests with scripted vectors: above/below threshold, and a pair found by both embeddings and lineage judged once
