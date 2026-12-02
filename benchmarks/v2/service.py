"""One v2 solving and official-evaluation workflow shared by CLI and API."""

from __future__ import annotations

import time
from dataclasses import asdict
from typing import TypedDict

from algorithms.v2_search import optimize
from algorithms.v2_types import Algorithm, Case, Evaluation, Solution
from benchmarks.v2.evaluator import evaluate_explicit, load_official, reference_solution


class RunResult(TypedDict):
    case_id: str
    algorithm: Algorithm
    seed: int
    path_mode: str
    solution: Solution
    evaluation: Evaluation
    runtime_ms: float
    convergence: list[dict[str, float]]


def run_solver(case: Case, algorithm: Algorithm, seed: int, iterations: int = 80) -> RunResult:
    started = time.perf_counter()
    load_official().validate_case(case)
    convergence: list[dict[str, float]] = []
    if algorithm == "none":
        solution: Solution = {"routes": []}
    elif algorithm == "reference":
        solution = reference_solution(case)
    else:
        plan, trace = optimize(case, algorithm, seed, iterations)
        solution = plan.solution
        convergence = [asdict(point) for point in trace]
    evaluation = evaluate_explicit(case, solution)
    if algorithm != "none" and not evaluation["complete"]:
        raise ValueError(f"{case['id']}: official evaluator marked {algorithm} incomplete")
    return {"case_id": case["id"], "algorithm": algorithm, "seed": seed,
            "path_mode": "explicit", "solution": solution, "evaluation": evaluation,
            "runtime_ms": round((time.perf_counter() - started) * 1000, 3),
            "convergence": convergence}
