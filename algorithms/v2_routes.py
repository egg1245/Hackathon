"""Plan explicit routes for the period-based v2 redistribution benchmarks."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from heapq import heappop, heappush
from random import Random
from typing import TypedDict

EPS = 1e-9


Road = TypedDict(
    "Road",
    {"id": str, "from": str, "to": str, "distance_km": float, "travel_minutes": dict[str, float]},
)


class Station(TypedDict):
    id: str
    node_id: str
    available: int
    target: int


class Truck(TypedDict):
    id: str
    start_node_id: str
    capacity: int


class Closure(TypedDict):
    at_minute: float
    edge_ids: list[str]


class Case(TypedDict):
    id: str
    period: str
    deadline_minutes: float
    edges: list[Road]
    stations: list[Station]
    trucks: list[Truck]
    events: list[Closure]


class Stop(TypedDict):
    station_id: str
    pickup: int
    drop: int
    edge_ids: list[str]


class Route(TypedDict):
    truck_id: str
    stops: list[Stop]


class Solution(TypedDict):
    routes: list[Route]


@dataclass(frozen=True)
class Leg:
    edges: tuple[str, ...]
    arrival: float
    distance: float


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
        self._legs: dict[tuple[str, str, float], Leg | None] = {}

    def path(self, start: str, goal: str, departure: float) -> Leg | None:
        key = (start, goal, departure)
        if key not in self._legs:
            self._legs[key] = self._find_path(start, goal, departure)
        return self._legs[key]

    def _find_path(self, start: str, goal: str, departure: float) -> Leg | None:
        queue = [(departure, 0.0, start)]
        best = {start: (departure, 0.0)}
        previous: dict[str, Road] = {}
        while queue:
            minute, distance, node = heappop(queue)
            if best[node] != (minute, distance):
                continue
            if node == goal:
                edges = []
                while node != start:
                    road = previous[node]
                    edges.append(road["id"])
                    node = road["from"]
                return Leg(tuple(reversed(edges)), minute, distance)
            for road in self.outgoing[node]:
                if self.closes.get(road["id"], float("inf")) <= minute + EPS:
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
        return None


@dataclass
class Van:
    id: str
    node: str
    capacity: int
    minute: float
    stops: list[Stop]


@dataclass(frozen=True)
class Transfer:
    van: Van
    source: str
    amount: int
    approach: Leg
    delivery: Leg

    @property
    def distance(self) -> float:
        return self.approach.distance + self.delivery.distance


def _candidates(
    network: RoadNetwork,
    vans: list[Van],
    nodes: dict[str, str],
    balance: dict[str, int],
    destination: str,
) -> list[Transfer]:
    candidates = []
    for source, stock in balance.items():
        if stock <= 0:
            continue
        for van in vans:
            approach = network.path(van.node, nodes[source], van.minute)
            if approach is None:
                continue
            delivery = network.path(nodes[source], nodes[destination], approach.arrival)
            if delivery is not None:
                amount = min(stock, -balance[destination], van.capacity)
                candidates.append(Transfer(van, source, amount, approach, delivery))
    return candidates


def solve_case(case: Case, seed: int) -> Solution:
    """Compare complete greedy plans by distance, then latest van arrival."""
    network = RoadNetwork(case)
    nodes = {station["id"]: station["node_id"] for station in case["stations"]}
    initial = {s["id"]: s["available"] - s["target"] for s in case["stations"]}
    destinations = sorted(
        (sid for sid in initial if initial[sid] < 0), key=lambda s: (initial[s], s)
    )
    truck_ids = sorted(truck["id"] for truck in case["trucks"])
    Random(seed).shuffle(truck_ids)
    truck_rank = {truck_id: rank for rank, truck_id in enumerate(truck_ids)}
    best: tuple[tuple[float, float], Solution] | None = None
    for distance_first in (True, False):
        balance = initial.copy()
        vans = [
            Van(truck["id"], truck["start_node_id"], truck["capacity"], 0.0, [])
            for truck in sorted(case["trucks"], key=lambda item: item["id"])
        ]
        total_distance = 0.0
        for destination in destinations:
            while balance[destination] < 0:
                candidates = _candidates(network, vans, nodes, balance, destination)
                if not candidates:
                    break

                def priority(
                    transfer: Transfer, distance_first: bool = distance_first
                ) -> tuple[float, float, int, str]:
                    cost = transfer.distance / transfer.amount
                    arrival = transfer.delivery.arrival
                    first, second = (cost, arrival) if distance_first else (arrival, cost)
                    return first, second, truck_rank[transfer.van.id], transfer.source

                trip = min(candidates, key=priority)
                trip.van.stops.extend([
                    {"station_id": trip.source, "pickup": trip.amount,
                     "drop": 0, "edge_ids": list(trip.approach.edges)},
                    {"station_id": destination, "pickup": 0,
                     "drop": trip.amount, "edge_ids": list(trip.delivery.edges)},
                ])
                balance[trip.source] -= trip.amount
                balance[destination] += trip.amount
                trip.van.node = nodes[destination]
                trip.van.minute = trip.delivery.arrival
                total_distance += trip.distance
        if any(balance.values()):
            continue
        score = (total_distance, max((van.minute for van in vans), default=0.0))
        solution: Solution = {"routes": [
            {"truck_id": van.id, "stops": van.stops} for van in vans if van.stops
        ]}
        if best is None or score < best[0]:
            best = (score, solution)
    if best is None:
        raise ValueError(f"{case['id']}: unable to finish all transfers within the deadline")
    return best[1]
