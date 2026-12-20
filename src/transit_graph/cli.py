"""Command line entry point: info, build, analyze, route."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

import networkx as nx

from transit_graph import analysis, gtfs, network, routing
from transit_graph.plot import plot_network

DEFAULT_FEED = "data/raw/vbb-gtfs.zip"
DEFAULT_NETWORK_DIR = "data/processed"
DEFAULT_MODES = ["sbahn", "ubahn"]
# Line names are only unique per agency in the VBB feed.
DEFAULT_AGENCIES = ["S-Bahn Berlin", "Berliner Verkehrsbetriebe"]
DEFAULT_MIN_TRIPS = 10


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="transit-graph", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    info = commands.add_parser("info", help="show the date range a feed covers")
    info.add_argument("--feed", default=DEFAULT_FEED)
    info.set_defaults(run=_info)

    build = commands.add_parser("build", help="read a GTFS feed and write stations.csv and edges.csv")
    build.add_argument("--feed", default=DEFAULT_FEED)
    build.add_argument("--date", required=True, type=date.fromisoformat, help="service date, YYYY-MM-DD")
    build.add_argument("--modes", nargs="+", default=DEFAULT_MODES, choices=sorted(gtfs.ROUTE_TYPES))
    build.add_argument(
        "--agency",
        nargs="*",
        default=DEFAULT_AGENCIES,
        help="keep agencies whose name contains one of these strings; pass no value to keep all",
    )
    build.add_argument(
        "--min-trips",
        type=int,
        default=DEFAULT_MIN_TRIPS,
        help="drop line segments used by fewer trips than this on the service date",
    )
    build.add_argument("--out", default=DEFAULT_NETWORK_DIR)
    build.set_defaults(run=_build)

    analyze = commands.add_parser("analyze", help="centrality and closure impact")
    analyze.add_argument("--network", default=DEFAULT_NETWORK_DIR)
    analyze.add_argument("--out", default="results")
    analyze.add_argument("--transfer-penalty", type=float, default=network.DEFAULT_TRANSFER_PENALTY_S, help="seconds")
    analyze.set_defaults(run=_analyze)

    route = commands.add_parser("route", help="fastest route between two stations")
    route.add_argument("origin")
    route.add_argument("destination")
    route.add_argument("--network", default=DEFAULT_NETWORK_DIR)
    route.add_argument("--transfer-penalty", type=float, default=network.DEFAULT_TRANSFER_PENALTY_S, help="seconds")
    route.set_defaults(run=_route)

    args = parser.parse_args(argv)
    return args.run(args)


def _info(args: argparse.Namespace) -> int:
    first, last = gtfs.feed_date_range(args.feed)
    print(f"{args.feed}: calendar covers {first} to {last}")
    return 0


def _build(args: argparse.Namespace) -> int:
    route_types = set().union(*(gtfs.ROUTE_TYPES[mode] for mode in args.modes))
    feed = gtfs.load_feed(args.feed, args.date, route_types, args.agency or None)
    if feed.trips.empty:
        print(f"no trips match on {args.date}; check the date with 'transit-graph info'", file=sys.stderr)
        return 1

    net = network.build_network(feed, args.min_trips)
    network.save_network(net, args.out)
    metadata = {
        "feed": Path(args.feed).name,
        "service_date": args.date.isoformat(),
        "modes": args.modes,
        "agencies": args.agency,
        "min_trips": args.min_trips,
        "trips": len(feed.trips),
        "stop_times": len(feed.stop_times),
        "stations": len(net.stations),
        "lines": sorted(net.edges["line"].unique()),
    }
    (Path(args.out) / "build.json").write_text(json.dumps(metadata, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps(metadata, indent=2, ensure_ascii=False))
    return 0


def _analyze(args: argparse.Namespace) -> int:
    net = network.load_network(args.network)
    stations = network.station_graph(net)
    lines = network.line_graph(net, args.transfer_penalty)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    centrality = analysis.centrality_table(stations)
    articulation = analysis.articulation_stations(stations)
    closure = analysis.closure_impact(lines)
    centrality.to_csv(out / "centrality.csv", index=False, float_format="%.4f")
    articulation.to_csv(out / "articulation_stations.csv", index=False)
    closure.to_csv(out / "closure_impact.csv", index=False, float_format="%.2f")

    summary = {
        "stations": stations.number_of_nodes(),
        "station_edges": stations.number_of_edges(),
        "lines": int(net.edges["line"].nunique()),
        "connected_components": nx.number_connected_components(stations),
        "articulation_stations": len(articulation),
        "transfer_penalty_s": args.transfer_penalty,
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    plot_network(
        stations,
        centrality,
        out / "network_betweenness.png",
        title="Station graph, marker area by betweenness centrality",
    )

    print(json.dumps(summary, indent=2))
    print("\nTop 10 by betweenness")
    print(centrality.head(10).drop(columns="station_id").to_string(index=False, float_format="%.3f"))
    print("\nTop 10 by disconnected trips when closed")
    print(closure.head(10).drop(columns="station_id").to_string(index=False, float_format="%.1f"))
    by_delay = closure.sort_values("total_delay_h", ascending=False)
    print("\nTop 10 by total added travel time when closed")
    print(by_delay.head(10).drop(columns="station_id").to_string(index=False, float_format="%.1f"))
    return 0


def _route(args: argparse.Namespace) -> int:
    net = network.load_network(args.network)
    graph = network.line_graph(net, args.transfer_penalty)
    try:
        origin = routing.find_station(graph, args.origin)
        destination = routing.find_station(graph, args.destination)
        route = routing.shortest_route(graph, origin, destination)
    except routing.StationNotFound as error:
        print(error, file=sys.stderr)
        return 1
    except nx.NetworkXNoPath:
        print("the two stations are not connected in this network", file=sys.stderr)
        return 1

    name = lambda station: graph.nodes[station]["name"]  # noqa: E731
    print(f"{name(origin)} -> {name(destination)}")
    for leg in route.legs:
        print(
            f"  {leg.line:<4} {name(leg.from_station)} -> {name(leg.to_station)}"
            f"  ({leg.stops} stops, {leg.ride_s / 60:.1f} min)"
        )
    print(
        f"ride {route.ride_s / 60:.1f} min + {route.transfers} transfer(s) x "
        f"{route.transfer_penalty_s / 60:.0f} min = {route.total_s / 60:.1f} min"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
