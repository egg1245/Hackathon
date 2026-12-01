"""Pydantic v2 data contracts for the e-scooter rebalancing platform."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

ZoneType = Literal["residential", "business", "leisure", "transit_hub", "service_hub"]
TimePhase = Literal["morning", "daytime", "evening", "night"]
AlgorithmName = Literal["none", "greedy", "sa", "aco"]
VanStatus = Literal["idle", "moving", "servicing"]


class Station(BaseModel):
    """A docking station node in the city graph."""

    id: str
    name: str
    x: float
    y: float
    zone_type: ZoneType
    capacity: int = Field(ge=1)
    initial_scooters: int = Field(ge=0)


class Edge(BaseModel):
    """An undirected road edge connecting two stations."""

    source: str
    target: str
    distance_km: float = Field(gt=0.0)


class Van(BaseModel):
    """A rebalancing van operating on the city graph."""

    id: str
    start_station_id: str
    capacity: int = Field(ge=1)
    speed_kmh: float = Field(gt=0.0)


class Scenario(BaseModel):
    """Complete city graph, fleet specification, and demand scale."""

    name: str
    description: str = ""
    stations: list[Station]
    edges: list[Edge]
    vans: list[Van]
    base_demand_scale: float = Field(default=1.0, gt=0.0)


class SurgeEvent(BaseModel):
    """Dynamic extra demand injected at a specific station and tick."""

    station_id: str
    tick: int = Field(ge=0, lt=96)
    extra_demand: int = Field(ge=1)


class SimulationConfig(BaseModel):
    """Runtime configuration for a 24-hour simulation."""

    algorithm: AlgorithmName = "sa"
    seed: int = 42
    is_weekend: bool = False
    use_mlp_forecast: bool = True
    battery_swapping: bool = True
    surge_events: list[SurgeEvent] = Field(default_factory=list)


class VanStop(BaseModel):
    """A single planned stop and rebalancing action for a van."""

    station_id: str
    pickup: int = Field(default=0, ge=0)
    dropoff: int = Field(default=0, ge=0)
    swap_batteries: bool = False
    pickup_depleted: int = Field(default=0, ge=0)


class StationSnapshot(BaseModel):
    """Per-station state recorded at the end of a simulation tick."""

    station_id: str
    scooter_count: int = Field(ge=0)
    usable_scooters: int = Field(ge=0)
    depleted_scooters: int = Field(ge=0)
    avg_battery: float = Field(ge=0.0, le=100.0)
    min_battery: float = Field(ge=0.0, le=100.0)
    max_battery: float = Field(ge=0.0, le=100.0)
    served_this_tick: int = Field(default=0, ge=0)
    unmet_this_tick: int = Field(default=0, ge=0)


class VanSnapshot(BaseModel):
    """Per-van state recorded at the end of a simulation tick."""

    van_id: str
    x: float
    y: float
    current_station_id: str
    target_station_id: str | None = None
    load: int = Field(ge=0)
    capacity: int = Field(ge=1)
    avg_battery: float = Field(default=0.0, ge=0.0, le=100.0)
    min_battery: float = Field(default=0.0, ge=0.0, le=100.0)
    max_battery: float = Field(default=0.0, ge=0.0, le=100.0)
    distance_km: float = Field(default=0.0, ge=0.0)
    status: VanStatus = "idle"


class TickSnapshot(BaseModel):
    """Full system snapshot for a single 15-minute tick (0..95)."""

    tick: int = Field(ge=0, lt=96)
    time_label: str
    phase: TimePhase
    stations: list[StationSnapshot]
    vans: list[VanSnapshot]
    served_this_tick: int = Field(ge=0)
    unmet_this_tick: int = Field(ge=0)
    cumulative_served: int = Field(ge=0)
    cumulative_unmet: int = Field(ge=0)
    cumulative_van_km: float = Field(ge=0.0)
    total_scooters: int = Field(ge=0)


class Metrics(BaseModel):
    """PEAS utility score and operational KPIs for a completed run."""

    served_trips: int = Field(ge=0)
    unmet_demand: int = Field(ge=0)
    served_ratio: float = Field(ge=0.0, le=1.0)
    van_distance_km: float = Field(ge=0.0)
    depleted_scooters_end: int = Field(ge=0)
    utility_score: float
    runtime_sec: float = Field(ge=0.0)


class ConvergencePoint(BaseModel):
    """Single iteration telemetry point for metaheuristic convergence plots."""

    iteration: int = Field(ge=0)
    best_score: float
    current_score: float


class SimulationResult(BaseModel):
    """Complete output returned by a 24-hour simulation run."""

    scenario_name: str
    config: SimulationConfig
    metrics: Metrics
    snapshots: list[TickSnapshot]
    convergence_history: list[ConvergencePoint] = Field(default_factory=list)
    scenario: Scenario


class SimulateRequest(BaseModel):
    """Request payload for POST /api/simulate."""

    scenario: str = "easy"
    algorithm: AlgorithmName = "sa"
    seed: int = 42
    is_weekend: bool = False
    use_mlp_forecast: bool = True
    battery_swapping: bool = True
    surge_events: list[SurgeEvent] = Field(default_factory=list)


class ScenarioSummary(BaseModel):
    """Compact metadata for GET /api/scenarios."""

    name: str
    description: str
    num_stations: int
    num_edges: int
    num_scooters: int
    num_vans: int


class ComparisonEntry(BaseModel):
    """Single algorithm benchmark entry in GET /api/compare/{scenario}."""

    algorithm: AlgorithmName
    metrics: Metrics
    convergence_history: list[ConvergencePoint] = Field(default_factory=list)


class ComparisonResponse(BaseModel):
    """Aggregated algorithm comparison response."""

    scenario_name: str
    seed: int
    results: list[ComparisonEntry]
