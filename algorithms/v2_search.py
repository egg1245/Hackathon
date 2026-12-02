"""SA and ACO search over destination order with the same feasible tour decoder."""

from __future__ import annotations

import math
from dataclasses import dataclass
from random import Random

from algorithms.v2_network import RoadNetwork
from algorithms.v2_routes import baseline, build_plan, destinations
from algorithms.v2_types import Algorithm, Case, Plan


@dataclass(frozen=True)
class TracePoint:
    iteration: int
    best_distance_km: float
    current_distance_km: float


def anneal(
    case: Case, network: RoadNetwork, initial: Plan, seed: int, iterations: int,
) -> tuple[Plan, list[TracePoint]]:
    random = Random(seed)
    order, mode = destinations(case), True
    current = build_plan(case, network, order, mode, seed)
    if current is None:
        mode = False
        current = build_plan(case, network, order, mode, seed)
    assert current is not None
    best = initial
    trace = [TracePoint(0, best.distance, current.distance)]
    temperature = max(0.1, initial.distance * 0.08)
    for iteration in range(1, iterations + 1):
        proposed, next_mode = order.copy(), mode
        if len(order) >= 2 and random.random() < 0.85:
            i, j = sorted(random.sample(range(len(order)), 2))
            if random.random() < 0.5:
                proposed[i], proposed[j] = proposed[j], proposed[i]
            else:
                proposed[i:j + 1] = reversed(proposed[i:j + 1])
        else:
            next_mode = not mode
        candidate = build_plan(case, network, proposed, next_mode, seed)
        if candidate is not None:
            delta = candidate.distance - current.distance
            if delta <= 0 or random.random() < math.exp(-delta / max(temperature, 1e-9)):
                current, order, mode = candidate, proposed, next_mode
            if candidate.score < best.score:
                best = candidate
        temperature *= 0.95
        trace.append(TracePoint(iteration, best.distance, current.distance))
    return best, trace


def colony(
    case: Case, network: RoadNetwork, initial: Plan, seed: int, iterations: int,
) -> tuple[Plan, list[TracePoint]]:
    random, order = Random(seed), destinations(case)
    n = len(order)
    if n < 2:
        return initial, [TracePoint(0, initial.distance, initial.distance)]
    nodes = {s["id"]: s["node_id"] for s in case["stations"]}
    shortage = {s["id"]: s["target"] - s["available"] for s in case["stations"]}
    pheromone = [[1.0] * n for _ in range(n + 1)]
    best, trace = initial, [TracePoint(0, initial.distance, initial.distance)]
    rounds = max(1, iterations // 8)
    for iteration in range(1, rounds + 1):
        tours: list[tuple[list[int], Plan]] = []
        for ant in range(8):
            remaining, tour, previous = list(range(n)), [], n
            while remaining:
                weights = []
                for index in remaining:
                    leg = (network.path(nodes[order[previous]], nodes[order[index]],
                                        network.last_closure) if previous < n else None)
                    distance = leg.distance if leg is not None else 0.0
                    eta = (shortage[order[index]] + 1) / (distance + 1)
                    weights.append(pheromone[previous][index] * eta ** 2)
                index = random.choices(remaining, weights=weights, k=1)[0]
                tour.append(index)
                remaining.remove(index)
                previous = index
            candidate = build_plan(case, network, [order[i] for i in tour], ant % 2 == 0, seed)
            if candidate is not None:
                tours.append((tour, candidate))
                if candidate.score < best.score:
                    best = candidate
        for row in pheromone:
            for i in range(n):
                row[i] = max(0.05, row[i] * 0.75)
        for tour, plan in sorted(tours, key=lambda item: item[1].score)[:4]:
            previous = n
            for index in tour:
                pheromone[previous][index] += initial.distance / max(plan.distance, 0.001)
                previous = index
        current = min((p.distance for _, p in tours), default=best.distance)
        trace.append(TracePoint(iteration, best.distance, current))
    return best, trace


def optimize(
    case: Case, algorithm: Algorithm, seed: int, iterations: int = 80,
) -> tuple[Plan, list[TracePoint]]:
    network = RoadNetwork(case)
    initial = baseline(case, network, seed)
    if algorithm in ("sa", "aco") and iterations == 0:
        return initial, [TracePoint(0, initial.distance, initial.distance)]
    if algorithm == "sa":
        return anneal(case, network, initial, seed, iterations)
    if algorithm == "aco":
        return colony(case, network, initial, seed, iterations)
    return initial, []
