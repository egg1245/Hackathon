"""Official v2 case/solution API, independent of the legacy daily simulator."""

from __future__ import annotations

from typing import Any, cast

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from algorithms.v2_types import Algorithm, Case, Evaluation, Solution
from benchmarks.v2.corpus import case_summaries, load_case
from benchmarks.v2.evaluator import evaluate_explicit
from benchmarks.v2.service import RunResult, run_solver

router = APIRouter(prefix="/api/v2", tags=["Benchmark v2"])


class SolveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    case_id: str
    algorithm: Algorithm = "greedy"
    seed: int = Field(default=42, ge=0, le=2147483647)
    iterations: int = Field(default=80, ge=0, le=200)


class EvaluateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    case_id: str
    solution: dict[str, Any]


def get_case(identifier: str) -> Case:
    try:
        return load_case(identifier)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/cases", response_model=None)
def list_cases() -> list[dict[str, str | int]]:
    return case_summaries()


@router.get("/cases/{case_id}", response_model=None)
def case_details(case_id: str) -> Case:
    return get_case(case_id)


@router.post("/solve", response_model=None)
def solve(request: SolveRequest) -> RunResult:
    case = get_case(request.case_id)
    try:
        return run_solver(case, request.algorithm, request.seed, request.iterations)
    except (ValueError, KeyError, TypeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/evaluate", response_model=None)
def evaluate(request: EvaluateRequest) -> Evaluation:
    case = get_case(request.case_id)
    try:
        return evaluate_explicit(case, cast(Solution, request.solution))
    except (ValueError, KeyError, TypeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
