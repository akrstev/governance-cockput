"""Distinctness Check: Lookalike Pairs whose descriptions don't explain how they differ."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Callable

import numpy as np

from .ai import AI, JudgeRequest
from .audit import cache_key
from .model import DataProduct, Estate, Finding, Severity, owners_of

DISTINCTNESS = "Distinctness Check"
CRITERIA_VERSION = "1"
EMBED_CHARS = 2000

INSTRUCTIONS = """You review a data catalog for a Dummy Reader: someone who has never seen this data, \
does not know the organisation, and must choose between assets from their names and descriptions alone.

You are given two assets (Data Products or Product Ports) that look alike or are linked by lineage.
Decide whether a Dummy Reader can tell, from the texts alone, how the two differ and which one to use \
for what. Judge only what the texts say.

Reply with JSON only, in this shape:
{"explained": true | false, "reason": "<one or two sentences; when not explained, say what is unclear>"}"""


@dataclass
class Asset:
    id: str
    type: str
    name: str
    status: str
    link: str
    description: str
    product: DataProduct | None

    @property
    def product_id(self) -> str:
        return self.product.id if self.product else ""

    def text(self) -> str:
        return f"{self.type}: {self.name}\nDescription: {self.description.strip() or '(no description)'}"


@dataclass
class Candidate:
    first: Asset
    second: Asset
    reasons: list[str] = field(default_factory=list)
    shared_inputs: list[str] = field(default_factory=list)


def _assets(estate: Estate) -> dict[str, Asset]:
    assets = {p.id: Asset(p.id, "Data Product", p.name, p.status, p.link, p.description, p)
              for p in estate.products}
    for port in estate.ports:
        assets[port.id] = Asset(port.id, "Product Port", port.name, port.status, port.link,
                                port.description, estate.product_by_id.get(port.product_id))
    return assets


def _excluded(a: Asset, b: Asset) -> bool:
    if a.id == b.id:
        return True
    if a.type == "Product Port" and b.type == "Product Port":
        return a.product_id == b.product_id
    if a.type != b.type:
        port, product = (a, b) if a.type == "Product Port" else (b, a)
        return port.product_id == product.id
    return False


class _Candidates:
    def __init__(self) -> None:
        self.by_pair: dict[frozenset[str], Candidate] = {}

    def add(self, a: Asset, b: Asset, reason: str, shared_input: str | None = None) -> None:
        if _excluded(a, b):
            return
        candidate = self.by_pair.setdefault(frozenset({a.id, b.id}), Candidate(a, b))
        if reason not in candidate.reasons:
            candidate.reasons.append(reason)
        if shared_input and shared_input not in candidate.shared_inputs:
            candidate.shared_inputs.append(shared_input)


def lineage_candidates(estate: Estate, candidates: _Candidates | None = None) -> _Candidates:
    candidates = candidates or _Candidates()
    assets = _assets(estate)
    for port in estate.ports:
        upstream = [assets[port.id]] + ([assets[port.product_id]] if port.product_id in assets else [])
        consumers = [assets[c] for c in port.input_to_product_ids if c in assets]
        for consumer in consumers:
            downstream = [consumer] + [assets[q.id] for q in estate.ports_of(consumer.id)]
            for up in upstream:
                for down in downstream:
                    candidates.add(up, down, f"'{port.name}' is an Input of '{consumer.name}'")
        for i, b in enumerate(consumers):
            for c in consumers[i + 1:]:
                candidates.add(b, c, f"both consume '{port.name}'", shared_input=port.name)
    return candidates


def embedding_candidates(estate: Estate, ai: AI, threshold: float,
                         candidates: _Candidates | None = None) -> _Candidates:
    candidates = candidates or _Candidates()
    assets = list(_assets(estate).values())
    if len(assets) < 2:
        return candidates
    vectors = np.asarray(ai.embed([a.text()[:EMBED_CHARS] for a in assets]), dtype=float)
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    unit = vectors / np.where(norms == 0, 1.0, norms)
    similarity = unit @ unit.T
    for i, j in zip(*np.nonzero(np.triu(similarity >= threshold, k=1))):
        candidates.add(assets[i], assets[j], f"similar names and descriptions ({similarity[i, j]:.2f})")
    return candidates


def _owners(*products: DataProduct | None) -> list[str]:
    owners: list[str] = []
    for product in products:
        for owner in owners_of(product):
            if owner not in owners:
                owners.append(owner)
    return owners


def _finding(candidate: Candidate, reason: str) -> Finding:
    a, b = candidate.first, candidate.second
    product = a.product
    return Finding(
        check=DISTINCTNESS, severity=Severity.FAIL,
        asset_id=a.id, asset_type=a.type, asset_name=a.name, asset_status=a.status, asset_link=a.link,
        data_product_id=a.product_id, data_product_name=product.name if product else "",
        domain=product.domain if product else "", product_status=product.status if product else "",
        owners=_owners(a.product, b.product),
        message=f"{a.type} '{a.name}' and {b.type} '{b.name}' look alike, and their descriptions "
                f"don't explain how they differ: {reason}",
        details={"reason": reason, "why_paired": candidate.reasons, "shared_inputs": candidate.shared_inputs,
                 "description": a.description, "related_description": b.description},
        related_asset_id=b.id, related_asset_type=b.type, related_asset_name=b.name,
        related_data_product_id=b.product_id,
        related_data_product_name=b.product.name if b.product else "",
    )


def _parse(reply: object) -> tuple[bool, str]:
    if isinstance(reply, dict) and isinstance(reply.get("explained"), bool):
        return reply["explained"], str(reply.get("reason", ""))
    return False, "The model did not return a verdict."


def distinctness_check(
    estate: Estate,
    ai: AI,
    verdicts: dict[str, dict],
    new_verdicts: dict[str, dict],
    *,
    similarity_threshold: float = 0.85,
    force: bool = False,
    workers: int = 8,
    progress: Callable[[float], None] | None = None,
) -> list[Finding]:
    pairs = embedding_candidates(estate, ai, similarity_threshold, lineage_candidates(estate))
    candidates = list(pairs.by_pair.values())
    findings: list[Finding] = []
    to_judge: list[tuple[Candidate, str]] = []
    for candidate in candidates:
        key = cache_key("distinctness", *sorted([candidate.first.text(), candidate.second.text()]),
                        CRITERIA_VERSION, ai.model)
        if not force and key in verdicts:
            explained, reason = _parse(verdicts[key])
            if not explained:
                findings.append(_finding(candidate, reason))
        else:
            to_judge.append((candidate, key))

    def judge(item: tuple[Candidate, str]) -> tuple[Candidate, str, dict]:
        candidate, key = item
        a, b = candidate.first, candidate.second
        reply = ai.judge(JudgeRequest(
            kind="distinctness", subject_id=f"{a.id}|{b.id}", instructions=INSTRUCTIONS,
            content=f"Asset A\n{a.text()}\n\nAsset B\n{b.text()}", criteria=[],
        ))
        explained, reason = _parse(reply)
        return candidate, key, {"explained": explained, "reason": reason}

    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        for done, (candidate, key, verdict) in enumerate(pool.map(judge, to_judge), start=1):
            new_verdicts[key] = verdict
            if not verdict["explained"]:
                findings.append(_finding(candidate, verdict["reason"]))
            if progress:
                progress(done / len(to_judge))
    return findings
