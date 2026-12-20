import networkx as nx

from conftest import PENALTY_S
from transit_graph import network

EXPECTED_EDGES = {
    ("S_A", "S_B"): 120.0,
    ("S_B", "S_C"): 120.0,
    ("S_C", "S_D"): 120.0,
    ("S_C", "S_E"): 180.0,
    ("S_C", "S_F"): 180.0,
    ("G", "S_B"): 200.0,
    ("G", "S_D"): 200.0,
}


def test_platforms_collapse_into_parent_stations(net):
    # G has no parent station and is its own station.
    assert sorted(net.stations["station_id"]) == ["G", "S_A", "S_B", "S_C", "S_D", "S_E", "S_F"]
    assert net.stations.set_index("station_id").at["S_C", "name"] == "Charlie"


def test_edges_have_median_travel_time_and_trip_counts(net):
    edges = {(r.from_station, r.to_station): r for r in net.edges.itertuples()}
    assert {pair: row.travel_s for pair, row in edges.items()} == EXPECTED_EDGES
    # L1 and L2 run once per direction, L3 runs once.
    assert edges[("S_A", "S_B")].trips == 2
    assert edges[("G", "S_B")].trips == 1
    assert edges[("S_C", "S_E")].line == "L2"


def test_travel_time_is_correct_across_midnight(net):
    # T4 runs 23:57 -> 24:00 -> 24:03.
    l2 = net.edges[net.edges["line"] == "L2"]
    assert set(l2["travel_s"]) == {180.0}


def test_min_trips_drops_rare_segments(feed):
    net = network.build_network(feed, min_trips=2)
    assert set(net.edges["line"]) == {"L1", "L2"}
    assert "G" not in set(net.stations["station_id"])


def test_network_survives_a_save_and_load_round_trip(net, tmp_path):
    network.save_network(net, tmp_path)
    loaded = network.load_network(tmp_path)
    assert loaded.stations.equals(net.stations)
    assert loaded.edges.equals(net.edges)


def test_station_graph(stations):
    assert stations.number_of_nodes() == 7
    assert {tuple(sorted(e)) for e in stations.edges} == set(EXPECTED_EDGES)
    assert stations.edges["S_A", "S_B"]["lines"] == ["L1"]
    assert nx.is_connected(stations)


def test_line_graph_has_one_platform_per_station_and_line(lines):
    platforms = {n for n, d in lines.nodes(data=True) if d["kind"] == "platform"}
    # L1 stops at 4 stations, L2 at 3, L3 at 3.
    assert len(platforms) == 10
    assert ("S_C", "L1") in platforms and ("S_C", "L2") in platforms
    assert lines.edges["S_C", ("S_C", "L1")]["weight"] == PENALTY_S / 2
    assert lines.edges[("S_B", "L1"), ("S_C", "L1")]["weight"] == 120.0
    assert not lines.has_edge(("S_C", "L1"), ("S_C", "L2"))
