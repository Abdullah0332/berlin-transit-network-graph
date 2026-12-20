"""Static map of the station graph."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # no display needed; the CLI only writes files
import matplotlib.pyplot as plt
import networkx as nx
import numpy as np
import pandas as pd

INK = "#191919"
SECONDARY_INK = "#666666"
EDGE_COLOR = "#b5b5b5"
NODE_COLOR = "#257de0"
LEGEND_BETWEENNESS = (0.05, 0.1, 0.2)


def _marker_area(betweenness: np.ndarray | float) -> np.ndarray | float:
    return 10 + 900 * betweenness


def plot_network(graph: nx.Graph, centrality: pd.DataFrame, path: str | Path, title: str, label_top: int = 10) -> None:
    """Draw stations at their coordinates, sized by betweenness, with the top `label_top` named in a key."""
    lon = nx.get_node_attributes(graph, "lon")
    lat = nx.get_node_attributes(graph, "lat")
    table = centrality.set_index("station_id")

    fig, ax = plt.subplots(figsize=(11, 9), dpi=150)
    for a, b in graph.edges:
        ax.plot([lon[a], lon[b]], [lat[a], lat[b]], color=EDGE_COLOR, linewidth=0.8, zorder=1)

    stations = list(graph.nodes)
    betweenness = table.loc[stations, "betweenness"].to_numpy()
    ax.scatter(
        [lon[s] for s in stations],
        [lat[s] for s in stations],
        s=_marker_area(betweenness),
        color=NODE_COLOR,
        edgecolor="white",
        linewidth=0.8,
        zorder=2,
    )

    # Central stations sit close together, so the map shows rank numbers and the key holds the names.
    key_lines = []
    for rank, station in enumerate(table.index[:label_top], start=1):
        ax.annotate(
            str(rank),
            (lon[station], lat[station]),
            xytext=(6, 6),
            textcoords="offset points",
            fontsize=9,
            fontweight="bold",
            color=INK,
            zorder=3,
        )
        name = table.at[station, "name"].replace(" (Berlin)", "")
        key_lines.append(f"{rank:>2}  {name}  ({table.at[station, 'betweenness']:.2f})")
    ax.text(
        0.99,
        0.99,
        "Highest betweenness\n" + "\n".join(key_lines),
        transform=ax.transAxes,
        ha="right",
        va="top",
        multialignment="left",
        fontsize=8,
        linespacing=1.5,
        color=INK,
    )

    handles = [
        ax.scatter([], [], s=_marker_area(b), color=NODE_COLOR, edgecolor="white", label=f"{b:.2f}")
        for b in LEGEND_BETWEENNESS
    ]
    ax.legend(
        handles=handles,
        title="Betweenness",
        loc="lower left",
        frameon=False,
        labelspacing=1.4,
        borderpad=1.0,
        labelcolor=SECONDARY_INK,
    )

    # A degree of longitude is shorter than one of latitude here; this ratio keeps distances undistorted.
    ax.set_aspect(1 / np.cos(np.radians(np.mean(list(lat.values())))))
    ax.set_title(title, loc="left", color=INK, fontsize=12)
    ax.set_axis_off()
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
