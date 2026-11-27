"""The Governance Check engine: the single entry point that turns an Estate into Findings."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Iterable

from . import audit, distinctness, rules
from .model import Estate, Finding
from .settings import Settings

ALL_CHECKS = [
    rules.CONTRACT_MISALIGNMENT,
    rules.UNMONITORED_PORT,
    rules.STATUS_MISMATCH,
    audit.DESCRIPTION_AUDIT,
    distinctness.DISTINCTNESS,
]

Progress = Callable[[str, float], None]


@dataclass
class CheckRun:
    findings: list[Finding] = field(default_factory=list)
    new_verdicts: dict[str, dict] = field(default_factory=dict)


def run_governance_checks(
    estate: Estate,
    *,
    checks: Iterable[str] | None = None,
    ai=None,
    settings: Settings | None = None,
    verdicts: dict[str, dict] | None = None,
    force_reaudit: bool = False,
    progress: Progress | None = None,
) -> CheckRun:
    selected = list(checks) if checks is not None else ALL_CHECKS
    report = progress or (lambda phase, fraction: None)
    result = CheckRun()
    plain = {
        rules.CONTRACT_MISALIGNMENT: rules.contract_misalignments,
        rules.UNMONITORED_PORT: rules.unmonitored_ports,
        rules.STATUS_MISMATCH: rules.status_mismatches,
    }
    for check, evaluate in plain.items():
        if check in selected:
            report(f"Running {check}", 0.0)
            result.findings += evaluate(estate)
    cfg = settings or Settings()
    known = verdicts or {}
    if audit.DESCRIPTION_AUDIT in selected:
        report("Running Description Audit", 0.1)
        result.findings += audit.description_audit(
            estate, ai, known, result.new_verdicts, force=force_reaudit, workers=cfg.ai_workers,
            progress=lambda f: report("Running Description Audit", 0.1 + 0.5 * f),
        )
    if distinctness.DISTINCTNESS in selected:
        report("Running Distinctness Check", 0.6)
        result.findings += distinctness.distinctness_check(
            estate, ai, known, result.new_verdicts, similarity_threshold=cfg.similarity_threshold,
            force=force_reaudit, workers=cfg.ai_workers,
            progress=lambda f: report("Running Distinctness Check", 0.6 + 0.4 * f),
        )
    report("Checks complete", 1.0)
    return result
