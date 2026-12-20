import json

from conftest import FEED_DIR
from transit_graph import cli


def build(tmp_path, *extra):
    out = tmp_path / "processed"
    code = cli.main(
        ["build", "--feed", str(FEED_DIR), "--date", "2027-01-06", "--agency", "Test Rail",
         "--min-trips", "1", "--out", str(out), *extra]
    )
    return code, out


def test_build_analyze_route_end_to_end(tmp_path, capsys):
    code, processed = build(tmp_path)
    assert code == 0
    metadata = json.loads((processed / "build.json").read_text())
    assert metadata["stations"] == 7
    assert metadata["lines"] == ["L1", "L2", "L3"]

    results = tmp_path / "results"
    assert cli.main(["analyze", "--network", str(processed), "--out", str(results)]) == 0
    summary = json.loads((results / "summary.json").read_text())
    assert summary == {
        "stations": 7,
        "station_edges": 7,
        "lines": 3,
        "connected_components": 1,
        "articulation_stations": 2,
        "transfer_penalty_s": 300.0,
    }
    for name in ["centrality.csv", "articulation_stations.csv", "closure_impact.csv", "network_betweenness.png"]:
        assert (results / name).stat().st_size > 0

    capsys.readouterr()
    assert cli.main(["route", "Echo", "Alpha", "--network", str(processed)]) == 0
    output = capsys.readouterr().out
    assert "Echo -> Alpha" in output
    assert "1 transfer(s)" in output
    assert "= 12.0 min" in output


def test_build_fails_when_no_trip_runs_on_the_date(tmp_path, capsys):
    out = tmp_path / "processed"
    code = cli.main(["build", "--feed", str(FEED_DIR), "--date", "2026-01-06", "--out", str(out)])
    assert code == 1
    assert "no trips match" in capsys.readouterr().err


def test_route_reports_unknown_station(tmp_path, capsys):
    _, processed = build(tmp_path)
    assert cli.main(["route", "Zulu", "Alpha", "--network", str(processed)]) == 1
    assert "no station matches" in capsys.readouterr().err
