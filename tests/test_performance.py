"""Performance tests verifying SA and ACO outperform None and Greedy."""

from __future__ import annotations

import pytest

from algorithms import AStarRouter, create_optimizer
from benchmarks.loader import load_scenario
from core.schemas import AlgorithmName, Metrics, SimulationConfig
from core.simulator import Simulator


def _run_all(scenario_name: str, seed: int = 42) -> dict[AlgorithmName, Metrics]:
    scenario = load_scenario(scenario_name)
    router = AStarRouter(scenario)
    router.precompute_all_pairs()
    simulator = Simulator(scenario, router=router)

    out: dict[AlgorithmName, Metrics] = {}
    for algo in ("none", "greedy", "sa", "aco"):
        config = SimulationConfig(
            algorithm=algo,
            seed=seed,
            is_weekend=False,
            use_mlp_forecast=True,
            battery_swapping=True,
        )
        opt = create_optimizer(algo, scenario, config, seed=seed, router=router)
        res = simulator.run(opt, config)
        out[algo] = res.metrics
        assert res.metrics.runtime_sec < 3.0, (
            f"{algo} on {scenario_name} exceeded 3s budget: {res.metrics.runtime_sec:.2f}s"
        )
    return out


@pytest.mark.parametrize("scenario_name", ["easy", "medium"])
def test_metaheuristics_beat_baselines(scenario_name: str) -> None:
    """Both SA and ACO must strictly beat none and greedy on utility and served_ratio."""
    metrics = _run_all(scenario_name, seed=42)

    for meta in ("sa", "aco"):
        for baseline in ("none", "greedy"):
            assert metrics[meta].utility_score > metrics[baseline].utility_score, (
                f"[{scenario_name}] Expected {meta} utility ({metrics[meta].utility_score}) "
                f"> {baseline} utility ({metrics[baseline].utility_score})"
            )
            assert metrics[meta].served_ratio > metrics[baseline].served_ratio, (
                f"[{scenario_name}] Expected {meta} served_ratio ({metrics[meta].served_ratio}) "
                f"> {baseline} served_ratio ({metrics[baseline].served_ratio})"
            )
