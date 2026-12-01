"""A* shortest-path router with admissible Euclidean heuristic and caching."""

from __future__ import annotations

import heapq
import math

from core.schemas import Scenario


class AStarRouter:
    """Computes and caches exact shortest paths on the city road graph via A*."""

    def __init__(self, scenario: Scenario) -> None:
        self._coords: dict[str, tuple[float, float]] = {
            s.id: (s.x, s.y) for s in scenario.stations
        }
        self._adj: dict[str, list[tuple[str, float]]] = {
            s.id: [] for s in scenario.stations
        }
        self._edge_weights: dict[tuple[str, str], float] = {}
        for edge in scenario.edges:
            if edge.source in self._adj and edge.target in self._adj:
                self._adj[edge.source].append((edge.target, edge.distance_km))
                self._adj[edge.target].append((edge.source, edge.distance_km))
                self._edge_weights[(edge.source, edge.target)] = edge.distance_km
                self._edge_weights[(edge.target, edge.source)] = edge.distance_km

        # Sort adjacency lists for deterministic tie-breaking.
        for neighbors in self._adj.values():
            neighbors.sort(key=lambda item: item[0])

        self._cache: dict[tuple[str, str], tuple[list[str], float]] = {}

    def heuristic(self, node_id: str, goal_id: str) -> float:
        """Admissible Euclidean distance heuristic h(n) in kilometers."""
        x1, y1 = self._coords[node_id]
        x2, y2 = self._coords[goal_id]
        return math.hypot(x2 - x1, y2 - y1)

    def station_coords(self, station_id: str) -> tuple[float, float]:
        """Return (x, y) coordinates for a station."""
        return self._coords[station_id]

    def edge_distance(self, u: str, v: str) -> float:
        """Return direct road edge weight between two adjacent stations."""
        return self._edge_weights[(u, v)]

    def shortest_path(self, start: str, goal: str) -> tuple[list[str], float]:
        """Return (node_path, total_distance_km) using A* with f(n) = g(n) + h(n)."""
        if start not in self._coords or goal not in self._coords:
            raise ValueError(f"Unknown station id in A* query: {start!r} -> {goal!r}")

        if start == goal:
            return [start], 0.0

        cached = self._cache.get((start, goal))
        if cached is not None:
            return list(cached[0]), cached[1]

        open_heap: list[tuple[float, float, str]] = [
            (self.heuristic(start, goal), 0.0, start)
        ]
        g_score: dict[str, float] = {start: 0.0}
        came_from: dict[str, str] = {}
        closed: set[str] = set()

        while open_heap:
            _f_val, current_g, current = heapq.heappop(open_heap)
            if current in closed:
                continue
            if current == goal:
                path = self._reconstruct_path(came_from, current)
                self._cache[(start, goal)] = (path, current_g)
                self._cache[(goal, start)] = (list(reversed(path)), current_g)
                return list(path), current_g

            closed.add(current)
            for neighbor, weight in self._adj[current]:
                if neighbor in closed:
                    continue
                tentative_g = current_g + weight
                if tentative_g < g_score.get(neighbor, math.inf):
                    came_from[neighbor] = current
                    g_score[neighbor] = tentative_g
                    f_val = tentative_g + self.heuristic(neighbor, goal)
                    heapq.heappush(open_heap, (f_val, tentative_g, neighbor))

        raise ValueError(f"No path exists between {start!r} and {goal!r}")

    def shortest_distance(self, start: str, goal: str) -> float:
        """Return cached shortest-path road distance in kilometers."""
        if start == goal:
            return 0.0
        cached = self._cache.get((start, goal))
        if cached is not None:
            return cached[1]
        _, dist = self.shortest_path(start, goal)
        return dist

    def precompute_all_pairs(self) -> None:
        """Warm the shortest-path cache for all station pairs."""
        station_ids = sorted(self._coords.keys())
        for i, u in enumerate(station_ids):
            for v in station_ids[i + 1 :]:
                self.shortest_path(u, v)

    @staticmethod
    def _reconstruct_path(came_from: dict[str, str], current: str) -> list[str]:
        path = [current]
        while current in came_from:
            current = came_from[current]
            path.append(current)
        path.reverse()
        return path
