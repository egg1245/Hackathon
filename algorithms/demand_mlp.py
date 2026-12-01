"""Proactive MLPRegressor demand forecaster (Week 13 — Neural Networks)."""

from __future__ import annotations

import math
import warnings

import numpy as np
from sklearn.exceptions import ConvergenceWarning
from sklearn.neural_network import MLPRegressor

from algorithms.base import StationView
from core.demand import NUM_TICKS, expected_station_flows
from core.schemas import Scenario, SurgeEvent, ZoneType

ZONE_ORDER: tuple[ZoneType, ...] = (
    "residential",
    "business",
    "leisure",
    "transit_hub",
    "service_hub",
)
ZONE_INDEX: dict[ZoneType, int] = {z: i for i, z in enumerate(ZONE_ORDER)}

# Module-level cache keyed by scenario signature + seed + horizon for fast repeated runs.
_MODEL_CACHE: dict[tuple[str, int, float, int, int], MLPRegressor] = {}


def _encode_feature(
    tick: int,
    is_weekend: bool,
    zone_type: ZoneType,
    current_scooters: int,
    capacity: int,
) -> list[float]:
    """Build feature vector: (sin_hour, cos_hour, is_weekend, zone_onehot, current_scooters)."""
    hour = (tick % NUM_TICKS) / 4.0
    angle = 2.0 * math.pi * (hour / 24.0)
    onehot = [1.0 if i == ZONE_INDEX[zone_type] else 0.0 for i in range(len(ZONE_ORDER))]
    occ = float(current_scooters) / float(max(1, capacity))
    return [math.sin(angle), math.cos(angle), 1.0 if is_weekend else 0.0, *onehot, occ]


class DemandMLPForecaster:
    """Lightweight scikit-learn MLPRegressor predicting next-window net demand."""

    def __init__(
        self,
        scenario: Scenario,
        seed: int = 42,
        horizon_ticks: int = 8,
    ) -> None:
        self.scenario = scenario
        self.seed = seed
        self.horizon_ticks = horizon_ticks
        self._model = self._get_or_train_model()

    def _get_or_train_model(self) -> MLPRegressor:
        key = (
            self.scenario.name,
            len(self.scenario.stations),
            round(self.scenario.base_demand_scale, 4),
            self.seed,
            self.horizon_ticks,
        )
        cached = _MODEL_CACHE.get(key)
        if cached is not None:
            return cached

        rng = np.random.default_rng(self.seed + 31337)
        x_rows: list[list[float]] = []
        y_vals: list[float] = []

        # Precompute per-tick expected flows for both weekday and weekend.
        for is_weekend in (False, True):
            out_by_t: list[dict[str, float]] = []
            in_by_t: list[dict[str, float]] = []
            for t in range(NUM_TICKS):
                o_t, i_t = expected_station_flows(self.scenario, t, is_weekend)
                out_by_t.append(o_t)
                in_by_t.append(i_t)

            # Sample every 2nd tick across all stations for fast, accurate training.
            for t in range(0, NUM_TICKS, 2):
                end_t = min(NUM_TICKS, t + self.horizon_ticks)
                for st in self.scenario.stations:
                    net_sum = sum(
                        out_by_t[k][st.id] - in_by_t[k][st.id] for k in range(t, end_t)
                    )
                    occ_sample = int(rng.integers(0, max(1, st.capacity) + 1))
                    noise = float(rng.normal(0.0, 0.15)) if st.zone_type != "service_hub" else 0.0
                    x_rows.append(
                        _encode_feature(t, is_weekend, st.zone_type, occ_sample, st.capacity)
                    )
                    y_vals.append(net_sum + noise)

        x_arr = np.asarray(x_rows, dtype=np.float64)
        y_arr = np.asarray(y_vals, dtype=np.float64)

        model = MLPRegressor(
            hidden_layer_sizes=(24, 12),
            activation="relu",
            solver="adam",
            learning_rate_init=0.015,
            max_iter=150,
            tol=1e-3,
            random_state=self.seed,
        )
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", ConvergenceWarning)
            model.fit(x_arr, y_arr)

        _MODEL_CACHE[key] = model
        return model

    def predict_net_demand(
        self,
        tick: int,
        is_weekend: bool,
        stations: dict[str, StationView],
        surge_events: tuple[SurgeEvent, ...] = (),
    ) -> dict[str, float]:
        """Predict next-window net demand (outbound - inbound) per station."""
        station_ids = list(stations.keys())
        x_mat = np.asarray(
            [
                _encode_feature(
                    tick=tick,
                    is_weekend=is_weekend,
                    zone_type=stations[sid].zone_type,
                    current_scooters=stations[sid].usable_count,
                    capacity=stations[sid].capacity,
                )
                for sid in station_ids
            ],
            dtype=np.float64,
        )
        preds = self._model.predict(x_mat)
        result: dict[str, float] = {}
        for sid, pred in zip(station_ids, preds, strict=True):
            if stations[sid].zone_type == "service_hub":
                result[sid] = 0.0
            else:
                result[sid] = float(pred)

        # Incorporate known dynamic surge events falling inside the lookahead window.
        end_t = min(NUM_TICKS, tick + self.horizon_ticks)
        for ev in surge_events:
            if tick <= ev.tick < end_t and ev.station_id in result:
                result[ev.station_id] += float(ev.extra_demand)

        return result
