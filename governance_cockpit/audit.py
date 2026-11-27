"""Description Audit: an AI judge grades descriptions as a Dummy Reader would read them."""
from __future__ import annotations

import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Callable

from .ai import AI, JudgeRequest
from .model import DataProduct, Estate, Finding, ProductPort, Severity, owners_of

DESCRIPTION_AUDIT = "Description Audit"
CRITERIA_VERSION = "1"

MET, PARTLY, NOT_MET = "Met", "Partly met", "Not met"
GRADES = (MET, PARTLY, NOT_MET)

PRODUCT_CRITERIA = {
    "purpose": "What does the data product do, and what question or need does it serve?",
    "audience": "Who is it for?",
    "jargon": "Is it free of unexplained acronyms and internal jargon?",
    "beyond_title": "Does it say more than the title already does, with no placeholder or copy-pasted template text?",
    "consistent_metadata": "Does it avoid contradicting the product's own metadata "
                           "(its category, and the number and names of its ports)?",
}

PORT_CRITERIA = {
    "granularity": "What data does it expose, and at what granularity (one row per what)?",
    "scope": "What is the scope (time range, geography, entities)?",
    "access_refresh": "What is the format or access method, and how often is it refreshed?",
    "differs_from_siblings": "How does it differ from the product's other ports (listed above)?",
}
SIBLINGS_CRITERION = "differs_from_siblings"

INSTRUCTIONS = """You review descriptions in a data catalog for a Dummy Reader: someone who has never seen \
this data, does not know the organisation, and must understand what it is from the text alone.

Grade the description against each criterion as exactly one of: "Met", "Partly met", "Not met".
Judge only what the description text says; do not reward information you know from elsewhere.
For each criterion give a one-sentence explanation. When it is not fully met, say what is missing.
Do not rewrite the description.

Reply with JSON only, in this shape:
{"criteria": {"<criterion id>": {"grade": "Met" | "Partly met" | "Not met", "explanation": "..."}}}"""


@dataclass
class AuditSubject:
    asset_type: str
    asset_id: str
    asset_name: str
    asset_status: str
    asset_link: str
    description: str
    product: DataProduct | None
    criteria: dict[str, str]
    context: str
    preset: list[dict] = field(default_factory=list)


def cache_key(*parts: str) -> str:
    return hashlib.sha256(json.dumps(parts, ensure_ascii=False).encode("utf-8")).hexdigest()


def _criteria_block(criteria: dict[str, str]) -> str:
    return "\n".join(f"- {cid}: {text}" for cid, text in criteria.items())


def _product_subject(estate: Estate, product: DataProduct) -> AuditSubject:
    ports = estate.ports_of(product.id)
    context = (
        f"Data Product name: {product.name}\n"
        f"Category: {product.category or '(none)'}\n"
        f"Number of ports: {len(ports)}\n"
        f"Port names: {', '.join(p.name for p in ports) or '(none)'}"
    )
    return AuditSubject("Data Product", product.id, product.name, product.status, product.link,
                        product.description, product, PRODUCT_CRITERIA, context)


def _port_subject(estate: Estate, port: ProductPort) -> AuditSubject:
    product = estate.product_by_id.get(port.product_id)
    siblings = [p for p in estate.ports if p.product_id == port.product_id and p.id != port.id]
    criteria, preset = dict(PORT_CRITERIA), []
    if not siblings:
        del criteria[SIBLINGS_CRITERION]
        preset.append({"id": SIBLINGS_CRITERION, "criterion": PORT_CRITERIA[SIBLINGS_CRITERION],
                       "grade": MET, "explanation": "The product has no other ports."})
    sibling_lines = "\n".join(f"- {s.name}: {s.description or '(no description)'}" for s in siblings)
    context = (
        f"Product Port name: {port.name}\n"
        f"Exposed by Data Product: {product.name if product else '(unknown)'}\n"
        f"Other ports of the same Data Product:\n{sibling_lines or '(none)'}"
    )
    return AuditSubject("Product Port", port.id, port.name, port.status, port.link,
                        port.description, product, criteria, context, preset)


