from governance_cockpit.engine import run_governance_checks
from governance_cockpit.model import Severity

from builders import EstateBuilder

UNMONITORED = "Unmonitored Port"


def findings_of(result, check):
    return [f for f in result.findings if f.check == check]


def run(estate, **kwargs):
    kwargs.setdefault("checks", [UNMONITORED])
    return run_governance_checks(estate, **kwargs)


def test_live_port_without_metric_is_an_unmonitored_port_fail():
    estate = EstateBuilder().product("P1", owners=["Ann Owner"]).port("port1", "P1", status="Test").build()

    [finding] = findings_of(run(estate), UNMONITORED)

    assert finding.severity == Severity.FAIL
    assert finding.asset_id == "port1"
    assert finding.asset_type == "Product Port"
    assert finding.data_product_id == "P1"
    assert finding.owners == ["Ann Owner"]


def test_only_ports_with_a_live_status_can_be_unmonitored():
    estate = (EstateBuilder().product("P1")
              .port("dev", "P1", status="Development")
              .port("retiring", "P1", status="To Be Decommissioned")
              .port("gone", "P1", status="Decommissioned")
              .port("test", "P1", status="Test")
              .port("pre", "P1", status="Pre-Production")
              .port("prod", "P1", status="Production")
              .build())

    flagged = {f.asset_id for f in findings_of(run(estate), UNMONITORED)}

    assert flagged == {"test", "pre", "prod"}


def test_port_status_decides_not_its_product_status():
    estate = (EstateBuilder().product("P1", status="Production")
              .port("new-port", "P1", status="Development")
              .product("P2", status="Development")
              .port("live-port", "P2", status="Production")
              .build())

    flagged = {f.asset_id for f in findings_of(run(estate), UNMONITORED)}

    assert flagged == {"live-port"}


def test_port_with_a_linked_metric_is_monitored():
    estate = (EstateBuilder().product("P1").metric("m1", status="Test")
              .port("port1", "P1", metrics=["m1"]).build())

    assert findings_of(run(estate), UNMONITORED) == []


def test_finding_on_a_product_without_owner_is_unassigned():
    estate = EstateBuilder().product("P1", owners=[]).port("port1", "P1").build()

    [finding] = findings_of(run(estate), UNMONITORED)

    assert finding.owners == ["Unassigned"]


STATUS_MISMATCH = "Status Mismatch"


def test_production_port_with_any_non_production_metric_is_a_status_mismatch():
    estate = (EstateBuilder().product("P1")
              .metric("m-prod", status="Production").metric("m-test", status="Test")
              .port("port1", "P1", status="Production", metrics=["m-prod", "m-test"])
              .build())

    [finding] = findings_of(run(estate, checks=[STATUS_MISMATCH]), STATUS_MISMATCH)

    assert finding.severity == Severity.FAIL
    assert finding.asset_id == "port1"
    assert finding.details["offending_metrics"] == [
        {"id": "m-test", "name": "m-test", "status": "Test", "link": "https://collibra/asset/m-test"}
    ]


def test_production_port_with_a_decommissioned_metric_is_a_status_mismatch():
    estate = (EstateBuilder().product("P1").metric("m-old", status="Decommissioned")
              .port("port1", "P1", status="Production", metrics=["m-old"]).build())

    assert [f.asset_id for f in findings_of(run(estate, checks=[STATUS_MISMATCH]), STATUS_MISMATCH)] == ["port1"]


def test_only_production_ports_are_checked_for_status_mismatch():
    estate = (EstateBuilder().product("P1")
              .metric("m-prod", status="Production").metric("m-test", status="Test")
              .port("test-port", "P1", status="Test", metrics=["m-prod", "m-test"])
              .port("clean-prod-port", "P1", status="Production", metrics=["m-prod"])
              .build())

    assert findings_of(run(estate, checks=[STATUS_MISMATCH]), STATUS_MISMATCH) == []


CONTRACT = "Contract Misalignment"


def contract_findings(estate):
    return findings_of(run(estate, checks=[CONTRACT]), CONTRACT)


def test_aligned_contract_has_no_findings_even_with_different_whitespace():
    estate = (EstateBuilder().product("P1").port("port1", "P1", description="Flights\nper day.")
              .contract("C1", port_ids=["port1"], purpose="Flights per   day.", description=" Flights per day.",
                        limitations="None.", limitation="None.\n")
              .build())

    assert contract_findings(estate) == []


def test_each_contract_mismatch_is_its_own_finding():
    estate = (EstateBuilder().product("P1", owners=["Ann"])
              .port("port1", "P1", description="Old purpose.").port("port2", "P1", description="Other.")
              .port("port3", "P1", description="Right purpose.")
              .contract("C1", port_ids=["port1", "port2", "port3"], purpose="Right purpose.",
                        description="Wrong purpose.", limitations="L1.", limitation=None)
              .build())

    findings = contract_findings(estate)

    assert sorted((f.asset_id, f.details["field"]) for f in findings) == [
        ("C1", "contract Description"),
        ("C1", "contract Limitation"),
        ("port1", "port Description"),
        ("port2", "port Description"),
    ]
    assert {f.severity for f in findings} == {Severity.FAIL}
    assert {f.data_product_id for f in findings} == {"P1"}
    assert all(f.owners == ["Ann"] for f in findings)


def test_unreadable_manifest_is_one_contract_finding():
    estate = (EstateBuilder().product("P1").port("port1", "P1")
              .contract("C1", port_ids=["port1"], manifest_error="YAMLError: bad indent").build())

    [finding] = contract_findings(estate)

    assert finding.asset_id == "C1"
    assert finding.asset_type == "Data Contract"
    assert "YAMLError: bad indent" in finding.message


def test_contract_misalignment_findings_carry_the_contract_status():
    estate = (EstateBuilder().product("P1").port("port1", "P1", description="Purpose.")
              .contract("C1", port_ids=["port1"], description="Different.", status="Test").build())

    [finding] = findings_of(run(estate, checks=["Contract Misalignment"]), "Contract Misalignment")

    assert finding.asset_status == "Test"
