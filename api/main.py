"""FastAPI REST server exposing simulation and algorithm comparison endpoints."""

from __future__ import annotations

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from algorithms import AStarRouter, create_optimizer
from api.live import router as live_router
from api.v2 import router as v2_router
from benchmarks.loader import list_scenario_summaries, load_scenario
from core.schemas import (
    AlgorithmName,
    ComparisonEntry,
    ComparisonResponse,
    ScenarioSummary,
    SimulateRequest,
    SimulationConfig,
    SimulationResult,
)
from core.simulator import Simulator

app = FastAPI(
    title="Scooter Redistribution — Benchmark v2",
    version="0.2.0",
    description="Use /api/v2 for redistribution. Daily-simulator endpoints are legacy.",
)
app.include_router(v2_router)
app.include_router(live_router)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health_check() -> dict[str, str]:
    """Return service health status."""
    return {"status": "ok"}


@app.get("/api/scenarios", response_model=list[ScenarioSummary], deprecated=True)
def get_scenarios() -> list[ScenarioSummary]:
    """List available benchmark scenarios with fleet and graph metadata."""
    return list_scenario_summaries()


@app.post("/api/simulate", response_model=SimulationResult, deprecated=True)
def run_simulation(request: SimulateRequest) -> SimulationResult:
    """Run a 24-hour simulation for the chosen scenario, algorithm, and flags."""
    try:
        scenario = load_scenario(request.scenario)
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=404, detail=f"Unknown scenario: {request.scenario}"
        ) from exc

    station_ids = {s.id for s in scenario.stations}
    for ev in request.surge_events:
        if ev.station_id not in station_ids:
            raise HTTPException(
                status_code=400,
                detail=f"Surge event references unknown station_id: {ev.station_id}",
            )

    config = SimulationConfig(
        algorithm=request.algorithm,
        seed=request.seed,
        is_weekend=request.is_weekend,
        use_mlp_forecast=request.use_mlp_forecast,
        battery_swapping=request.battery_swapping,
        surge_events=request.surge_events,
    )
    router = AStarRouter(scenario)
    router.precompute_all_pairs()
    optimizer = create_optimizer(
        algorithm=config.algorithm,
        scenario=scenario,
        config=config,
        seed=config.seed,
        router=router,
    )
    simulator = Simulator(scenario, router=router)
    return simulator.run(optimizer, config)


@app.get("/api/compare/{scenario_name}", response_model=ComparisonResponse, deprecated=True)
def compare_algorithms(
    scenario_name: str,
    seed: int = Query(default=42),
    is_weekend: bool = Query(default=False),
    use_mlp_forecast: bool = Query(default=True),
    battery_swapping: bool = Query(default=True),
) -> ComparisonResponse:
    """Run and compare none, greedy, sa, and aco on the requested scenario."""
    try:
        scenario = load_scenario(scenario_name)
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=404, detail=f"Unknown scenario: {scenario_name}"
        ) from exc

    router = AStarRouter(scenario)
    router.precompute_all_pairs()
    simulator = Simulator(scenario, router=router)

    algorithms: tuple[AlgorithmName, ...] = ("none", "greedy", "sa", "aco")
    entries: list[ComparisonEntry] = []

    for algo in algorithms:
        config = SimulationConfig(
            algorithm=algo,
            seed=seed,
            is_weekend=is_weekend,
            use_mlp_forecast=use_mlp_forecast,
            battery_swapping=battery_swapping,
        )
        optimizer = create_optimizer(
            algorithm=algo,
            scenario=scenario,
            config=config,
            seed=seed,
            router=router,
        )
        result = simulator.run(optimizer, config)
        entries.append(
            ComparisonEntry(
                algorithm=algo,
                metrics=result.metrics,
                convergence_history=result.convergence_history,
            )
        )

    return ComparisonResponse(
        scenario_name=scenario.name,
        seed=seed,
        results=entries,
    )
