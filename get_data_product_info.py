#!/usr/bin/env python3
"""
export_data_mesh_descriptions.py

Exports every "Data Product" and "Data Product Port" from Collibra with their
descriptions and the product -> port ("exposes data as") mapping, for a
description-quality audit.

Requires:  pip install requests
Auth:      set COLLIBRA_USER and COLLIBRA_PASSWORD (a technical/API user is
           best). If unset, you are prompted. Credentials are never written
           to disk or to the output files.

Usage:
  python export_data_mesh_descriptions.py --sample 3     # dry run, 3 products
  python export_data_mesh_descriptions.py                # full export
  python export_data_mesh_descriptions.py --owners       # also resolve owners
"""
import argparse
import csv
import getpass
import html
import json
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

BASE_URL = os.environ.get("COLLIBRA_URL", "https://eurocontrol.collibra.com").rstrip("/")
API = f"{BASE_URL}/rest/2.0"

PRODUCT_TYPE_NAME = "Data Product"
PORT_TYPE_NAME = "Data Product Port"
# Relation type "Data Product exposes data as Data Product Port"
EXPOSES_RELATION_TYPE_ID = "00000000-0000-0000-0000-000000050040"


# ----------------------------------------------------------------- HTTP ----
def make_session(user: str, password: str) -> requests.Session:
    s = requests.Session()
    s.auth = (user, password)
    s.headers.update({"Accept": "application/json"})
    retry = Retry(
        total=5,
        backoff_factor=1,
        status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["GET"],
    )
    s.mount("https://", HTTPAdapter(max_retries=retry, pool_maxsize=20))
    return s


def paginate(session, path, params=None, page_size=1000):
    """Yield every item of a paginated Collibra REST list endpoint."""
    offset = 0
    while True:
        p = dict(params or {}, limit=page_size, offset=offset)
        r = session.get(f"{API}{path}", params=p, timeout=60)
        r.raise_for_status()
        results = r.json().get("results", [])
        yield from results
        if len(results) < page_size:
            break
        offset += page_size


def get_asset_type_id(session, name: str) -> str:
    r = session.get(
        f"{API}/assetTypes",
        params={"name": name, "nameMatchMode": "EXACT", "limit": 10},
        timeout=60,
    )
    r.raise_for_status()
    results = r.json().get("results", [])
    if not results:
        sys.exit(f"Asset type not found: {name!r}")
    return results[0]["id"]


# ------------------------------------------------------------- helpers -----
TAG_RE = re.compile(r"<[^>]+>")


def clean_text(value):
    """Descriptions may be stored as rich text (HTML); return plain text."""
    if not isinstance(value, str):
        return value
    if "<" in value and ">" in value:
        value = html.unescape(TAG_RE.sub(" ", value))
        value = re.sub(r"[ \t]+", " ", value).strip()
    return value


def iso(ms):
    if not ms:
        return ""
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).isoformat()


def fetch_attributes(session, asset_id: str) -> dict:
    """All attributes of one asset as {attribute type name: value or [values]}."""
    out = {}
    for a in paginate(session, "/attributes", {"assetId": asset_id}, page_size=100):
        out.setdefault(a["type"]["name"], []).append(a.get("value"))
    return {k: (v[0] if len(v) == 1 else v) for k, v in out.items()}


def fetch_owners(session, asset_id: str, user_cache: dict) -> str:
    """'Role: Name <email>' entries for directly assigned responsibilities."""
    entries = []
    for r in paginate(
        session,
        "/responsibilities",
        {"resourceIds": [asset_id], "includeInherited": "false"},
        page_size=100,
    ):
        role = (r.get("role") or {}).get("name", "")
        owner = r.get("owner") or {}
        uid = owner.get("id")
        if uid and uid not in user_cache:
            resp = session.get(f"{API}/users/{uid}", timeout=60)
            if resp.ok:
                u = resp.json()
                user_cache[uid] = (
                    f"{u.get('firstName', '')} {u.get('lastName', '')}".strip()
                    + f" <{u.get('emailAddress', '')}>"
                )
            else:
                user_cache[uid] = uid
        entries.append(f"{role}: {user_cache.get(uid, uid)}")
    return "; ".join(entries)


