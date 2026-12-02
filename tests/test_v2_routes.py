"""Verify benchmark routes against the official evaluator."""

import json
from typing import cast
from zipfile import ZipFile

from algorithms.v2_routes import Case, solve_case
from benchmarks.v2.__main__ import ARCHIVE, load_evaluator


def test_explicit_detour_when_road_closes_during_approach() -> None:
    with ZipFile(ARCHIVE) as archive:
        case = cast(Case, json.loads(archive.read("benchmarks_v2/cases/edge_closure_detour.json")))

    solution = solve_case(case, seed=42)
    assert solution == solve_case(case, seed=42)
    stops = [stop for route in solution["routes"] for stop in route["stops"]]
    assert any(stop["edge_ids"] == [] for stop in stops)
    assert any("X_C" in stop["edge_ids"] for stop in stops)
    assert all("X_D" not in stop["edge_ids"] for stop in stops)
    result = load_evaluator(ARCHIVE)(case, solution)
    assert result["complete"]
    assert result["unmet_target"] == 0
