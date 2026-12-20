"""Fastest route between two stations on the line graph."""

from __future__ import annotations

from dataclasses import dataclass

import networkx as nx


class StationNotFound(ValueError):
    pass


@dataclass(frozen=True)
class Leg:
    line: str
    from_station: str
    to_station: str
    ride_s: float
    stops: int  # number of stations travelled, counting the one where the leg ends


@dataclass(frozen=True)
class Route:
    legs: list[Leg]
    ride_s: float
    transfer_penalty_s: float

    @property
    def transfers(self) -> int:
        return max(len(self.legs) - 1, 0)

    @property
    def total_s(self) -> float:
        return self.ride_s + self.transfers * self.transfer_penalty_s


def find_station(graph: nx.Graph, query: str) -> str:
    """Resolve a station id, a station name or an unambiguous part of a name to a station id."""
    hubs = {n: d["name"] for n, d in graph.nodes(data=True) if "name" in d}
    if query in hubs:
        return query

    needle = query.casefold()
    exact = [n for n, name in hubs.items() if name.casefold() == needle]
    if len(exact) == 1:
        return exact[0]

    partial = [n for n, name in hubs.items() if needle in name.casefold()]
    if len(partial) == 1:
        return partial[0]
    if not partial:
        raise StationNotFound(f"no station matches {query!r}")
    names = ", ".join(sorted(hubs[n] for n in partial))
    raise StationNotFound(f"{query!r} matches several stations: {names}")


def shortest_route(graph: nx.Graph, origin: str, destination: str) -> Route:
    """Fastest route between two station ids on a graph from `network.line_graph`."""
    penalty = graph.graph["transfer_penalty_s"]
    path = nx.shortest_path(graph, origin, destination, weight="weight")

    # The path alternates between hubs and runs of platforms; each run is one leg on one line.
    legs: list[Leg] = []
    run: list[tuple[str, str]] = []
    for node in path:
        if graph.nodes[node]["kind"] == "platform":
            run.append(node)
            continue
        if len(run) > 1:
            legs.append(_leg_from_run(graph, run))
        run = []

    return Route(
        legs=legs,
        ride_s=sum(leg.ride_s for leg in legs),
        transfer_penalty_s=penalty,
    )


def _leg_from_run(graph: nx.Graph, run: list[tuple[str, str]]) -> Leg:
    ride_s = sum(graph.edges[a, b]["weight"] for a, b in zip(run, run[1:]))
    return Leg(
        line=run[0][1],
        from_station=run[0][0],
        to_station=run[-1][0],
        ride_s=ride_s,
        stops=len(run) - 1,
    )
