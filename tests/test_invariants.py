"""Strict physical invariant and determinism tests for the simulation engine."""

from __future__ import annotations

import pytest

from algorithms import AStarRouter, create_optimizer
from benchmarks.loader import load_scenario
from core.schemas import AlgorithmName, SimulationConfig, SurgeEvent
from core.simulator import Simulator


@pytest.mark.parametrize("algorithm", ["none", "greedy", "sa", "aco"])
@pytest.mark.parametrize("battery_swapping", [True, False])
def test_conservation_batteries_and_capacities(
    algorithm: AlgorithmName,
    battery_swapping: bool,
) -> None:
    """Every tick must conserve scooters and keep batteries and loads within bounds."""
    scenario = load_scenario("easy")
    expected_total = sum(s.initial_scooters for s in scenario.stations)
    station_caps = {s.id: s.capacity for s in scenario.stations}
    van_caps = {v.id: v.capacity for v in scenario.vans}

    config = SimulationConfig(
        algorithm=algorithm,
        seed=42,
        is_weekend=not battery_swapping,
        use_mlp_forecast=True,
        battery_swapping=battery_swapping,
        surge_events=[SurgeEvent(station_id=scenario.stations[0].id, tick=32, extra_demand=5)],
    )
    router = AStarRouter(scenario)
    optimizer = create_optimizer(algorithm, scenario, config, seed=config.seed, router=router)
    result = Simulator(scenario, router=router).run(optimizer, config)

    assert len(result.snapshots) == 96
    for snap in result.snapshots:
        station_sum = sum(st.scooter_count for st in snap.stations)
        van_sum = sum(v.load for v in snap.vans)
        assert station_sum + van_sum == expected_total
        assert snap.total_scooters == expected_total

        for st in snap.stations:
            assert 0 <= st.scooter_count <= station_caps[st.station_id]
            assert st.usable_scooters + st.depleted_scooters == st.scooter_count
            assert 0.0 <= st.min_battery <= st.max_battery <= 100.0
            assert 0.0 <= st.avg_battery <= 100.0

        for van in snap.vans:
            assert 0 <= van.load <= van_caps[van.van_id]
            assert 0.0 <= van.min_battery <= van.max_battery <= 100.0
            assert 0.0 <= van.avg_battery <= 100.0


@pytest.mark.parametrize("algorithm", ["none", "greedy", "sa", "aco"])
def test_determinism_same_seed(algorithm: AlgorithmName) -> None:
    """Running the same algorithm and seed twice must yield identical results."""
    scenario = load_scenario("easy")
    config = SimulationConfig(algorithm=algorithm, seed=77, is_weekend=False)

    router_a = AStarRouter(scenario)
    opt_a = create_optimizer(algorithm, scenario, config, seed=77, router=router_a)
    res_a = Simulator(scenario, router=router_a).run(opt_a, config)

    router_b = AStarRouter(scenario)
    opt_b = create_optimizer(algorithm, scenario, config, seed=77, router=router_b)
    res_b = Simulator(scenario, router=router_b).run(opt_b, config)

    assert res_a.metrics.served_trips == res_b.metrics.served_trips
    assert res_a.metrics.unmet_demand == res_b.metrics.unmet_demand
    assert res_a.metrics.van_distance_km == res_b.metrics.van_distance_km
    assert res_a.metrics.depleted_scooters_end == res_b.metrics.depleted_scooters_end
    assert res_a.metrics.utility_score == res_b.metrics.utility_score
    assert res_a.snapshots[-1] == res_b.snapshots[-1]
    assert res_a.convergence_history == res_b.convergence_history
