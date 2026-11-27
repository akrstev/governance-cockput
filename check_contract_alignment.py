#!/usr/bin/env python3
"""
Check alignment of Collibra data contract manifests against Collibra assets.

For every data contract it compares:
  1. manifest description.purpose      vs  contract asset "Description"
  2. manifest description.limitations  vs  contract asset "Limitation"
  3. manifest description.purpose      vs  linked Data Product Port "Description"

Output: a CSV with one row per contract + a console summary.
All visible Data Contract assets are inspected, including those without a
readable active manifest, which are reported as errors. All linked ports are
checked. Comparisons ignore whitespace differences.

Setup:
    pip install requests pyyaml
    $env:COLLIBRA_URL = "https://eurocontrol.collibra.com"
    $env:COLLIBRA_USER = "..."
    $env:COLLIBRA_PASSWORD = "..."
Run:
    python check_contract_alignment.py [--out alignment_report.csv]

"""
import argparse
import csv
import os
import re
import sys
import time

import requests
import yaml

BASE_URL = os.environ.get("COLLIBRA_URL", "https://eurocontrol.collibra.com").rstrip("/")
AUTH = (os.environ.get("COLLIBRA_USER", ""), os.environ.get("COLLIBRA_PASSWORD", ""))

LIST_CONTRACTS = "/rest/2.0/assets"
MANIFEST_PATH = "/rest/dataProduct/v1/dataContracts/{id}/activeVersion/manifest"
ATTRIBUTES_PATH = "/rest/2.0/attributes"
RELATIONS_PATH = "/rest/2.0/relations"
CONTRACT_TYPE = "00000000-0000-0000-0000-000000050003"
DESCRIPTION_TYPE = "00000000-0000-0000-0000-000000003114"
LIMITATION_TYPE = "0198f06b-cc9a-7e10-93b2-2ae334255ac8"
CONTRACT_TO_PORT_RELATION_TYPE = "00000000-0000-0000-0000-000000050044"

session = requests.Session()
session.auth = AUTH
session.headers.update({"Accept": "application/json"})


def get(path, *, accept="application/json", **params):
    """GET with simple retry/backoff. Returns the Response."""
    url = BASE_URL + path
    for attempt in range(4):
        r = session.get(url, params=params or None, headers={"Accept": accept}, timeout=60)
        if r.status_code in (429, 502, 503, 504):
            time.sleep(2 ** attempt)
            continue
        r.raise_for_status()
        return r
    r.raise_for_status()
    return r


def norm(text):
    """Normalise whitespace so YAML line folding doesn't cause false diffs."""
    if text is None:
        return ""
    return re.sub(r"\s+", " ", str(text)).strip()


def attribute_value(asset_id, type_id):
    data = get(ATTRIBUTES_PATH, assetId=asset_id, typeIds=type_id, limit=2).json()
    results = data["results"]
    if len(results) > 1:
        raise ValueError(f"Multiple attributes of type {type_id} on asset {asset_id}")
    return results[0].get("value") if results else None


def paged_results(path, **params):
    """Yield all results using the Core API's cursor pagination."""
    cursor = ""
    seen = set()
    while True:
        data = get(path, limit=500, cursor=cursor, **params).json()
        yield from data["results"]
        next_cursor = data.get("nextCursor")
        if not next_cursor:
            break
        if next_cursor in seen:
            raise ValueError(f"Repeated pagination cursor from {path}")
        seen.add(next_cursor)
        cursor = next_cursor


def list_contracts():
    return paged_results(LIST_CONTRACTS, typeIds=CONTRACT_TYPE, sortField="ID")


def linked_ports(contract_id):
    return [
        rel["target"]
        for rel in paged_results(
            RELATIONS_PATH,
            sourceId=contract_id,
            relationTypeId=CONTRACT_TO_PORT_RELATION_TYPE,
        )
    ]


def manifest_description(raw):
    manifest = yaml.safe_load(raw)
    if not isinstance(manifest, dict) or not isinstance(manifest.get("description"), dict):
        raise ValueError("Manifest is missing a description mapping")
    description = manifest["description"]
    for field in ("purpose", "limitations"):
        if not isinstance(description.get(field), str):
            raise ValueError(f"Manifest description.{field} is missing or is not text")
    return description["purpose"], description["limitations"]


