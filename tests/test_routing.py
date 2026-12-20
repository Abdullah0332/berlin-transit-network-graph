import networkx as nx
import pytest

from conftest import PENALTY_S
from transit_graph import network, routing


def test_direct_route_has_no_transfer(lines):
    route = routing.shortest_route(lines, "S_A", "S_D")
    assert [(leg.line, leg.from_station, leg.to_station, leg.stops) for leg in route.legs] == [
        ("L1", "S_A", "S_D", 3)
    ]
    assert route.transfers == 0
    assert route.total_s == 360.0


def test_transfer_adds_the_penalty_once(lines):
    route = routing.shortest_route(lines, "S_E", "S_A")
    assert [(leg.line, leg.from_station, leg.to_station) for leg in route.legs] == [
        ("L2", "S_E", "S_C"),
        ("L1", "S_C", "S_A"),
    ]
    assert route.ride_s == 180.0 + 240.0
    assert route.total_s == 420.0 + PENALTY_S


def test_zero_penalty_makes_transfers_free(net):
    graph = network.line_graph(net, transfer_penalty_s=0.0)
    route = routing.shortest_route(graph, "S_E", "S_A")
    assert route.transfers == 1
    assert route.total_s == 420.0


def test_faster_line_wins_when_two_lines_join_the_same_stations(lines):
    # B to D: L1 takes 240 s, L3 takes 400 s.
    route = routing.shortest_route(lines, "S_B", "S_D")
    assert [leg.line for leg in route.legs] == ["L1"]
    assert route.total_s == 240.0


def test_route_to_the_same_station_is_empty(lines):
    route = routing.shortest_route(lines, "S_A", "S_A")
    assert route.legs == []
    assert route.total_s == 0.0


def test_no_path_raises(net):
    graph = network.line_graph(net)
    graph.remove_node("S_C")
    graph.remove_nodes_from([("S_C", "L1"), ("S_C", "L2")])
    with pytest.raises(nx.NetworkXNoPath):
        routing.shortest_route(graph, "S_E", "S_A")


@pytest.mark.parametrize("query", ["S_C", "Charlie", "charlie", "harl"])
def test_find_station_by_id_name_or_substring(lines, query):
    assert routing.find_station(lines, query) == "S_C"


def test_find_station_rejects_ambiguous_and_unknown_names(lines):
    # "o" appears in Bravo, Echo, Foxtrot and Golf.
    with pytest.raises(routing.StationNotFound, match="several"):
        routing.find_station(lines, "o")
    with pytest.raises(routing.StationNotFound, match="no station"):
        routing.find_station(lines, "Zulu")
