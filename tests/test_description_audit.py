from governance_cockpit.engine import run_governance_checks
from governance_cockpit.model import Severity

from builders import EstateBuilder
from fake_ai import ScriptedAI

AUDIT = "Description Audit"


def audit(estate, ai, **kwargs):
    result = run_governance_checks(estate, checks=[AUDIT], ai=ai, **kwargs)
    return [f for f in result.findings if f.check == AUDIT], result


def test_empty_product_description_fails_without_calling_the_ai():
    ai = ScriptedAI()
    estate = EstateBuilder().product("P1", description="   ").build()

    [finding], _ = audit(estate, ai)

    assert finding.severity == Severity.FAIL
    assert finding.asset_id == "P1"
    assert finding.asset_type == "Data Product"
    assert "empty" in finding.message.lower()
    assert ai.judged == []


def test_product_description_with_a_criterion_not_met_fails():
    ai = ScriptedAI(grades={"P1": {"audience": "Not met", "jargon": "Partly met"}})
    estate = EstateBuilder().product("P1", description="NM ENV CACD data.").build()

    [finding], _ = audit(estate, ai)

    assert finding.severity == Severity.FAIL
    grades = {c["id"]: c["grade"] for c in finding.details["criteria"]}
    assert grades["audience"] == "Not met"
    assert grades["jargon"] == "Partly met"
    assert grades["purpose"] == "Met"


def test_product_description_with_only_partly_met_criteria_is_a_warning():
    ai = ScriptedAI(grades={"P1": {"purpose": "Partly met"}})
    estate = EstateBuilder().product("P1").build()

    [finding], _ = audit(estate, ai)

    assert finding.severity == Severity.WARNING


def test_product_description_meeting_every_criterion_has_no_finding():
    estate = EstateBuilder().product("P1").build()

    findings, _ = audit(estate, ScriptedAI())

    assert findings == []


def test_product_criteria_cover_the_dummy_reader_standard():
    ai = ScriptedAI(grades={"P1": {"consistent_metadata": "Not met"}})
    estate = EstateBuilder().product("P1").build()

    [finding], _ = audit(estate, ai)

    assert {c["id"] for c in finding.details["criteria"]} == {
        "purpose", "audience", "jargon", "beyond_title", "consistent_metadata",
    }


def port_findings(findings):
    return [f for f in findings if f.asset_type == "Product Port"]


def test_port_description_is_audited_against_the_port_criteria():
    ai = ScriptedAI(grades={"port1": {"granularity": "Not met"}})
    estate = (EstateBuilder().product("P1", owners=["Ann"], status="Development")
              .port("port1", "P1", status="Development").port("port2", "P1").build())

    [finding] = port_findings(audit(estate, ai)[0])

    assert finding.severity == Severity.FAIL
    assert finding.asset_id == "port1"
    assert finding.data_product_id == "P1"
    assert finding.owners == ["Ann"]
    assert {c["id"] for c in finding.details["criteria"]} == {
        "granularity", "scope", "access_refresh", "differs_from_siblings",
    }


def test_sibling_ports_are_shown_to_the_judge():
    ai = ScriptedAI()
    estate = (EstateBuilder().product("P1")
              .port("port1", "P1", name="Daily flights").port("port2", "P1", name="Hourly flights",
                                                                  description="One row per flight hour.")
              .build())

    audit(estate, ai)

    [request] = [r for r in ai.requests if r.subject_id == "port1"]
    assert "Hourly flights" in request.content
    assert "One row per flight hour." in request.content


def test_single_port_product_meets_the_differs_from_siblings_criterion_by_default():
    ai = ScriptedAI(grades={"port1": {"differs_from_siblings": "Not met"}})
    estate = EstateBuilder().product("P1").port("port1", "P1").build()

    assert port_findings(audit(estate, ai)[0]) == []


def test_empty_port_description_fails_without_calling_the_ai():
    ai = ScriptedAI()
    estate = EstateBuilder().product("P1").port("port1", "P1", description="").build()

    [finding] = port_findings(audit(estate, ai)[0])

    assert finding.severity == Severity.FAIL
    assert "port1" not in ai.judged

def test_unchanged_description_reuses_the_cached_verdict():
    estate = EstateBuilder().product("P1").build()
    first = ScriptedAI(grades={"P1": {"purpose": "Not met"}})
    _, earlier = audit(estate, first)

    again = ScriptedAI()
    [finding], _ = audit(estate, again, verdicts=earlier.new_verdicts)

    assert again.judged == []
    assert finding.severity == Severity.FAIL


def test_changed_description_is_judged_again():
    _, earlier = audit(EstateBuilder().product("P1").build(), ScriptedAI())

    again = ScriptedAI()
    audit(EstateBuilder().product("P1", description="A new description.").build(), again,
          verdicts=earlier.new_verdicts)

    assert again.judged == ["P1"]


def test_changed_sibling_port_description_rejudges_the_port():
    def estate(sibling_text):
        return (EstateBuilder().product("P1").port("port1", "P1")
                .port("port2", "P1", description=sibling_text).build())
    _, earlier = audit(estate("Hourly."), ScriptedAI())

    again = ScriptedAI()
    audit(estate("Daily."), again, verdicts=earlier.new_verdicts)

    assert sorted(again.judged) == ["port1", "port2"]


def test_force_reaudit_ignores_the_cache():
    estate = EstateBuilder().product("P1").build()
    _, earlier = audit(estate, ScriptedAI())

    again = ScriptedAI()
    audit(estate, again, verdicts=earlier.new_verdicts, force_reaudit=True)

    assert again.judged == ["P1"]
