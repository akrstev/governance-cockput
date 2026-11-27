"""Builders for in-memory Estates used by engine-seam tests."""
from governance_cockpit.model import (
    DataContract,
    DataProduct,
    DQMetric,
    Estate,
    ProductPort,
)


class EstateBuilder:
    def __init__(self):
        self.products: list[DataProduct] = []
        self.ports: list[ProductPort] = []
        self.metrics: list[DQMetric] = []
        self.contracts: list[DataContract] = []

    def product(self, id, *, status="Production", owners=("Ann Owner",), description="A product.",
                name=None, domain="Domain A", category="Source-Aligned"):
        self.products.append(DataProduct(
            id=id, name=name or id, status=status, domain=domain, description=description,
            category=category, owners=list(owners), link=f"https://collibra/asset/{id}",
        ))
        return self

    def port(self, id, product_id, *, status="Production", metrics=(), description="A port.",
             name=None, inputs_to=()):
        self.ports.append(ProductPort(
            id=id, name=name or id, status=status, description=description, product_id=product_id,
            metric_ids=list(metrics), input_to_product_ids=list(inputs_to),
            link=f"https://collibra/asset/{id}",
        ))
        return self

    def metric(self, id, *, status="Production"):
        self.metrics.append(DQMetric(id=id, name=id, status=status, link=f"https://collibra/asset/{id}"))
        return self

    def contract(self, id, *, port_ids=(), purpose="Purpose.", limitations="Limits.",
                 description="Purpose.", limitation="Limits.", manifest_error=None, status="Production"):
        self.contracts.append(DataContract(
            id=id, name=id, link=f"https://collibra/asset/{id}",
            manifest_purpose=None if manifest_error else purpose,
            manifest_limitations=None if manifest_error else limitations,
            manifest_error=manifest_error, description=description, limitation=limitation,
            port_ids=list(port_ids), status=status,
        ))
        return self

    def build(self) -> Estate:
        return Estate(products=self.products, ports=self.ports, metrics=self.metrics,
                      contracts=self.contracts)
