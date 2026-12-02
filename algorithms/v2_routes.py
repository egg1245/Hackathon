"""Feasible pickup/delivery construction for fixed-target v2 redistribution."""

from __future__ import annotations

from dataclasses import dataclass
from random import Random

from algorithms.v2_network import RoadNetwork
from algorithms.v2_types import Case, Leg, Plan, Solution, Stop

__all__ = ["Case", "RoadNetwork", "Solution", "build_plan", "destinations", "solve_case"]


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


def destinations(case: Case) -> list[str]:
    return [s["id"] for s in sorted(case["stations"],
                                   key=lambda s: (s["available"] - s["target"], s["id"]))
            if s["available"] < s["target"]]


def candidates(
    network: RoadNetwork, vans: list[Van], nodes: dict[str, str],
    balance: dict[str, int], destination: str,
) -> list[Transfer]:
    choices = []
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
                choices.append(Transfer(van, source, amount, approach, delivery))
    return choices


def build_plan(
    case: Case, network: RoadNetwork, order: list[str], distance_first: bool, seed: int,
) -> Plan | None:
    """Reserve original surplus only; every transfer starts and ends with an empty van.

    Surplus stations never rely on future deliveries. Reserving amounts therefore
    remains safe when the evaluator executes the vans in chronological order.
    """
    nodes = {station["id"]: station["node_id"] for station in case["stations"]}
    balance = {s["id"]: s["available"] - s["target"] for s in case["stations"]}
    truck_ids = sorted(truck["id"] for truck in case["trucks"])
    Random(seed).shuffle(truck_ids)
    ranks = {truck_id: rank for rank, truck_id in enumerate(truck_ids)}
    vans = [Van(t["id"], t["start_node_id"], t["capacity"], 0.0, [])
            for t in sorted(case["trucks"], key=lambda item: item["id"])]
    total_distance = 0.0
    for destination in order:
        while balance[destination] < 0:
            choices = candidates(network, vans, nodes, balance, destination)
            if not choices:
                return None

            def priority(transfer: Transfer) -> tuple[float, float, int, str]:
                cost = transfer.distance / transfer.amount
                arrival = transfer.delivery.arrival
                first, second = (cost, arrival) if distance_first else (arrival, cost)
                return first, second, ranks[transfer.van.id], transfer.source

            trip = min(choices, key=priority)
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
        return None
    solution: Solution = {"routes": [
        {"truck_id": van.id, "stops": van.stops} for van in vans if van.stops
    ]}
    return Plan(solution, total_distance, max((van.minute for van in vans), default=0.0))


def baseline(case: Case, network: RoadNetwork, seed: int) -> Plan:
    """Best complete plan from distance-first and earliest-delivery greedy policies."""
    plans = [plan for mode in (True, False)
             if (plan := build_plan(case, network, destinations(case), mode, seed)) is not None]
    if not plans:
        raise ValueError(f"{case['id']}: unable to finish all transfers within the deadline")
    return min(plans, key=lambda plan: plan.score)


def solve_case(case: Case, seed: int) -> Solution:
    return baseline(case, RoadNetwork(case), seed).solution
