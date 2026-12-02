"""Thin boundary to the unmodified evaluator distributed inside the official ZIP."""

from __future__ import annotations

import importlib.util
from functools import lru_cache
from pathlib import Path
from typing import Protocol, cast
from zipimport import zipimporter

from algorithms.v2_types import Case, Evaluation, Solution, Stop
from benchmarks.v2.corpus import ARCHIVE, manifest


class Official(Protocol):
    def validate_case(self, case: Case) -> None: ...
    def evaluate(self, case: Case, solution: object) -> Evaluation: ...
    def greedy(self, case: Case) -> Solution: ...


@lru_cache(maxsize=2)
def load_official(archive: Path = ARCHIVE) -> Official:
    if archive == ARCHIVE:
        manifest()
    loader = zipimporter(f"{archive.resolve()}/benchmarks_v2")
    spec = loader.find_spec("benchmark")
    if spec is None:
        raise ValueError(f"No official evaluator in {archive}")
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return cast(Official, module)


def evaluate_explicit(case: Case, solution: Solution) -> Evaluation:
    """The upstream evaluator permits missing paths; the shared rules do not."""
    result = load_official().evaluate(case, solution)
    for route in solution.get("routes", []):
        for stop in route.get("stops", []):
            if "edge_ids" not in stop:
                raise ValueError("Full-solution mode requires edge_ids on every stop")
    return result


def reference_solution(case: Case) -> Solution:
    """Materialize the reference greedy's actual traversals into explicit paths.

    This preserves its evaluated route and metrics instead of mixing automatic
    routing with submitted-path results in the full-solution comparison.
    """
    official = load_official()
    implicit = official.greedy(case)
    replay = official.evaluate(case, implicit)
    if not replay["complete"]:
        raise ValueError("Reference greedy did not produce a complete solution")
    solution: Solution = {"routes": []}
    for route in replay["routes"]:
        offset, stops = 0, []
        for visit in route["visits"]:
            end = visit["edges_traversed"]
            stop: Stop = {"station_id": visit["station_id"], "pickup": visit["pickup"],
                          "drop": visit["drop"], "edge_ids": route["edge_ids"][offset:end]}
            stops.append(stop)
            offset = end
        if stops:
            solution["routes"].append({"truck_id": route["truck_id"], "stops": stops})
    return solution
