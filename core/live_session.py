"""Incremental online simulation with hidden future events and live closure injection."""

from __future__ import annotations

import copy
import math
from collections.abc import Callable
from heapq import heappop, heappush

from algorithms.live_replanner import LiveReplanner
from algorithms.v2_types import Algorithm, Case, Closure, Solution
from benchmarks.v2.evaluator import load_official
from benchmarks.v2.service import run_solver
from core.live_dispatch import dispatch
from core.live_types import LiveVan

InitialPlanner = Callable[[Case, Algorithm, int, int], Solution]


def initial_plan(case: Case, algorithm: Algorithm, seed: int, iterations: int) -> Solution:
    return run_solver(case, algorithm, seed, iterations)["solution"]


class LiveSession:
    def __init__(
        self, case: Case, algorithm: Algorithm, seed: int, iterations: int = 80,
        plan: InitialPlanner = initial_plan,
    ) -> None:
        load_official().validate_case(case)
        self.original = copy.deepcopy(case)
        public = copy.deepcopy(case)
        public["events"] = []
        self.initial_solution = plan(copy.deepcopy(public), algorithm, seed, iterations)
        self.planner = LiveReplanner(public)
        self.roads = {edge["id"]: edge for edge in case["edges"]}
        self.stations = {station["id"]: station for station in case["stations"]}
        self.stocks = {s["id"]: s["available"] for s in case["stations"]}
        plans = {route["truck_id"]: route["stops"] for route in self.initial_solution["routes"]}
        self.vans = [LiveVan(t["id"], t["start_node_id"], t["capacity"],
                             copy.deepcopy(plans.get(t["id"], [])))
                     for t in sorted(case["trucks"], key=lambda truck: truck["id"])]
        self.minute = 0.0
        self.revision = 0
        self.revealed: list[Closure] = []
        self.pending: list[tuple[float, int, Closure]] = []
        self.sequence = 0
        for event in case["events"]:
            self.enqueue(copy.deepcopy(event))
        for van in self.vans:
            self.dispatch(van)
        self.verify()

    def enqueue(self, event: Closure) -> None:
        self.sequence += 1
        heappush(self.pending, (event["at_minute"], self.sequence, event))

    @property
    def terminal(self) -> bool:
        return all(v.finished or v.blocked for v in self.vans)

    @property
    def complete(self) -> bool:
        return (all(v.finished and v.load == 0 for v in self.vans)
                and all(self.stocks[sid] >= st["target"] for sid, st in self.stations.items()))

    def dispatch(self, van: LiveVan) -> None:
        dispatch(van, self.minute, self.stocks, self.stations, self.roads,
                 self.original["period"], self.planner)

    def reveal(self, event: Closure) -> None:
        self.revealed.append(copy.deepcopy(event))
        self.planner.on_closure(event, tuple(v.observation() for v in self.vans))

    def advance(self, until: float) -> None:
        if not math.isfinite(until) or until < self.minute:
            raise ValueError("Live time must advance monotonically")
        until = min(until, self.original["deadline_minutes"])
        while not self.terminal:
            arrivals = [v.active["arrive_minute"] for v in self.vans if v.active]
            next_time = min([self.pending[0][0] if self.pending else math.inf,
                             *arrivals], default=math.inf)
            if next_time > until + 1e-9:
                self.minute = until
                break
            self.minute = next_time
            # Reveal closures before arrivals or any new edge entry at this time.
            while self.pending and self.pending[0][0] <= self.minute + 1e-9:
                self.reveal(heappop(self.pending)[2])
            for van in self.vans:
                if van.active and van.active["arrive_minute"] <= self.minute + 1e-9:
                    edge = self.roads[van.active["edge_id"]]
                    van.traversals.append(van.active)
                    van.leg_edges.append(edge["id"])
                    van.distance += edge["distance_km"]
                    van.node = edge["to"]
                    van.active = None
                if van.active is None:
                    self.dispatch(van)
            self.verify()
        self.revision += 1

    def close_roads(self, edge_ids: list[str]) -> None:
        if self.terminal or self.minute <= 0 or self.minute >= self.original["deadline_minutes"]:
            raise ValueError("Inject closures after time 0 and before the session finishes")
        if not edge_ids or len(edge_ids) != len(set(edge_ids)):
            raise ValueError("Choose one or more distinct road IDs")
        if any(edge_id not in self.roads for edge_id in edge_ids):
            raise ValueError("Unknown road ID")
        new_ids = [edge_id for edge_id in edge_ids if edge_id not in self.planner.closed]
        if not new_ids:
            raise ValueError("Those roads are already closed")
        # A click occurs after all actions at the displayed instant. Give it a
        # distinct timestamp (larger than evaluator EPS), rather than retroactively
        # invalidating an edge a van has just entered at exactly self.minute.
        at = self.minute + 1e-6
        if at >= self.original["deadline_minutes"]:
            raise ValueError("Too close to the deadline to inject another closure")
        event: Closure = {"at_minute": at, "edge_ids": new_ids}
        self.original["events"].append(copy.deepcopy(event))
        self.enqueue(event)
        self.advance(at)

    def solution(self) -> Solution:
        if not self.complete:
            raise ValueError("A final solution is available only after live completion")
        return {"routes": [{"truck_id": van.id, "stops": copy.deepcopy(van.executed)}
                           for van in self.vans if van.executed]}

    def verify(self) -> None:
        expected = sum(s["available"] for s in self.original["stations"])
        if sum(self.stocks.values()) + sum(v.load for v in self.vans) != expected:
            raise AssertionError("Live scooter conservation violated")
        if any(stock < 0 for stock in self.stocks.values()):
            raise AssertionError("Negative live station stock")
        if any(not 0 <= v.load <= v.capacity for v in self.vans):
            raise AssertionError("Live van capacity violated")
