"""Verify the committed Rome asset agrees with the simulator's station graph."""

import json
import math
from pathlib import Path

from fastapi.testclient import TestClient

from algorithms import AStarRouter, create_optimizer
from api.main import app
from benchmarks.loader import load_scenario
from core.schemas import SimulationConfig
from core.simulator import Simulator

ROOT = Path(__file__).resolve().parents[1]


def test_scenario_details_endpoint() -> None:
    client = TestClient(app)
    response = client.get("/api/scenarios/rome")
    assert response.status_code == 200
    body = response.json()
    assert len(body["stations"]) == 24
    assert sum(st["initial_scooters"] for st in body["stations"]) == 240
    assert client.get("/api/scenarios/missing").status_code == 404


def test_rome_road_distances_and_geometry_match_all_station_pairs() -> None:
    scenario = load_scenario("rome")
    router = AStarRouter(scenario)
    asset = json.loads((ROOT / "frontend/public/data/rome-map.json").read_text())
    for origin in scenario.stations:
        for destination in scenario.stations:
            if origin.id == destination.id:
                continue
            path, distance = router.shortest_path(origin.id, destination.id)
            route = asset["routes"][f"{origin.id}:{destination.id}"]
            assert path == [origin.id, destination.id]
            assert math.isclose(distance, route["distanceKm"])
            assert router.heuristic(origin.id, destination.id) <= distance
            assert route["coordinates"][0] == [origin.x, origin.y]
            assert route["coordinates"][-1] == [destination.x, destination.y]


def test_rome_day_preserves_inventory_and_capacity() -> None:
    scenario = load_scenario("rome")
    config = SimulationConfig(algorithm="sa", seed=42)
    router = AStarRouter(scenario)
    optimizer = create_optimizer("sa", scenario, config, seed=42, router=router)
    result = Simulator(scenario, router=router).run(optimizer, config)
    assert len(result.snapshots) == 96
    capacities = {station.id: station.capacity for station in scenario.stations}
    for snapshot in result.snapshots:
        assert snapshot.total_scooters == 240
        assert sum(st.scooter_count for st in snapshot.stations) + sum(
            van.load for van in snapshot.vans
        ) == 240
        assert all(st.scooter_count <= capacities[st.station_id] for st in snapshot.stations)
        assert all(van.load <= van.capacity for van in snapshot.vans)
