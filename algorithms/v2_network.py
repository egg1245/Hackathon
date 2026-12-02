"""Directed, closure-aware earliest-arrival Dijkstra. Road IDs are retained."""

from __future__ import annotations

from collections import defaultdict
from heapq import heappop, heappush

from algorithms.v2_types import Case, Leg, Road

EPS = 1e-9


class RoadNetwork:
    def __init__(self, case: Case) -> None:
        self.period = case["period"]
        self.deadline = case["deadline_minutes"]
        self.outgoing: dict[str, list[Road]] = defaultdict(list)
        for road in case["edges"]:
            self.outgoing[road["from"]].append(road)
        self.closes: dict[str, float] = {}
        for event in case["events"]:
            for edge_id in event["edge_ids"]:
                minute = event["at_minute"]
                self.closes[edge_id] = min(self.closes.get(edge_id, minute), minute)
        self.last_closure = max(self.closes.values(), default=0.0)
        self.legs: dict[tuple[str, str, float], Leg | None] = {}
        self.static: dict[str, tuple[dict[str, tuple[float, float]], dict[str, Road]]] = {}

    def path(self, start: str, goal: str, departure: float) -> Leg | None:
        if departure > self.deadline + EPS:
            return None
        if start == goal:
            return Leg((), departure, 0.0)
        # After the final permanent closure, reuse one shortest-path tree per
        # source. This matters for Rome's 10k road nodes and repeated tour searches.
        if departure + EPS >= self.last_closure:
            if start not in self.static:
                self.static[start] = self.search(start, 0.0, static=True)
            costs, previous = self.static[start]
            cost = costs.get(goal)
            if cost is None or departure + cost[0] > self.deadline + EPS:
                return None
            return Leg(self.reconstruct(start, goal, previous), departure + cost[0], cost[1])
        key = (start, goal, departure)
        if key not in self.legs:
            costs, previous = self.search(start, departure, goal=goal)
            cost = costs.get(goal)
            self.legs[key] = (Leg(self.reconstruct(start, goal, previous), *cost)
                              if cost is not None else None)
        return self.legs[key]

    def search(
        self, start: str, departure: float, goal: str | None = None, static: bool = False,
    ) -> tuple[dict[str, tuple[float, float]], dict[str, Road]]:
        queue = [(departure, 0.0, start)]
        best = {start: (departure, 0.0)}
        previous: dict[str, Road] = {}
        while queue:
            minute, distance, node = heappop(queue)
            if best[node] != (minute, distance):
                continue
            if node == goal:
                break
            for road in self.outgoing[node]:
                if static and road["id"] in self.closes:
                    continue
                if not static and self.closes.get(road["id"], float("inf")) <= minute + EPS:
                    continue
                arrival = minute + road["travel_minutes"][self.period]
                if arrival > self.deadline + EPS:
                    continue
                target = road["to"]
                cost = (arrival, distance + road["distance_km"])
                if target not in best or cost < best[target]:
                    best[target] = cost
                    previous[target] = road
                    heappush(queue, (*cost, target))
        return best, previous

    @staticmethod
    def reconstruct(start: str, goal: str, previous: dict[str, Road]) -> tuple[str, ...]:
        edges = []
        while goal != start:
            road = previous[goal]
            edges.append(road["id"])
            goal = road["from"]
        return tuple(reversed(edges))
