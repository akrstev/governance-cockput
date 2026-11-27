"""Cockpit settings. Every value except the status ID map can be overridden with an environment variable
(see app.yaml); status IDs are matched by ID, with the Collibra status name as fallback."""
from __future__ import annotations

import os
from dataclasses import asdict, dataclass, field

# Default Collibra IDs, copied from the ectl-data-platform-collibra-sync config.
DEFAULT_STATUS_IDS = {
    "Development": "00000000-0000-0000-0000-000000005082",
    "Test": "01990e93-b81f-7fae-9e73-69958f553eee",
    "Pre-Production": "01990e95-8cf7-7561-bb0e-a0642e5d6df0",
    "Production": "01990e97-fa5d-704b-8f85-2635917fad89",
    "To Be Decommissioned": "019a0c0f-624d-7d1a-abdd-d18e6d6a5056",
    "Decommissioned": "64f30e46-a43d-44a0-abe8-dda647399252",
}


def _env(name: str, default: str) -> str:
    return os.environ.get(name, default)


@dataclass
class Settings:
    collibra_url: str = field(default_factory=lambda: _env("COLLIBRA_URL", "https://eurocontrol.collibra.com").rstrip("/"))

    data_product_type_id: str = field(default_factory=lambda: _env("COLLIBRA_DATA_PRODUCT_TYPE_ID", "00000000-0000-0000-0000-000000050000"))
    product_port_type_id: str = field(default_factory=lambda: _env("COLLIBRA_PRODUCT_PORT_TYPE_ID", "00000000-0000-0000-0000-000000050004"))
    data_contract_type_id: str = field(default_factory=lambda: _env("COLLIBRA_DATA_CONTRACT_TYPE_ID", "00000000-0000-0000-0000-000000050003"))
    dq_metric_type_id: str = field(default_factory=lambda: _env("COLLIBRA_DQ_METRIC_TYPE_ID", "00000000-0000-0000-0000-000000031107"))

    exposes_relation_id: str = field(default_factory=lambda: _env("COLLIBRA_EXPOSES_RELATION_ID", "00000000-0000-0000-0000-000000050040"))
    input_port_relation_id: str = field(default_factory=lambda: _env("COLLIBRA_INPUT_PORT_RELATION_ID", "00000000-0000-0000-0000-000000050041"))
    governs_relation_id: str = field(default_factory=lambda: _env("COLLIBRA_GOVERNS_RELATION_ID", "00000000-0000-0000-0000-000000050044"))
    port_metric_relation_id: str = field(default_factory=lambda: _env("COLLIBRA_PORT_METRIC_RELATION_ID", "00000000-0000-0000-0000-000000007018"))

    description_attribute_id: str = field(default_factory=lambda: _env("COLLIBRA_DESCRIPTION_ATTRIBUTE_ID", "00000000-0000-0000-0000-000000003114"))
    limitation_attribute_id: str = field(default_factory=lambda: _env("COLLIBRA_LIMITATION_ATTRIBUTE_ID", "0198f06b-cc9a-7e10-93b2-2ae334255ac8"))
    category_attribute_name: str = field(default_factory=lambda: _env("COLLIBRA_CATEGORY_ATTRIBUTE_NAME", "Data Product Category"))

    owner_role_name: str = field(default_factory=lambda: _env("COLLIBRA_OWNER_ROLE", "Owner"))
    status_ids: dict[str, str] = field(default_factory=lambda: dict(DEFAULT_STATUS_IDS))

    secret_scope: str = field(default_factory=lambda: _env("COLLIBRA_SECRET_SCOPE", "governance-cockpit"))
    secret_user_key: str = field(default_factory=lambda: _env("COLLIBRA_SECRET_USER_KEY", "collibra-user"))
    secret_password_key: str = field(default_factory=lambda: _env("COLLIBRA_SECRET_PASSWORD_KEY", "collibra-password"))

    warehouse_id: str = field(default_factory=lambda: _env("DATABRICKS_WAREHOUSE_ID", ""))
    catalog: str = field(default_factory=lambda: _env("COCKPIT_CATALOG", "main"))
    schema: str = field(default_factory=lambda: _env("COCKPIT_SCHEMA", "governance_cockpit"))

    judge_model: str = field(default_factory=lambda: _env("COCKPIT_JUDGE_MODEL", "databricks-claude-sonnet-4"))
    embedding_model: str = field(default_factory=lambda: _env("COCKPIT_EMBEDDING_MODEL", "databricks-gte-large-en"))
    similarity_threshold: float = field(default_factory=lambda: float(_env("COCKPIT_SIMILARITY_THRESHOLD", "0.85")))
    ai_workers: int = field(default_factory=lambda: int(_env("COCKPIT_AI_WORKERS", "8")))
    collibra_workers: int = field(default_factory=lambda: int(_env("COCKPIT_COLLIBRA_WORKERS", "8")))

    def snapshot(self) -> dict:
        """Settings recorded with each run (no secrets are held in Settings)."""
        return asdict(self)
