"""Optimizer factory and public algorithm exports."""

from __future__ import annotations

from algorithms.aco import AntColonyOptimizer
from algorithms.astar import AStarRouter
from algorithms.base import BaseOptimizer
from algorithms.baselines import GreedyOptimizer, NoRebalancingOptimizer
from algorithms.sa import SimulatedAnnealingOptimizer
from core.schemas import AlgorithmName, Scenario, SimulationConfig

__all__ = [
    "AStarRouter",
    "AntColonyOptimizer",
    "BaseOptimizer",
    "GreedyOptimizer",
    "NoRebalancingOptimizer",
    "SimulatedAnnealingOptimizer",
    "create_optimizer",
]


def create_optimizer(
    algorithm: AlgorithmName,
    scenario: Scenario,
    config: SimulationConfig,
    seed: int,
    router: AStarRouter | None = None,
) -> BaseOptimizer:
    """Instantiate an optimizer implementation by algorithm key."""
    if algorithm == "none":
        return NoRebalancingOptimizer(scenario, config, seed=seed)
    if algorithm == "greedy":
        return GreedyOptimizer(scenario, config, seed=seed, router=router)
    if algorithm == "sa":
        return SimulatedAnnealingOptimizer(scenario, config, seed=seed, router=router)
    if algorithm == "aco":
        return AntColonyOptimizer(scenario, config, seed=seed, router=router)
    raise ValueError(f"Unsupported algorithm: {algorithm!r}")
