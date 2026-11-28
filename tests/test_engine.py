"""Tests taken from the QA and test plan in the README (section 9)."""
from vi_engine.data import FareEdge, load_clusters, load_fare_edges, load_mct, load_visa_rules, load_zones
from vi_engine.graph import FareGraph, Route
from vi_engine.rank import rank
from vi_engine.validate import validate
from vi_engine.zones import candidate_transit_zones, zone_of

GRAPH = FareGraph(load_fare_edges())
ZONES = load_zones()
MCT = load_mct()
VISA = load_visa_rules()
CLUSTERS = load_clusters()


def test_42_zones_loaded():
    assert len(ZONES) == 42


def test_cheapest_auh_lhr_is_240_via_ist_bud():
    r = GRAPH.cheapest("AUH", "LHR")
    assert r.total == 240
    assert r.airports == ["AUH", "IST", "BUD", "LHR"]


def test_k_cheapest_returns_direct_as_fallback():
    routes = GRAPH.k_cheapest("AUH", "LHR", k=3)
    assert [r.total for r in routes] == [240, 295]


def test_cheapest_gcc_to_london_stn_is_208():
    r = GRAPH.cheapest("SHJ", "STN")
    assert (r.total, r.airports) == (208, ["SHJ", "IST", "BGY", "STN"])


def test_shj_cdg_rank_1_and_rank_2():
    a, b = GRAPH.k_cheapest("SHJ", "CDG", k=2)
    assert (a.total, a.airports) == (215, ["SHJ", "IST", "BGY", "CDG"])
    assert (b.total, b.airports) == (222, ["SHJ", "IST", "BUD", "CDG"])


def test_hop_limit_respected():
    assert GRAPH.cheapest("AUH", "LHR", max_legs=1).total == 295


def test_pruning_gcc_to_europe_expands_at_most_9_zones():
    picks = candidate_transit_zones("AUH", "LHR", ZONES)
    assert 0 < len(picks) <= 9
    names = {z.name for z in picks}
    assert {"Turkey", "E. Europe", "Italy"} <= names
    assert "London metro" not in names and "Gulf" not in names


def test_zone_lookup():
    assert zone_of("SAW", ZONES).name == "Turkey"


def _route(*legs):
    return Route(tuple(FareEdge(o, d, al, f) for o, d, al, f in legs))


IST_TRIP = _route(("AUH", "IST", "G9", 95), ("IST", "BUD", "PC", 65))


def test_mct_89_minutes_at_ist_rejected_90_passes():
    assert validate(IST_TRIP, [89], "XA", MCT, VISA).status == "REJECT"
    assert validate(IST_TRIP, [90], "XA", MCT, VISA).status == "OK"


def test_cross_airport_ist_saw_needs_240():
    trip = _route(("AUH", "IST", "G9", 95), ("SAW", "BUD", "PC", 65))
    assert validate(trip, [200], "XA", MCT, VISA, CLUSTERS, arrival_airports=["IST"]).status == "REJECT"
    assert validate(trip, [240], "XA", MCT, VISA, CLUSTERS, arrival_airports=["IST"]).ok


def test_visa_block_removes_and_warn_keeps_with_notice():
    trip = _route(("AUH", "IST", "G9", 95), ("IST", "BUD", "PC", 65), ("BUD", "LHR", "W6", 80))
    blocked = validate(trip, [120, 120], "XC", MCT, VISA)
    assert blocked.status == "REJECT" and "visa" in blocked.reasons[0]
    warned = validate(IST_TRIP, [120], "XB", MCT, VISA)
    assert warned.status == "WARN" and any("visa" in r for r in warned.reasons)


def test_missing_mct_is_flagged_not_guessed():
    v = validate(_route(("SHJ", "IST", "G9", 85), ("IST", "BGY", "PC", 78), ("BGY", "STN", "FR", 45)), [120, 120], "XA", MCT, VISA)
    assert v.status == "WARN" and any("no MCT data for BGY" in r for r in v.reasons)


def test_ranking_by_price_and_saving_label():
    routes = GRAPH.k_cheapest("AUH", "LHR", k=2)
    verdicts = [validate(r, [120] * (r.tickets - 1), "XA", MCT, VISA) for r in routes]
    results = rank(list(zip(routes, verdicts)), direct_fare=295)
    assert results[0].route.total == 240
    assert "VI saves $55" in results[0].label


def test_cli_prints_ranked_and_rejected_routes(capsys):
    from vi_engine.__main__ import main
    main(["AUH", "LHR", "--passport", "XC"])
    out = capsys.readouterr().out
    assert "[REJECTED] transit visa required at BUD" in out
    assert "1. $295  AUH -> LHR" in out
