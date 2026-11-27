"""Governance Checks that need no AI. Each is a pure function of the Estate."""
from __future__ import annotations

import re

from .model import (
    LIVE_STATUSES,
    PRODUCTION,
    Estate,
    Finding,
    ProductPort,
    Severity,
    owners_of,
)

UNMONITORED_PORT = "Unmonitored Port"
STATUS_MISMATCH = "Status Mismatch"
CONTRACT_MISALIGNMENT = "Contract Misalignment"


def normalise(text) -> str:
    """Collapse whitespace so YAML line folding doesn't cause false differences."""
    return re.sub(r"\s+", " ", str(text)).strip() if text is not None else ""


def port_finding(estate: Estate, port: ProductPort, check: str, severity: Severity, message: str,
                 details: dict | None = None) -> Finding:
    product = estate.product_by_id.get(port.product_id)
    return Finding(
        check=check, severity=severity,
        asset_id=port.id, asset_type="Product Port", asset_name=port.name,
        asset_status=port.status, asset_link=port.link,
        data_product_id=port.product_id,
        data_product_name=product.name if product else "",
        domain=product.domain if product else "",
        product_status=product.status if product else "",
        owners=owners_of(product), message=message, details=details or {},
    )


def unmonitored_ports(estate: Estate) -> list[Finding]:
    return [
        port_finding(estate, port, UNMONITORED_PORT, Severity.FAIL,
                     f"{port.status} port has no DQ Metric linked to it")
        for port in estate.ports
        if port.status in LIVE_STATUSES and not port.metric_ids
    ]


def status_mismatches(estate: Estate) -> list[Finding]:
    findings = []
    for port in estate.ports:
        if port.status != PRODUCTION:
            continue
        offending = [
            m for m in (estate.metric_by_id.get(mid) for mid in port.metric_ids)
            if m is not None and m.status != PRODUCTION
        ]
        if offending:
            findings.append(port_finding(
                estate, port, STATUS_MISMATCH, Severity.FAIL,
                f"Production port has {len(offending)} DQ Metric(s) not in Production: "
                + ", ".join(f"{m.name} ({m.status})" for m in offending),
                {"offending_metrics": [
                    {"id": m.id, "name": m.name, "status": m.status, "link": m.link} for m in offending
                ]},
            ))
    return findings


def contract_misalignments(estate: Estate) -> list[Finding]:
    findings: list[Finding] = []
    for contract in estate.contracts:
        governed = [estate.port_by_id[p] for p in contract.port_ids if p in estate.port_by_id]
        product = estate.product_by_id.get(governed[0].product_id) if governed else None

        def contract_finding(message: str, details: dict) -> Finding:
            return Finding(
                check=CONTRACT_MISALIGNMENT, severity=Severity.FAIL,
                asset_id=contract.id, asset_type="Data Contract", asset_name=contract.name,
                asset_status=contract.status, asset_link=contract.link,
                data_product_id=product.id if product else "",
                data_product_name=product.name if product else "",
                domain=product.domain if product else "",
                product_status=product.status if product else "",
                owners=owners_of(product), message=message, details=details,
            )

        if contract.manifest_error:
            findings.append(contract_finding(f"Manifest could not be read: {contract.manifest_error}",
                                             {"field": "manifest"}))
            continue
        for field_name, manifest_value, asset_value in (
            ("contract Description", contract.manifest_purpose, contract.description),
            ("contract Limitation", contract.manifest_limitations, contract.limitation),
        ):
            if normalise(manifest_value) != normalise(asset_value):
                manifest_field = "purpose" if "Description" in field_name else "limitations"
                findings.append(contract_finding(
                    f"Manifest {manifest_field} differs from the {field_name}",
                    {"field": field_name, "manifest": manifest_value, "collibra": asset_value},
                ))
        for port in governed:
            if normalise(contract.manifest_purpose) != normalise(port.description):
                findings.append(port_finding(
                    estate, port, CONTRACT_MISALIGNMENT, Severity.FAIL,
                    f"Port Description differs from the purpose in contract {contract.name}",
                    {"field": "port Description", "contract_id": contract.id, "contract_name": contract.name,
                     "contract_link": contract.link, "manifest": contract.manifest_purpose,
                     "collibra": port.description},
                ))
    return findings
