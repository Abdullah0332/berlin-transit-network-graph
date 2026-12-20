import pytest

from transit_graph import analysis


def test_centrality_ranks_the_interchange_first(stations):
    table = analysis.centrality_table(stations)
    assert table.loc[0, "station_id"] == "S_C"
    row = table.set_index("station_id")
    assert row.at["S_C", "degree"] == 4
    assert row.at["S_C", "lines"] == 2
    assert row.at["S_B", "lines"] == 2
    # End stations lie on no shortest path between other stations.
    assert row.at["S_A", "betweenness"] == 0.0
    assert row.at["S_E", "betweenness"] == 0.0


def test_closeness_is_mean_travel_time_in_minutes(stations):
    row = analysis.centrality_table(stations).set_index("station_id")
    # From C: B 120, D 120, A 240, E 180, F 180, G 320 seconds.
    assert row.at["S_C", "closeness_min"] == pytest.approx((120 + 120 + 240 + 180 + 180 + 320) / 6 / 60)


def test_articulation_stations(stations):
    table = analysis.articulation_stations(stations).set_index("station_id")
    assert set(table.index) == {"S_B", "S_C"}
    # Without C, E and F are each on their own; without B, only A is.
    assert table.at["S_C", "components"] == 3
    assert table.at["S_C", "cut_off"] == 2
    assert table.at["S_B", "cut_off"] == 1


def test_closure_of_the_interchange(lines):
    row = analysis.closure_impact(lines).set_index("station_id").loc["S_C"]
    # E loses its 5 partners, F its other 4.
    assert row["disconnected_pairs"] == 9
    # A-D: 360 s on L1 becomes 120 + 300 transfer + 400 on L3 = 820 s.
    # B-D: 240 s on L1 becomes 400 s on L3.
    assert row["delayed_pairs"] == 2
    assert row["total_delay_h"] == pytest.approx((460 + 160) / 3600)
    assert row["mean_delay_min"] == pytest.approx((460 + 160) / 2 / 60)


def test_closure_of_other_stations(lines):
    table = analysis.closure_impact(lines).set_index("station_id")
    # Closing B cuts off A from the 5 other stations and delays nobody.
    assert table.at["S_B", "disconnected_pairs"] == 5
    assert table.at["S_B", "delayed_pairs"] == 0
    for station in ["S_A", "S_E", "S_F"]:
        assert table.at[station, "disconnected_pairs"] == 0
        assert table.at[station, "delayed_pairs"] == 0


def test_closure_table_is_sorted_by_disconnected_pairs(lines):
    table = analysis.closure_impact(lines)
    assert table.loc[0, "station_id"] == "S_C"
    assert table["disconnected_pairs"].is_monotonic_decreasing
