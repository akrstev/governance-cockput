"""Presentation helpers: turn Findings and run product rows into tables for the app and downloads."""
from __future__ import annotations

import io
from typing import Any

import pandas as pd

from .model import Finding, Severity
from .summary import product_cell_counts

NO_PRODUCT_ID = "__none__"
NO_PRODUCT = {"product_id": NO_PRODUCT_ID, "name": "(No Data Product)", "domain": "", "status": "",
              "owners": [], "link": ""}


def details_text(f: Finding) -> str:
    """A human-readable rendering of a Finding's details, for tables and downloads."""
    d: dict[str, Any] = f.details or {}
    lines: list[str] = []
    for c in d.get("criteria", []):
        lines.append(f"{c.get('grade')}: {c.get('criterion')} — {c.get('explanation')}")
    for m in d.get("offending_metrics", []):
        lines.append(f"Metric '{m.get('name')}' is {m.get('status')}")
    if "field" in d:
        lines.append(f"Field: {d['field']}")
        if d.get("contract_name"):
            lines.append(f"Contract: {d['contract_name']}")
        if "manifest" in d:
            lines.append(f"Manifest: {d['manifest']}")
        if "collibra" in d:
            lines.append(f"Collibra: {d['collibra']}")
    if "why_paired" in d:
        lines.append("Paired because: " + "; ".join(d["why_paired"]))
    if d.get("shared_inputs"):
        lines.append("Shared Inputs: " + ", ".join(d["shared_inputs"]))
    handled = {"criteria", "offending_metrics", "field", "contract_name", "contract_id", "contract_link",
               "manifest", "collibra", "why_paired", "shared_inputs", "reason", "description",
               "related_description"}
    for key, value in d.items():
        if key not in handled:
            lines.append(f"{key}: {value}")
    return "\n".join(lines)


def findings_frame(findings: list[Finding], run: dict | None = None) -> pd.DataFrame:
    rows = []
    for f in findings:
        rows.append({
            "Run id": (run or {}).get("run_id", ""),
            "Run started": (run or {}).get("started_at", ""),
            "Check": f.check,
            "Severity": f.severity.value,
            "Data Product": f.data_product_name,
            "Domain": f.domain,
            "Product Status": f.product_status,
            "Owners": ", ".join(f.owners),
            "Asset type": f.asset_type,
            "Asset": f.asset_name,
            "Asset Status": f.asset_status,
            "Message": f.message,
            "Details": details_text(f),
            "Related asset type": f.related_asset_type,
            "Related asset": f.related_asset_name,
            "Related Data Product": f.related_data_product_name,
            "Collibra link": f.asset_link,
            "Asset id": f.asset_id,
            "Data Product id": f.data_product_id,
            "Related asset id": f.related_asset_id,
        })
    return pd.DataFrame(rows, columns=[
        "Run id", "Run started", "Check", "Severity", "Data Product", "Domain", "Product Status", "Owners",
        "Asset type", "Asset", "Asset Status", "Message", "Details", "Related asset type", "Related asset",
        "Related Data Product", "Collibra link", "Asset id", "Data Product id", "Related asset id",
    ])


def grid_products(products: list[dict], findings: list[Finding]) -> list[dict]:
    """Run product rows, plus a catch-all row when some Findings belong to no known Data Product."""
    known = {p["product_id"] for p in products}
    orphans = any(not f.data_product_id or f.data_product_id not in known for f in findings
                  if not (f.related_data_product_id and f.related_data_product_id in known))
    return products + ([NO_PRODUCT] if orphans else [])


def product_findings(findings: list[Finding], product_id: str, known: set[str]) -> list[Finding]:
    if product_id == NO_PRODUCT_ID:
        return [f for f in findings
                if f.data_product_id not in known and f.related_data_product_id not in known]
    return [f for f in findings if f.concerns_product(product_id)]


def cell_label(counts: dict[str, int]) -> str:
    fail, warn = counts[Severity.FAIL.value], counts[Severity.WARNING.value]
    parts = ([f"✖ {fail}"] if fail else []) + ([f"⚠ {warn}"] if warn else [])
    return "  ".join(parts) or "✓"


def grid_frame(products: list[dict], findings: list[Finding], checks: list[str]) -> pd.DataFrame:
    known = {p["product_id"] for p in products}
    rows = []
    for p in products:
        mine = product_findings(findings, p["product_id"], known)
        row = {"Data Product": p["name"], "Domain": p["domain"], "Status": p["status"],
               "Owners": ", ".join(p["owners"]) or "Unassigned"}
        for check in checks:
            row[check] = cell_label(product_cell_counts(mine, p["product_id"], check)
                                    if p["product_id"] != NO_PRODUCT_ID
                                    else _counts([f for f in mine if f.check == check]))
        row["_findings"] = len(mine)
        row["_id"] = p["product_id"]
        rows.append(row)
    return pd.DataFrame(rows)


def _counts(findings: list[Finding]) -> dict[str, int]:
    return {s.value: sum(1 for f in findings if f.severity == s) for s in Severity}


def to_excel(frame: pd.DataFrame) -> bytes:
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        frame.to_excel(writer, index=False, sheet_name="Findings")
        sheet = writer.sheets["Findings"]
        for column in sheet.columns:
            width = max((len(str(c.value or "")) for c in column[:200]), default=10)
            sheet.column_dimensions[column[0].column_letter].width = min(max(width, 10), 80)
    return buffer.getvalue()
