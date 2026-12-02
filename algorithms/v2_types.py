"""Contracts for the supplied fixed-target redistribution format."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, NotRequired, TypedDict

Algorithm = Literal["none", "reference", "greedy", "sa", "aco"]
Road = TypedDict("Road", {
    "id": str, "from": str, "to": str, "distance_km": float,
    "travel_minutes": dict[str, float],
})


class Node(TypedDict):
    id: str
    x_km: float
    y_km: float


class Station(TypedDict):
    id: str
    node_id: str
    available: int
    target: int
    name: NotRequired[str]


class Truck(TypedDict):
    id: str
    start_node_id: str
    capacity: int
    initial_load: int


class Closure(TypedDict):
    at_minute: float
    edge_ids: list[str]


class Case(TypedDict):
    version: int
    id: str
    difficulty: str
    period: str
    day_type: str
    synthetic: bool
    distance_model: str
    deadline_minutes: float
    nodes: list[Node]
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


class Traversal(TypedDict):
    edge_id: str
    depart_minute: float
    arrive_minute: float


class Visit(TypedDict):
    station_id: str
    at_minute: float
    pickup: int
    drop: int
    load_after: int
    edges_traversed: int


class EvaluatedRoute(TypedDict):
    truck_id: str
    edge_ids: list[str]
    traversals: list[Traversal]
    visits: list[Visit]
    minutes: float
    distance_km: float
    load: int
    unserved_stops: list[str]


class Evaluation(TypedDict):
    complete: bool
    unmet_target: int
    distance_km: float
    makespan_minutes: float
    vehicle_minutes: float
    target_coverage: float
    final_stock: dict[str, int]
    routes: list[EvaluatedRoute]


@dataclass(frozen=True)
class Leg:
    edges: tuple[str, ...]
    arrival: float
    distance: float


@dataclass(frozen=True)
class Plan:
    solution: Solution
    distance: float
    makespan: float

    @property
    def score(self) -> tuple[float, float]:
        return self.distance, self.makespan
