"""Abstract base interface and read-only state views for rebalancing optimizers."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

from core.schemas import (
    AlgorithmName,
    ConvergencePoint,
    Scenario,
    SimulationConfig,
    SurgeEvent,
    TimePhase,
    VanStop,
    ZoneType,
)


@dataclass(frozen=True)
class StationView:
    """Immutable snapshot of a station's state passed to optimizers."""

    station_id: str
    zone_type: ZoneType
    x: float
    y: float
    capacity: int
    scooters: tuple[float, ...]
    usable_count: int
    depleted_count: int


@dataclass(frozen=True)
class VanView:
    """Immutable snapshot of a van's state passed to optimizers."""

    van_id: str
    current_station_id: str
    x: float
    y: float
    capacity: int
    speed_kmh: float
    scooters: tuple[float, ...]
    usable_count: int
    depleted_count: int
    remaining_route_len: int
    is_in_transit: bool


@dataclass(frozen=True)
class SimulationStateView:
    """Immutable simulation state provided to optimizers at each tick."""

    tick: int
    phase: TimePhase
    stations: dict[str, StationView]
    vans: dict[str, VanView]
    surge_events: tuple[SurgeEvent, ...]


class BaseOptimizer(ABC):
    """Abstract base class for all e-scooter rebalancing algorithms."""

    name: AlgorithmName

    def __init__(
        self,
        scenario: Scenario,
        config: SimulationConfig,
        seed: int = 42,
    ) -> None:
        self.scenario = scenario
        self.config = config
        self.seed = seed
        self._convergence_history: list[ConvergencePoint] = []

    @abstractmethod
    def plan(self, state: SimulationStateView) -> dict[str, list[VanStop]]:
        """Return updated stop queues keyed by van_id for the current tick.

        Vans omitted from the returned dictionary continue executing their
        previously assigned route queue.
        """

    def get_convergence_history(self) -> list[ConvergencePoint]:
        """Return optimization convergence history recorded during the run."""
        return list(self._convergence_history)
