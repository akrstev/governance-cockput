from governance_cockpit.engine import run_governance_checks
from governance_cockpit.model import Severity
from governance_cockpit.settings import Settings
from governance_cockpit.summary import check_counts, product_cell_counts

from builders import EstateBuilder
from fake_ai import ScriptedAI

DISTINCTNESS = "Distinctness Check"


def distinctness(estate, ai, **kwargs):
    result = run_governance_checks(estate, checks=[DISTINCTNESS], ai=ai, **kwargs)
    return [f for f in result.findings if f.check == DISTINCTNESS]


def adsb_and_avionix():
    """ADSB Flights exposes an Avionix tracks port that the Avionix product consumes."""
    return (EstateBuilder()
            .product("adsb", name="ADSB Flights", owners=["Ann"])
            .port("adsb_avionix", "adsb", name="ADSB Avionix Tracks", inputs_to=["avionix"])
            .product("avionix", name="Avionix", owners=["Bob"])
            .build())


def test_port_input_of_a_product_is_a_lookalike_pair_when_not_explained():
    ai = ScriptedAI(distinct={frozenset({"adsb_avionix", "avionix"}): False})

    [finding] = distinctness(adsb_and_avionix(), ai)

    assert finding.severity == Severity.FAIL
    assert {finding.asset_id, finding.related_asset_id} == {"adsb_avionix", "avionix"}
    assert {finding.data_product_id, finding.related_data_product_id} == {"adsb", "avionix"}
    assert set(finding.owners) == {"Ann", "Bob"}


def test_products_sharing_an_input_are_a_lookalike_pair_with_the_input_as_context():
    estate = (EstateBuilder()
              .product("radar").port("radar_tracks", "radar", name="Radar Tracks", inputs_to=["B", "C"])
              .product("B").product("C").build())
    ai = ScriptedAI(distinct={frozenset({"B", "C"}): False})

    [finding] = distinctness(estate, ai)

    assert {finding.asset_id, finding.related_asset_id} == {"B", "C"}
    assert finding.details["shared_inputs"] == ["Radar Tracks"]


def test_explained_pairs_have_no_finding():
    ai = ScriptedAI()

    assert distinctness(adsb_and_avionix(), ai) == []
    assert "adsb_avionix|avionix" in ai.judged or "avionix|adsb_avionix" in ai.judged


def test_a_port_is_never_paired_with_its_own_product_or_its_sibling_ports():
    estate = (EstateBuilder()
              .product("A").port("p1", "A", inputs_to=["B"]).port("p2", "A")
              .product("B").port("q1", "B").build())
    ai = ScriptedAI()

    distinctness(estate, ai)

    pairs = {frozenset(s.split("|")) for s in ai.judged}
    assert frozenset({"p1", "A"}) not in pairs
    assert frozenset({"p1", "p2"}) not in pairs
    assert frozenset({"B", "q1"}) not in pairs
    assert frozenset({"p1", "B"}) in pairs
    assert frozenset({"p1", "q1"}) in pairs


def test_a_lookalike_finding_shows_under_both_products_and_counts_once():
    ai = ScriptedAI(distinct={frozenset({"adsb_avionix", "avionix"}): False})

    findings = distinctness(adsb_and_avionix(), ai)

    assert check_counts(findings, [DISTINCTNESS])[DISTINCTNESS] == {"Fail": 1, "Warning": 0}
    assert product_cell_counts(findings, "adsb", DISTINCTNESS)["Fail"] == 1
    assert product_cell_counts(findings, "avionix", DISTINCTNESS)["Fail"] == 1


def two_unrelated_products():
    return (EstateBuilder()
            .product("flights", name="ADSB Flights").product("tracks", name="Flight Tracks").build())


def test_similar_products_without_lineage_are_a_lookalike_pair():
    ai = ScriptedAI(vectors={"ADSB Flights": [1.0, 0.0], "Flight Tracks": [0.95, 0.31]},
                    distinct={frozenset({"flights", "tracks"}): False})

    [finding] = distinctness(two_unrelated_products(), ai)

    assert {finding.asset_id, finding.related_asset_id} == {"flights", "tracks"}


def test_products_below_the_similarity_threshold_are_not_judged():
    ai = ScriptedAI(vectors={"ADSB Flights": [1.0, 0.0], "Flight Tracks": [0.6, 0.8]})

    distinctness(two_unrelated_products(), ai, settings=Settings(similarity_threshold=0.85))

    assert ai.judged == []


def test_the_similarity_threshold_is_a_setting():
    ai = ScriptedAI(vectors={"ADSB Flights": [1.0, 0.0], "Flight Tracks": [0.6, 0.8]})

    distinctness(two_unrelated_products(), ai, settings=Settings(similarity_threshold=0.5))

    assert ai.judged in (["flights|tracks"], ["tracks|flights"])


def test_similar_port_and_its_own_product_are_not_judged():
    estate = (EstateBuilder().product("adsb", name="ADSB Flights")
              .port("adsb_port", "adsb", name="ADSB Flights Port").build())
    ai = ScriptedAI(vectors={"ADSB Flights": [1.0, 0.0]})

    distinctness(estate, ai)

    assert ai.judged == []


def test_a_pair_found_by_both_lineage_and_embeddings_is_judged_once():
    ai = ScriptedAI(vectors={"Avionix": [1.0, 0.0]})

    distinctness(adsb_and_avionix(), ai)

    pairs = [frozenset(s.split("|")) for s in ai.judged]
    assert pairs.count(frozenset({"adsb_avionix", "avionix"})) == 1


def test_a_lookalike_pair_with_one_unowned_product_shows_unassigned_for_that_side():
    estate = (EstateBuilder()
              .product("adsb", owners=["Ann"]).port("adsb_avionix", "adsb", inputs_to=["avionix"])
              .product("avionix", owners=[]).build())
    ai = ScriptedAI(distinct={frozenset({"adsb_avionix", "avionix"}): False})

    [finding] = distinctness(estate, ai)

    assert set(finding.owners) == {"Ann", "Unassigned"}
