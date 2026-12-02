"""State and callback contracts for the separate online replanning demonstration."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TypedDict

from algorithms.v2_types import Stop, Traversal, Visit


class Reroute(TypedDict):
    at_minute: float
    truck_id: str
    node_id: str
    station_id: str
    closed_edge_ids: list[str]
    old_edge_ids: list[str]
    new_edge_ids: list[str] | None


@dataclass(frozen=True)
class VanObservation:
    truck_id: str
    node_id: str
    in_transit: Traversal | None
    remaining_edges: tuple[str, ...]
    load: int


@dataclass
class LiveVan:
    id: str
    node: str
    capacity: int
    stops: list[Stop]
    load: int = 0
    index: int = 0
    remaining: list[str] | None = None
    leg_edges: list[str] = field(default_factory=list)
    active: Traversal | None = None
    traversals: list[Traversal] = field(default_factory=list)
    visits: list[Visit] = field(default_factory=list)
    executed: list[Stop] = field(default_factory=list)
    reroutes: list[Reroute] = field(default_factory=list)
    blocked: str | None = None
    distance: float = 0.0
    finished_at: float = 0.0

    @property
    def finished(self) -> bool:
        return self.index == len(self.stops)

    def observation(self) -> VanObservation:
        return VanObservation(self.id, self.node, self.active,
                              tuple(self.remaining or ()), self.load)
