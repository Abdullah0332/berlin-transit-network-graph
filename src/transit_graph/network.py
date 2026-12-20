"""Turn a filtered GTFS feed into station and edge tables, and the tables into graphs."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import networkx as nx
import pandas as pd

from transit_graph.gtfs import Feed

DEFAULT_TRANSFER_PENALTY_S = 300.0


@dataclass(frozen=True)
class Network:
    stations: pd.DataFrame  # station_id, name, lat, lon
    edges: pd.DataFrame  # from_station, to_station, line, travel_s, trips


def build_network(feed: Feed, min_trips: int = 1) -> Network:
    """Aggregate the feed's stop times into stations and line segments."""
    stops = feed.stops.set_index("stop_id")
    # A stop without a parent_station is its own station.
    station_of = stops["parent_station"].fillna(pd.Series(stops.index, index=stops.index))

    st = feed.stop_times.merge(feed.trips[["trip_id", "line"]], on="trip_id")
    st["station_id"] = st["stop_id"].map(station_of)
    st = st.sort_values(["trip_id", "stop_sequence"])

    nxt = st.groupby("trip_id")[["station_id", "departure_s"]].shift(-1)
    hops = pd.DataFrame(
        {
            "a": st["station_id"],
            "b": nxt["station_id"],
            "line": st["line"],
            # Departure to departure, so the dwell time at the next stop is included.
            "travel_s": nxt["departure_s"] - st["departure_s"],
        }
    ).dropna(subset=["b"])
    hops = hops[hops["a"] != hops["b"]]

    # The graphs are undirected: store each pair in one canonical order.
    swap = hops["a"] > hops["b"]
    hops["from_station"] = hops["a"].where(~swap, hops["b"])
    hops["to_station"] = hops["b"].where(~swap, hops["a"])

    edges = (
        hops.groupby(["from_station", "to_station", "line"])["travel_s"]
        .agg(travel_s="median", trips="size")
        .reset_index()
    )
    # Rarely used segments are depot runs and one-off diversions, not regular connections.
    edges = edges[edges["trips"] >= min_trips].reset_index(drop=True)

    used = pd.unique(edges[["from_station", "to_station"]].to_numpy().ravel())
    stations = (
        stops.loc[used, ["stop_name", "stop_lat", "stop_lon"]]
        .rename(columns={"stop_name": "name", "stop_lat": "lat", "stop_lon": "lon"})
        .rename_axis("station_id")
        .reset_index()
        .sort_values("station_id", ignore_index=True)
    )
    return Network(stations=stations, edges=edges)


def save_network(network: Network, directory: str | Path) -> None:
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    network.stations.to_csv(directory / "stations.csv", index=False)
    network.edges.to_csv(directory / "edges.csv", index=False)


def load_network(directory: str | Path) -> Network:
    directory = Path(directory)
    text_columns = {"station_id": str, "from_station": str, "to_station": str, "line": str}
    return Network(
        stations=pd.read_csv(directory / "stations.csv", dtype=text_columns),
        edges=pd.read_csv(directory / "edges.csv", dtype=text_columns),
    )


def station_graph(network: Network) -> nx.Graph:
    """One node per station. Edge weight is the fastest line's median travel time."""
    graph = nx.Graph()
    for row in network.stations.itertuples(index=False):
        graph.add_node(row.station_id, name=row.name, lat=row.lat, lon=row.lon)
    for (a, b), group in network.edges.groupby(["from_station", "to_station"]):
        graph.add_edge(
            a,
            b,
            travel_s=float(group["travel_s"].min()),
            lines=sorted(group["line"]),
            trips=int(group["trips"].sum()),
        )
    return graph


def line_graph(network: Network, transfer_penalty_s: float = DEFAULT_TRANSFER_PENALTY_S) -> nx.Graph:
    """Station graph expanded by line, so that a transfer costs time."""
    graph = nx.Graph()
    for row in network.stations.itertuples(index=False):
        graph.add_node(row.station_id, kind="hub", name=row.name, lat=row.lat, lon=row.lon)
    for row in network.edges.itertuples(index=False):
        for station in (row.from_station, row.to_station):
            platform = (station, row.line)
            graph.add_node(platform, kind="platform")
            # Half a penalty per platform-hub edge, so a line change costs one penalty.
            # A hub-to-hub path then carries one penalty too many; closure_impact subtracts it.
            graph.add_edge(station, platform, weight=transfer_penalty_s / 2)
        graph.add_edge(
            (row.from_station, row.line),
            (row.to_station, row.line),
            weight=float(row.travel_s),
        )
    graph.graph["transfer_penalty_s"] = transfer_penalty_s
    return graph