def compare(manifest_value, asset_value):
    if asset_value is None:
        return "DIFF"
    if not isinstance(asset_value, str):
        raise ValueError("Collibra text attribute is not a string")
    return "OK" if norm(manifest_value) == norm(asset_value) else "DIFF"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="alignment_report.csv")
    args = ap.parse_args()

    if not all(AUTH):
        sys.exit("Set COLLIBRA_USER and COLLIBRA_PASSWORD environment variables.")

    rows = []
    for i, contract in enumerate(list_contracts(), start=1):
        cid = contract["id"]
        row = {
            "contract_id": cid,
            "contract_name": contract.get("displayName") or contract.get("name", ""),
            "contract_link": f"{BASE_URL}/asset/{cid}",
            "port_id": "",
            "port_name": "",
            "purpose_vs_contract_description": "",
            "limitations_vs_contract_limitation": "",
            "purpose_vs_port_description": "",
            "aligned": "",
            "notes": "",
        }
        try:
            manifest_raw = get(MANIFEST_PATH.format(id=cid), accept="*/*").text
            m_purpose, m_limits = manifest_description(manifest_raw)
            row["purpose_vs_contract_description"] = compare(m_purpose, attribute_value(cid, DESCRIPTION_TYPE))
            row["limitations_vs_contract_limitation"] = compare(m_limits, attribute_value(cid, LIMITATION_TYPE))

            ports = linked_ports(cid)
            if not ports:
                row["purpose_vs_port_description"] = "NO PORT"
            else:
                row["port_id"] = "; ".join(port["id"] for port in ports)
                row["port_name"] = "; ".join(port.get("name", port["id"]) for port in ports)
                different_ports = [
                    port["id"] for port in ports
                    if compare(m_purpose, attribute_value(port["id"], DESCRIPTION_TYPE)) == "DIFF"
                ]
                row["purpose_vs_port_description"] = "DIFF" if different_ports else "OK"
                if different_ports:
                    row["notes"] = "Different or missing port descriptions: " + ", ".join(different_ports)

            checks = [
                row["purpose_vs_contract_description"],
                row["limitations_vs_contract_limitation"],
                row["purpose_vs_port_description"],
            ]
            row["aligned"] = "YES" if all(c == "OK" for c in checks) else "NO"
        except (requests.RequestException, yaml.YAMLError, ValueError, KeyError, TypeError) as e:
            row["aligned"] = "ERROR"
            row["notes"] = f"{type(e).__name__}: {e}"

        rows.append(row)
        print(f"[{i}] {row['contract_name'] or cid}: {row['aligned']}")

    fieldnames = [
        "contract_id", "contract_name", "contract_link", "port_id", "port_name",
        "purpose_vs_contract_description", "limitations_vs_contract_limitation",
        "purpose_vs_port_description", "aligned", "notes",
    ]
    with open(args.out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)

    not_aligned = [r for r in rows if r["aligned"] == "NO"]
    errors = [r for r in rows if r["aligned"] == "ERROR"]
    print("\n==== SUMMARY ====")
    print(f"Contracts found:   {len(rows)}")
    print(f"Contracts checked: {len(rows) - len(errors)}")
    print(f"Aligned:           {sum(r['aligned'] == 'YES' for r in rows)}")
    print(f"Not aligned:       {len(not_aligned)}")
    print(f"Errors:            {len(errors)}")
    for r in not_aligned:
        print(
            f" - {r['contract_name']} | purpose/desc={r['purpose_vs_contract_description']} "
            f"limit={r['limitations_vs_contract_limitation']} "
            f"purpose/port={r['purpose_vs_port_description']} | {r['contract_link']} "
            f"{r['notes']}"
        )
    for r in errors:
        print(f" ! ERROR {r['contract_name'] or r['contract_id']}: {r['notes']}")
    print(f"\nFull report: {args.out}")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())