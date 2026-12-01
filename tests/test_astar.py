"""Verification tests for A* pathfinding against NetworkX shortest paths."""

from __future__ import annotations

import math

import networkx as nx
import pytest

from algorithms.astar import AStarRouter
from benchmarks.loader import load_scenario


@pytest.mark.parametrize("scenario_name", ["easy", "medium"])
def test_astar_matches_networkx_all_pairs(scenario_name: str) -> None:
    """A* shortest-path distances must match networkx.shortest_path_length."""
    scenario = load_scenario(scenario_name)
    router = AStarRouter(scenario)

    graph = nx.Graph()
    for st in scenario.stations:
        graph.add_node(st.id)
    for edge in scenario.edges:
        graph.add_edge(edge.source, edge.target, weight=edge.distance_km)

    station_ids = [s.id for s in scenario.stations]
    for u in station_ids:
        for v in station_ids:
            path, astar_dist = router.shortest_path(u, v)
            nx_dist = float(nx.shortest_path_length(graph, source=u, target=v, weight="weight"))
            assert math.isclose(astar_dist, nx_dist, rel_tol=1e-9, abs_tol=1e-9)
            assert path[0] == u
            assert path[-1] == v
            # Heuristic must be admissible: h(u, v) <= true shortest-path distance.
            assert router.heuristic(u, v) <= nx_dist + 1e-9


def test_astar_unknown_station_raises() -> None:
    """Querying an unknown station ID must raise ValueError."""
    scenario = load_scenario("easy")
    router = AStarRouter(scenario)
    with pytest.raises(ValueError, match="Unknown station"):
        router.shortest_path("S01", "NON_EXISTENT")
