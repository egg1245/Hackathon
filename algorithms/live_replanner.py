"""Event-driven road replanner: no access to the simulator's future event queue."""

from __future__ import annotations

import copy

from algorithms.v2_network import RoadNetwork
from algorithms.v2_types import Case, Closure, Leg
from core.live_types import VanObservation


class LiveReplanner:
    def __init__(self, public_case: Case) -> None:
        if public_case["events"]:
            raise ValueError("An online planner must start without future closure information")
        self.case = copy.deepcopy(public_case)
        self.closed: set[str] = set()
        self.network = RoadNetwork(self.case)
        self.notifications: list[tuple[Closure, tuple[VanObservation, ...]]] = []

    def on_closure(self, event: Closure, fleet: tuple[VanObservation, ...]) -> None:
        """The simulator calls this only when a closure is revealed at current time.

        A van in transit must finish that edge; its remaining route is reconsidered
        at the next junction, against all information revealed by then.
        """
        self.notifications.append((copy.deepcopy(event), fleet))
        self.case["events"].append(copy.deepcopy(event))
        self.closed.update(event["edge_ids"])
        self.network = RoadNetwork(self.case)

    def route(self, node: str, station_node: str, minute: float) -> Leg | None:
        return self.network.path(node, station_node, minute)
