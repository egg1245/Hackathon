"""PEAS utility function and performance metric calculations."""

from __future__ import annotations

from core.schemas import Metrics

SERVED_REWARD: float = 10.0
UNMET_PENALTY: float = 15.0
VAN_KM_PENALTY: float = 2.0
DEPLETED_END_PENALTY: float = 5.0


def compute_utility(
    served_trips: int,
    unmet_demand: int,
    van_distance_km: float,
    depleted_scooters_end: int,
) -> float:
    """Compute the exact PEAS utility score from SPEC.md.

    utility_score = 10.0 * served_trips
                  - 15.0 * unmet_demand
                  - 2.0 * van_distance_km
                  - 5.0 * depleted_scooters_end
    """
    return (
        SERVED_REWARD * served_trips
        - UNMET_PENALTY * unmet_demand
        - VAN_KM_PENALTY * van_distance_km
        - DEPLETED_END_PENALTY * depleted_scooters_end
    )


def build_metrics(
    served_trips: int,
    unmet_demand: int,
    van_distance_km: float,
    depleted_scooters_end: int,
    runtime_sec: float,
) -> Metrics:
    """Assemble validated Metrics including served ratio and PEAS utility."""
    total_demand = served_trips + unmet_demand
    served_ratio = served_trips / total_demand if total_demand > 0 else 1.0
    utility = compute_utility(
        served_trips=served_trips,
        unmet_demand=unmet_demand,
        van_distance_km=van_distance_km,
        depleted_scooters_end=depleted_scooters_end,
    )
    return Metrics(
        served_trips=served_trips,
        unmet_demand=unmet_demand,
        served_ratio=round(served_ratio, 6),
        van_distance_km=round(van_distance_km, 4),
        depleted_scooters_end=depleted_scooters_end,
        utility_score=round(utility, 4),
        runtime_sec=round(max(0.0, runtime_sec), 4),
    )
