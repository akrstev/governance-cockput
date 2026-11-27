"""Read-only Collibra adapter: loads one Estate snapshot per run and validates configured IDs.

Nothing in this module writes to Collibra.
"""
from __future__ import annotations

import html
import re
from concurrent.futures import ThreadPoolExecutor
from typing import Callable, Iterator

import requests
import yaml
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from .model import DataContract, DataProduct, DQMetric, Estate, ProductPort
from .settings import Settings

Progress = Callable[[str, float], None]

MANIFEST_PATH = "/rest/dataProduct/v1/dataContracts/{id}/activeVersion/manifest"
_TAG_RE = re.compile(r"<[^>]+>")


def clean_text(value) -> str:
    """Descriptions may be stored as rich text (HTML); return plain text."""
    if not isinstance(value, str):
        return ""
    if "<" in value and ">" in value:
        value = html.unescape(_TAG_RE.sub(" ", value))
    return re.sub(r"[ \t]+", " ", value).strip()


def manifest_description(raw: str) -> tuple[str, str]:
    manifest = yaml.safe_load(raw)
    if not isinstance(manifest, dict) or not isinstance(manifest.get("description"), dict):
        raise ValueError("Manifest is missing a description mapping")
    description = manifest["description"]
    for name in ("purpose", "limitations"):
        if not isinstance(description.get(name), str):
            raise ValueError(f"Manifest description.{name} is missing or is not text")
    return description["purpose"], description["limitations"]


