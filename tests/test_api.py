"""FastAPI endpoint integration tests using TestClient."""

from __future__ import annotations

from fastapi.testclient import TestClient

from api.main import app

client = TestClient(app)


def test_health_endpoint() -> None:
    resp = client.get("/api/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_scenarios_endpoint() -> None:
    resp = client.get("/api/scenarios")
    assert resp.status_code == 200
    data = resp.json()
    names = [item["name"] for item in data]
    assert names[:3] == ["easy", "medium", "hard"]
    by_name = {item["name"]: item for item in data}
    assert by_name["easy"]["num_stations"] == 10
    assert by_name["easy"]["num_scooters"] == 40
    assert by_name["easy"]["num_vans"] == 1
    assert by_name["medium"]["num_stations"] == 25
    assert by_name["medium"]["num_scooters"] == 150
    assert by_name["medium"]["num_vans"] == 3
    assert by_name["hard"]["num_stations"] == 50
    assert by_name["hard"]["num_scooters"] == 400
    assert by_name["hard"]["num_vans"] == 5


def test_simulate_endpoint_with_flags_and_surge() -> None:
    payload = {
        "scenario": "easy",
        "algorithm": "sa",
        "seed": 42,
        "is_weekend": True,
        "use_mlp_forecast": True,
        "battery_swapping": True,
        "surge_events": [{"station_id": "S01", "tick": 32, "extra_demand": 6}],
    }
    resp = client.post("/api/simulate", json=payload)
    assert resp.status_code == 200
    body = resp.json()
    assert body["scenario_name"] == "easy"
    assert len(body["snapshots"]) == 96
    assert len(body["convergence_history"]) > 0
    assert "utility_score" in body["metrics"]
    assert 0.0 <= body["metrics"]["served_ratio"] <= 1.0


def test_simulate_endpoint_error_cases() -> None:
    resp_404 = client.post("/api/simulate", json={"scenario": "missing", "algorithm": "sa"})
    assert resp_404.status_code == 404

    resp_400 = client.post(
        "/api/simulate",
        json={
            "scenario": "easy",
            "algorithm": "sa",
            "surge_events": [{"station_id": "INVALID", "tick": 10, "extra_demand": 3}],
        },
    )
    assert resp_400.status_code == 400


def test_compare_endpoint() -> None:
    resp = client.get("/api/compare/easy?seed=42")
    assert resp.status_code == 200
    body = resp.json()
    assert body["scenario_name"] == "easy"
    algos = [entry["algorithm"] for entry in body["results"]]
    assert algos == ["none", "greedy", "sa", "aco"]
    by_algo = {entry["algorithm"]: entry["metrics"] for entry in body["results"]}
    assert by_algo["sa"]["utility_score"] > by_algo["greedy"]["utility_score"]
    assert by_algo["aco"]["utility_score"] > by_algo["greedy"]["utility_score"]


def test_compare_unknown_scenario_404() -> None:
    resp = client.get("/api/compare/does_not_exist")
    assert resp.status_code == 404