def _normalise_grades(reply: dict, criteria: dict[str, str]) -> list[dict]:
    raw = reply.get("criteria") if isinstance(reply, dict) else None
    graded: dict = raw if isinstance(raw, dict) else {}
    out = []
    for cid, text in criteria.items():
        entry = graded.get(cid)
        item: dict = entry if isinstance(entry, dict) else {}
        grade = next((g for g in GRADES if str(item.get("grade", "")).strip().lower() == g.lower()), None)
        out.append({
            "id": cid,
            "criterion": text,
            "grade": grade or NOT_MET,
            "explanation": str(item.get("explanation", "")) if grade else "The model did not grade this criterion.",
        })
    return out


def _finding(subject: AuditSubject, severity: Severity, message: str, criteria: list[dict]) -> Finding:
    product = subject.product
    return Finding(
        check=DESCRIPTION_AUDIT, severity=severity,
        asset_id=subject.asset_id, asset_type=subject.asset_type, asset_name=subject.asset_name,
        asset_status=subject.asset_status, asset_link=subject.asset_link,
        data_product_id=product.id if product else "",
        data_product_name=product.name if product else "",
        domain=product.domain if product else "",
        product_status=product.status if product else "",
        owners=owners_of(product), message=message,
        details={"criteria": criteria, "description": subject.description},
    )


def _verdict_to_finding(subject: AuditSubject, criteria: list[dict]) -> Finding | None:
    not_met = [c for c in criteria if c["grade"] == NOT_MET]
    partly = [c for c in criteria if c["grade"] == PARTLY]
    if not_met:
        return _finding(subject, Severity.FAIL,
                        "Not met: " + "; ".join(c["explanation"] for c in not_met), criteria)
    if partly:
        return _finding(subject, Severity.WARNING,
                        "Partly met: " + "; ".join(c["explanation"] for c in partly), criteria)
    return None


def description_audit(
    estate: Estate,
    ai: AI,
    verdicts: dict[str, dict],
    new_verdicts: dict[str, dict],
    *,
    force: bool = False,
    workers: int = 8,
    progress: Callable[[float], None] | None = None,
) -> list[Finding]:
    subjects = ([_product_subject(estate, p) for p in estate.products]
                + [_port_subject(estate, p) for p in estate.ports])
    findings: list[Finding] = []
    to_judge: list[tuple[AuditSubject, str]] = []
    for subject in subjects:
        if not subject.description.strip():
            findings.append(_finding(subject, Severity.FAIL, "Description is empty", []))
            continue
        key = cache_key("description", subject.asset_type, subject.description, subject.context,
                        CRITERIA_VERSION, ai.model)
        if not force and key in verdicts:
            cached = _verdict_to_finding(subject, verdicts[key]["criteria"])
            if cached:
                findings.append(cached)
        else:
            to_judge.append((subject, key))

    def judge(item: tuple[AuditSubject, str]) -> tuple[AuditSubject, str, list[dict]]:
        subject, key = item
        reply = ai.judge(JudgeRequest(
            kind="description", subject_id=subject.asset_id, instructions=INSTRUCTIONS,
            content=f"{subject.context}\n\nDescription to review:\n\"\"\"\n{subject.description}\n\"\"\"\n\n"
                    f"Criteria:\n{_criteria_block(subject.criteria)}",
            criteria=list(subject.criteria),
        ))
        return subject, key, _normalise_grades(reply, subject.criteria) + subject.preset

    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        for done, (subject, key, criteria) in enumerate(pool.map(judge, to_judge), start=1):
            new_verdicts[key] = {"criteria": criteria}
            finding = _verdict_to_finding(subject, criteria)
            if finding:
                findings.append(finding)
            if progress:
                progress(done / len(to_judge))
    return findings
