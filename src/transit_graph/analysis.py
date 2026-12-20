"""Centrality and station-closure analysis."""

from __future__ import annotations

import networkx as nx
import numpy as np
import pandas as pd
from scipy.sparse.csgraph import dijkstra


def centrality_table(graph: nx.Graph) -> pd.DataFrame:
    """Per-station centrality on the station graph, sorted by betweenness."""
    betweenness = nx.betweenness_centrality(graph, weight="travel_s", normalized=True)
    rows = []
    for station, data in graph.nodes(data=True):
        times = nx.single_source_dijkstra_path_length(graph, station, weight="travel_s")
        others = [t for target, t in times.items() if target != station]
        lines = {line for _, _, d in graph.edges(station, data=True) for line in d["lines"]}
        rows.append(
            {
                "station_id": station,
                "name": data["name"],
                "degree": graph.degree(station),
                "lines": len(lines),
                "betweenness": betweenness[station],
                "closeness_min": float(np.mean(others)) / 60 if others else float("nan"),
            }
        )
    table = pd.DataFrame(rows)
    return table.sort_values(["betweenness", "station_id"], ascending=[False, True], ignore_index=True)


def articulation_stations(graph: nx.Graph) -> pd.DataFrame:
    """Stations whose removal splits the station graph, with the number of stations each cuts off."""
    rows = []
    for station in nx.articulation_points(graph):
        remaining = graph.subgraph(n for n in graph if n != station)
        components = sorted(nx.connected_components(remaining), key=len, reverse=True)
        rows.append(
            {
                "station_id": station,
                "name": graph.nodes[station]["name"],
                "components": len(components),
                "cut_off": sum(len(c) for c in components[1:]),
            }
        )
    table = pd.DataFrame(rows, columns=["station_id", "name", "components", "cut_off"])
    return table.sort_values(["cut_off", "station_id"], ascending=[False, True], ignore_index=True)


def _hub_to_hub(matrix, hubs: np.ndarray, penalty: float) -> np.ndarray:
    times = dijkstra(matrix, directed=False, indices=hubs)[:, hubs]
    # Boarding and alighting each cost half a penalty in the line graph.
    times = times - penalty
    np.fill_diagonal(times, 0.0)
    return times


def closure_impact(graph: nx.Graph) -> pd.DataFrame:
    """Effect of closing each station, one at a time, on trips between the remaining stations."""
    nodes = list(graph.nodes)
    index = {n: i for i, n in enumerate(nodes)}
    hub_nodes = [n for n in nodes if graph.nodes[n]["kind"] == "hub"]
    hubs = np.array([index[n] for n in hub_nodes])
    penalty = graph.graph["transfer_penalty_s"]
    matrix = nx.to_scipy_sparse_array(graph, nodelist=nodes, weight="weight", format="csr")
    base = _hub_to_hub(matrix, hubs, penalty)

    rows = []
    for position, station in enumerate(hub_nodes):
        removed = [index[station]] + [index[p] for p in graph.neighbors(station)]
        keep = np.ones(len(nodes), dtype=bool)
        keep[removed] = False
        new_index = np.cumsum(keep) - 1
        other_hubs = np.delete(hubs, position)
        after = _hub_to_hub(matrix[keep][:, keep], new_index[other_hubs], penalty)
        before = np.delete(np.delete(base, position, axis=0), position, axis=1)

        upper = np.triu(np.ones_like(before, dtype=bool), k=1)  # each pair once
        was_possible = np.isfinite(before) & upper
        still_possible = was_possible & np.isfinite(after)
        delay = np.where(still_possible, after - before, 0.0)
        delayed = delay > 1e-6

        rows.append(
            {
                "station_id": station,
                "name": graph.nodes[station]["name"],
                "disconnected_pairs": int((was_possible & ~np.isfinite(after)).sum()),
                "delayed_pairs": int(delayed.sum()),
                "mean_delay_min": float(delay[delayed].mean()) / 60 if delayed.any() else 0.0,
                "total_delay_h": float(delay.sum()) / 3600,
            }
        )
    table = pd.DataFrame(rows)
    return table.sort_values(
        ["disconnected_pairs", "total_delay_h", "station_id"],
        ascending=[False, False, True],
        ignore_index=True,
    )