# ---------------------------------------------------------------- main -----
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sample", type=int, default=0,
                    help="only export the first N products (and their ports)")
    ap.add_argument("--owners", action="store_true",
                    help="also resolve Owner/Technical Owner/SME (extra calls)")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--out", default=".", help="output directory")
    args = ap.parse_args()

    user = os.environ.get("COLLIBRA_USER") or input("Collibra user: ")
    password = os.environ.get("COLLIBRA_PASSWORD") or getpass.getpass("Collibra password: ")
    session = make_session(user, password)
    os.makedirs(args.out, exist_ok=True)

    # 1. Bulk list of products and ports
    product_type = get_asset_type_id(session, PRODUCT_TYPE_NAME)
    port_type = get_asset_type_id(session, PORT_TYPE_NAME)
    products = list(paginate(session, "/assets", {"typeIds": [product_type]}))
    ports = {p["id"]: p for p in paginate(session, "/assets", {"typeIds": [port_type]})}
    print(f"Found {len(products)} data products and {len(ports)} ports")

    # 2. Bulk list of "exposes data as" relations -> product/port mapping
    product_ids = {p["id"] for p in products}
    ports_of, parent_of = {}, {}
    for rel in paginate(session, "/relations", {"relationTypeId": EXPOSES_RELATION_TYPE_ID}):
        src, tgt = rel["source"]["id"], rel["target"]["id"]
        if src in product_ids and tgt in ports:
            ports_of.setdefault(src, []).append(tgt)
            parent_of[tgt] = src

    if args.sample:
        products = products[: args.sample]
        keep = {pid for p in products for pid in ports_of.get(p["id"], [])}
        ports = {k: v for k, v in ports.items() if k in keep}
        print(f"Sample mode: {len(products)} products, {len(ports)} ports")

    # 3. Attributes (descriptions etc.) per asset, in parallel
    all_assets = products + list(ports.values())
    ids = [a["id"] for a in all_assets]
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        attrs = dict(zip(ids, pool.map(lambda i: fetch_attributes(session, i), ids)))
        owners = {}
        if args.owners:
            cache = {}
            owners = dict(zip(ids, pool.map(lambda i: fetch_owners(session, i, cache), ids)))

    by_id = {a["id"]: a for a in all_assets}

    def base(a):
        at = attrs.get(a["id"], {})
        return {
            "id": a["id"],
            "name": a.get("displayName") or a.get("name"),
            "link": f"{BASE_URL}/asset/{a['id']}",
            "status": (a.get("status") or {}).get("name", ""),
            "domain": (a.get("domain") or {}).get("name", ""),
            "last_modified": iso(a.get("lastModifiedOn")),
            "description": clean_text(at.get("Description", "")) or "",
            "owners": owners.get(a["id"], ""),
            "attributes_json": json.dumps(at, ensure_ascii=False, default=str),
        }

    product_rows, port_rows = [], []
    for p in products:
        at = attrs.get(p["id"], {})
        row = base(p)
        pids = ports_of.get(p["id"], [])
        row.update({
            "category": at.get("Data Product Category", ""),
            "business_case": clean_text(at.get("Business Case", "")) or "",
            "business_value": clean_text(at.get("Business Value", "")) or "",
            "port_count": len(pids),
            "port_names": " | ".join(ports[i]["displayName"] if "displayName" in ports[i]
                                     else ports[i]["name"] for i in pids if i in ports),
            "port_ids": " | ".join(pids),
        })
        product_rows.append(row)

    for pid, port in ports.items():
        at = attrs.get(pid, {})
        parent = by_id.get(parent_of.get(pid, ""), {})
        row = base(port)
        row.update({
            "parent_product_id": parent_of.get(pid, ""),
            "parent_product_name": parent.get("displayName") or parent.get("name", ""),
            "version": at.get("Version", ""),
            "access_method": at.get("Access Method", ""),
            "access_instructions": clean_text(at.get("Access Instructions", "")) or "",
            "refresh_frequency": at.get("Refresh Frequency", ""),
            "security_classification": at.get("Security Classification", ""),
            "consumable": at.get("Consumable", ""),
        })
        port_rows.append(row)

    # 4. Write outputs
    def write_csv(name, rows):
        if not rows:
            return
        path = os.path.join(args.out, name)
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)
        print(f"Wrote {path} ({len(rows)} rows)")

    write_csv("products.csv", product_rows)
    write_csv("ports.csv", port_rows)
    with open(os.path.join(args.out, "export.json"), "w", encoding="utf-8") as f:
        json.dump({"products": product_rows, "ports": port_rows}, f,
                  ensure_ascii=False, indent=2, default=str)

    # 5. Sanity summary
    print("\n--- Sanity check ---")
    print("Products without output ports:", sum(1 for r in product_rows if r["port_count"] == 0))
    print("Ports without a parent product:", sum(1 for r in port_rows if not r["parent_product_id"]))
    print("Products with empty description:", sum(1 for r in product_rows if not r["description"]))
    print("Ports with empty description:", sum(1 for r in port_rows if not r["description"]))


if __name__ == "__main__":
    main()