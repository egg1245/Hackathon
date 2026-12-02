"""Official format, closure boundaries, conservation, and search regressions."""

import copy
import hashlib
import json
from typing import cast
from zipfile import ZipFile

import pytest
from fastapi.testclient import TestClient

from algorithms.v2_network import RoadNetwork
from algorithms.v2_types import Algorithm, Solution
from api.main import app
from benchmarks.v2.corpus import ARCHIVE, load_case, manifest
from benchmarks.v2.evaluator import evaluate_explicit, load_official, reference_solution
from benchmarks.v2.service import run_solver


def test_official_archive_and_all_case_checksums() -> None:
    entries = manifest()
    assert len(entries) == 1000
    assert all(not e["id"].startswith("rome") for e in entries)
    with ZipFile(ARCHIVE) as archive:
        for entry in entries:
            raw = archive.read(f"benchmarks_v2/{entry['file']}")
            assert hashlib.sha256(raw).hexdigest() == entry["sha256"]


def test_all_published_control_answers_with_unmodified_evaluator() -> None:
    official = load_official()
    with ZipFile(ARCHIVE) as archive:
        for entry in manifest():
            if entry["difficulty"] != "edge":
                continue
            reference = json.loads(archive.read(f"benchmarks_v2/reference/{entry['id']}.json"))
            result = official.evaluate(load_case(entry["id"]), reference["solution"])
            for key, value in reference["expected"].items():
                assert result[key] == pytest.approx(value), (entry["id"], key)  # type: ignore[literal-required]


def test_closure_at_entry_and_during_traversal() -> None:
    case = load_case("edge_closure_detour")
    for event in case["events"]:
        event["at_minute"] = 3.0
    leg = RoadNetwork(case).path("A", "D", 0.0)
    assert leg is not None and leg.edges == ("A_X", "X_D") and leg.arrival == 4
    for event in case["events"]:
        event["at_minute"] = 2.0
    leg = RoadNetwork(case).path("A", "D", 0.0)
    assert leg is not None and leg.edges == ("A_X", "X_C", "C_D")
    assert leg.arrival == 8
    assert RoadNetwork(case).path("A", "A", 0.0).edges == ()  # type: ignore[union-attr]


def test_direction_period_and_deadline_are_authoritative() -> None:
    case = load_case("edge_traffic_changes_path")
    route = RoadNetwork(case).path("A", "D", 0.0)
    assert route is not None and route.edges == ("A_X", "X_C", "C_D")
    case["edges"] = [e for e in case["edges"] if e["from"] != "D"]
    assert RoadNetwork(case).path("D", "A", 0.0) is None
    case["deadline_minutes"] = 1.0
    assert RoadNetwork(case).path("A", "D", 0.0) is None


def test_full_solution_mode_rejects_missing_edge_ids_and_extra_fields() -> None:
    case = load_case("edge_closure_detour")
    implicit = load_official().greedy(case)
    assert load_official().evaluate(case, implicit)["complete"]
    with pytest.raises(ValueError, match="requires edge_ids"):
        evaluate_explicit(case, implicit)
    solution = reference_solution(case)
    extra = dict(solution, metrics={})
    with pytest.raises(ValueError, match="only a list of routes"):
        evaluate_explicit(case, cast(Solution, extra))


def test_explicit_reference_preserves_the_reference_greedy_metrics() -> None:
    case = load_case("easy_daytime_s11")
    original = load_official().evaluate(case, load_official().greedy(case))
    explicit = evaluate_explicit(case, reference_solution(case))
    assert explicit["complete"]
    assert explicit["distance_km"] == original["distance_km"]
    assert explicit["makespan_minutes"] == original["makespan_minutes"]
    assert explicit["final_stock"] == original["final_stock"]


@pytest.mark.parametrize("algorithm", ["greedy", "sa", "aco"])
def test_solvers_are_deterministic_complete_and_never_lose_the_baseline(
    algorithm: Algorithm,
) -> None:
    case = load_case("medium_morning_s11")
    untouched = copy.deepcopy(case)
    first = run_solver(case, algorithm, seed=7, iterations=16)
    second = run_solver(case, algorithm, seed=7, iterations=16)
    assert case == untouched
    assert first["solution"] == second["solution"]
    assert first["convergence"] == second["convergence"]
    assert first["evaluation"]["complete"]
    assert first["evaluation"]["unmet_target"] == 0
    assert all(r["load"] == 0 and not r["unserved_stops"] for r in first["evaluation"]["routes"])
    baseline = run_solver(case, "greedy", seed=7)
    assert first["evaluation"]["distance_km"] <= baseline["evaluation"]["distance_km"] + 1e-8


def test_noop_is_incomplete_and_rome_satisfies_the_official_case_rules() -> None:
    case = load_case("rome_morning")
    load_official().validate_case(case)
    assert len(case["nodes"]) == 10616
    assert sum(s["available"] for s in case["stations"]) == 180
    assert sum(s["target"] for s in case["stations"]) == 180
    assert all(t["capacity"] == 10 and t["initial_load"] == 0 for t in case["trucks"])
    assert not run_solver(case, "none", seed=42)["evaluation"]["complete"]


@pytest.mark.parametrize("algorithm", ["sa", "aco"])
def test_zero_search_budget_keeps_the_complete_greedy_baseline(algorithm: Algorithm) -> None:
    case = load_case("easy_daytime_s11")
    baseline = run_solver(case, "greedy", seed=42)
    searched = run_solver(case, algorithm, seed=42, iterations=0)
    assert searched["solution"] == baseline["solution"]
    assert len(searched["convergence"]) == 1
    assert searched["convergence"][0]["iteration"] == 0


def test_v2_api_exports_a_strict_solution_and_rejects_invalid_modes() -> None:
    client = TestClient(app)
    summaries = client.get("/api/v2/cases").json()
    assert sum(c["source"] == "official" for c in summaries) == 1000
    assert sum(c["source"] == "custom" for c in summaries) == 1
    assert client.get("/api/v2/cases/missing").status_code == 404
    case_id = "edge_closure_detour"
    response = client.post("/api/v2/solve", json={"case_id": case_id, "algorithm": "sa"})
    assert response.status_code == 200
    data = response.json()
    assert set(data["solution"]) == {"routes"}
    assert data["evaluation"]["complete"]
    assert data["path_mode"] == "explicit"
    response = client.post("/api/v2/evaluate", json={"case_id": case_id,
                                                   "solution": data["solution"]})
    assert response.status_code == 200 and response.json()["complete"]
    del data["solution"]["routes"][0]["stops"][0]["edge_ids"]
    assert client.post("/api/v2/evaluate", json={"case_id": case_id,
                                                "solution": data["solution"]}).status_code == 422
    assert client.post("/api/v2/solve", json={
        "case_id": case_id, "algorithm": "mlp",
    }).status_code == 422
