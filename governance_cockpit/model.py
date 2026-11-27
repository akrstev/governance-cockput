"""Domain model of the Governance Cockpit. Vocabulary follows CONTEXT.md."""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any

DEVELOPMENT = "Development"
TEST = "Test"
PRE_PRODUCTION = "Pre-Production"
PRODUCTION = "Production"
LIVE_STATUSES = frozenset({TEST, PRE_PRODUCTION, PRODUCTION})

UNASSIGNED = "Unassigned"


class Severity(str, Enum):
    FAIL = "Fail"
    WARNING = "Warning"


@dataclass
class DataProduct:
    id: str
    name: str
    status: str
    domain: str
    description: str
    category: str
    owners: list[str]
    link: str


@dataclass
class ProductPort:
    id: str
    name: str
    status: str
    description: str
    product_id: str
    metric_ids: list[str]
    input_to_product_ids: list[str]
    link: str


@dataclass
class DQMetric:
    id: str
    name: str
    status: str
    link: str


@dataclass
class DataContract:
    id: str
    name: str
    link: str
    manifest_purpose: str | None
    manifest_limitations: str | None
    manifest_error: str | None
    description: str | None
    limitation: str | None
    port_ids: list[str]
    status: str = ""


@dataclass
class Estate:
    """Read-only snapshot of the Collibra estate taken at the start of a run."""
    products: list[DataProduct]
    ports: list[ProductPort]
    metrics: list[DQMetric]
    contracts: list[DataContract] = field(default_factory=list)

    def __post_init__(self):
        self.product_by_id = {p.id: p for p in self.products}
        self.port_by_id = {p.id: p for p in self.ports}
        self.metric_by_id = {m.id: m for m in self.metrics}

    def ports_of(self, product_id: str) -> list[ProductPort]:
        return [p for p in self.ports if p.product_id == product_id]


@dataclass
class Finding:
    check: str
    severity: Severity
    asset_id: str
    asset_type: str
    asset_name: str
    asset_status: str
    asset_link: str
    data_product_id: str
    data_product_name: str
    domain: str
    product_status: str
    owners: list[str]
    message: str
    details: dict[str, Any] = field(default_factory=dict)
    related_asset_id: str = ""
    related_asset_type: str = ""
    related_asset_name: str = ""
    related_data_product_id: str = ""
    related_data_product_name: str = ""

    def concerns_product(self, product_id: str) -> bool:
        return product_id in (self.data_product_id, self.related_data_product_id)


def owners_of(product: DataProduct | None) -> list[str]:
    return list(product.owners) if product and product.owners else [UNASSIGNED]
