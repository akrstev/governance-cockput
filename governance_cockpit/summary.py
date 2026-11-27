"""Aggregations behind the Overview: KPI counts and the Data Product × Governance Check grid."""
from __future__ import annotations

from collections import Counter

from .model import Finding, Severity


def check_counts(findings: list[Finding], checks: list[str]) -> dict[str, dict[str, int]]:
    """Fail/Warning counts per Governance Check. A pair Finding counts once."""
    counter = Counter((f.check, f.severity) for f in findings)
    return {
        check: {s.value: counter[(check, s)] for s in Severity}
        for check in checks
    }


def product_cell_counts(findings: list[Finding], product_id: str, check: str) -> dict[str, int]:
    """Fail/Warning counts for one grid cell. A pair Finding appears under both of its products."""
    counter = Counter(f.severity for f in findings if f.check == check and f.concerns_product(product_id))
    return {s.value: counter[s] for s in Severity}