class CollibraReader:
    def __init__(self, settings: Settings, user: str, password: str):
        self.settings = settings
        self.base = settings.collibra_url
        self.session = requests.Session()
        self.session.auth = (user, password)
        self.session.headers.update({"Accept": "application/json"})
        retry = Retry(total=5, backoff_factor=1, status_forcelist=[429, 500, 502, 503, 504],
                      allowed_methods=["GET"])
        self.session.mount("https://", HTTPAdapter(max_retries=retry, pool_maxsize=32))
        self._names: dict[str, str] = {}

    # ------------------------------------------------------------------ HTTP
    def _get(self, path: str, *, accept: str = "application/json", **params) -> requests.Response:
        r = self.session.get(self.base + path, params=params or None, headers={"Accept": accept}, timeout=60)
        r.raise_for_status()
        return r

    def _paged(self, path: str, page_size: int = 1000, **params) -> Iterator[dict]:
        offset = 0
        while True:
            results = self._get(path, limit=page_size, offset=offset, **params).json().get("results", [])
            yield from results
            if len(results) < page_size:
                return
            offset += page_size

    def _link(self, asset_id: str) -> str:
        return f"{self.base}/asset/{asset_id}"

    # ------------------------------------------------------------ validation
    def validate_ids(self) -> list[str]:
        """Return a problem message for every configured ID or name Collibra does not know."""
        s = self.settings
        checks = [
            ("/rest/2.0/assetTypes/{}", "Data Product asset type", s.data_product_type_id),
            ("/rest/2.0/assetTypes/{}", "Product Port asset type", s.product_port_type_id),
            ("/rest/2.0/assetTypes/{}", "Data Contract asset type", s.data_contract_type_id),
            ("/rest/2.0/assetTypes/{}", "DQ Metric asset type", s.dq_metric_type_id),
            ("/rest/2.0/relationTypes/{}", "exposes relation", s.exposes_relation_id),
            ("/rest/2.0/relationTypes/{}", "input port relation", s.input_port_relation_id),
            ("/rest/2.0/relationTypes/{}", "governs relation", s.governs_relation_id),
            ("/rest/2.0/relationTypes/{}", "port-to-metric relation", s.port_metric_relation_id),
            ("/rest/2.0/attributeTypes/{}", "Description attribute", s.description_attribute_id),
            ("/rest/2.0/attributeTypes/{}", "Limitation attribute", s.limitation_attribute_id),
        ] + [("/rest/2.0/statuses/{}", f"status '{name}'", sid) for name, sid in s.status_ids.items()]
        problems = []
        for path, label, value in checks:
            try:
                self._get(path.format(value))
            except requests.HTTPError as e:
                problems.append(f"{label} ID {value} not found in Collibra ({e.response.status_code})")
        try:
            self._owner_role_id()
        except LookupError as e:
            problems.append(str(e))
        return problems

    def _owner_role_id(self) -> str:
        name = self.settings.owner_role_name
        for role in self._paged("/rest/2.0/roles", name=name):
            if role.get("name") == name:
                return role["id"]
        raise LookupError(f"Responsibility role '{name}' not found in Collibra")

    # ---------------------------------------------------------------- reading
    def read_estate(self, progress: Progress | None = None) -> Estate:
        s = self.settings
        report = progress or (lambda phase, fraction: None)
        status_by_id = {sid: name for name, sid in s.status_ids.items()}

        report("Reading assets from Collibra", 0.0)
        products = list(self._paged("/rest/2.0/assets", typeIds=s.data_product_type_id))
        ports = list(self._paged("/rest/2.0/assets", typeIds=s.product_port_type_id))
        metrics = list(self._paged("/rest/2.0/assets", typeIds=s.dq_metric_type_id))
        contracts = list(self._paged("/rest/2.0/assets", typeIds=s.data_contract_type_id))
        product_ids = {a["id"] for a in products}
        port_ids = {a["id"] for a in ports}
        metric_ids = {a["id"] for a in metrics}
        contract_ids = {a["id"] for a in contracts}

        report("Reading relations from Collibra", 0.15)
        exposing_product = {
            port: product
            for product, port in self._pairs(s.exposes_relation_id, product_ids, port_ids)
        }
        inputs: dict[str, list[str]] = {}
        for port, product in self._pairs(s.input_port_relation_id, port_ids, product_ids):
            inputs.setdefault(port, []).append(product)
        port_metrics: dict[str, list[str]] = {}
        # The port-to-metric relation type is generic; only DQ Metric ends count.
        for port, metric in self._pairs(s.port_metric_relation_id, port_ids, metric_ids):
            port_metrics.setdefault(port, []).append(metric)
        governed: dict[str, list[str]] = {}
        for contract, port in self._pairs(s.governs_relation_id, contract_ids, port_ids):
            governed.setdefault(contract, []).append(port)

        report("Reading descriptions from Collibra", 0.3)
        with ThreadPoolExecutor(max_workers=s.collibra_workers) as pool:
            text_assets = products + ports + contracts
            attrs = dict(zip([a["id"] for a in text_assets],
                             pool.map(lambda a: self._attributes(a["id"]), text_assets)))
            report("Reading owners and contract manifests from Collibra", 0.6)
            role_id = self._owner_role_id()
            owners = dict(zip([a["id"] for a in products],
                              pool.map(lambda a: self._owners(a["id"], role_id), products)))
            manifests = dict(zip([a["id"] for a in contracts],
                                 pool.map(lambda a: self._manifest(a["id"]), contracts)))

        def status(asset: dict) -> str:
            st = asset.get("status") or {}
            return status_by_id.get(st.get("id", ""), st.get("name", ""))

        def name(asset: dict) -> str:
            return asset.get("displayName") or asset.get("name") or asset["id"]

        def described(asset_id: str) -> str:
            return clean_text(attrs.get(asset_id, {}).get(s.description_attribute_id))

        estate_products = [
            DataProduct(
                id=a["id"], name=name(a), status=status(a), domain=(a.get("domain") or {}).get("name", ""),
                description=described(a["id"]),
                category=str(attrs[a["id"]].get(s.category_attribute_name) or ""),
                owners=owners[a["id"]], link=self._link(a["id"]),
            )
            for a in products
        ]
        estate_ports = [
            ProductPort(
                id=a["id"], name=name(a), status=status(a), description=described(a["id"]),
                product_id=exposing_product.get(a["id"], ""), metric_ids=port_metrics.get(a["id"], []),
                input_to_product_ids=inputs.get(a["id"], []), link=self._link(a["id"]),
            )
            for a in ports
        ]
        estate_metrics = [
            DQMetric(id=a["id"], name=name(a), status=status(a), link=self._link(a["id"]))
            for a in metrics
        ]
        estate_contracts = []
        for a in contracts:
            purpose, limitations, error = manifests[a["id"]]
            governed_ports = governed.get(a["id"], [])
            estate_contracts.append(DataContract(
                id=a["id"], name=name(a), link=self._link(a["id"]),
                manifest_purpose=purpose, manifest_limitations=limitations, manifest_error=error,
                description=clean_text(attrs[a["id"]].get(s.description_attribute_id)),
                limitation=clean_text(attrs[a["id"]].get(s.limitation_attribute_id)),
                port_ids=governed_ports, status=status(a),
            ))
        report("Collibra snapshot complete", 1.0)
        return Estate(products=estate_products, ports=estate_ports, metrics=estate_metrics,
                      contracts=estate_contracts)

    def _pairs(self, relation_type_id: str, left: set[str], right: set[str]) -> Iterator[tuple[str, str]]:
        """Yield (left, right) for every relation of a type, whichever end is source or target."""
        seen = set()
        for rel in self._paged("/rest/2.0/relations", relationTypeId=relation_type_id):
            src, tgt = rel["source"]["id"], rel["target"]["id"]
            if src in left and tgt in right:
                pair = (src, tgt)
            elif tgt in left and src in right:
                pair = (tgt, src)
            else:
                continue
            if pair not in seen:
                seen.add(pair)
                yield pair

    def _attributes(self, asset_id: str) -> dict[str, object]:
        """Attribute values of one asset, keyed by attribute type ID and by attribute type name."""
        out: dict[str, object] = {}
        for a in self._paged("/rest/2.0/attributes", page_size=100, assetId=asset_id):
            out.setdefault(a["type"]["id"], a.get("value"))
            out.setdefault(a["type"]["name"], a.get("value"))
        return out

    def _owners(self, asset_id: str, role_id: str) -> list[str]:
        names = []
        for r in self._paged("/rest/2.0/responsibilities", page_size=100, resourceIds=asset_id,
                             roleIds=role_id, includeInherited="false"):
            owner = r.get("owner") or {}
            if owner.get("id"):
                names.append(self._owner_name(owner["id"], owner.get("resourceType", "")))
        return names

    def _owner_name(self, owner_id: str, resource_type: str) -> str:
        if owner_id not in self._names:
            try:
                if resource_type == "UserGroup":
                    self._names[owner_id] = self._get(f"/rest/2.0/userGroups/{owner_id}").json().get("name", owner_id)
                else:
                    u = self._get(f"/rest/2.0/users/{owner_id}").json()
                    full = f"{u.get('firstName', '')} {u.get('lastName', '')}".strip()
                    self._names[owner_id] = full or u.get("userName", owner_id)
            except requests.HTTPError:
                self._names[owner_id] = owner_id
        return self._names[owner_id]

    def _manifest(self, contract_id: str) -> tuple[str | None, str | None, str | None]:
        try:
            raw = self._get(MANIFEST_PATH.format(id=contract_id), accept="*/*").text
            purpose, limitations = manifest_description(raw)
            return purpose, limitations, None
        except (requests.RequestException, yaml.YAMLError, ValueError) as e:
            return None, None, f"{type(e).__name__}: {e}"
