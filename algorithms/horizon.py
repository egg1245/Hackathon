"""Rolling-horizon demand projection and station target calculation."""

from __future__ import annotations

from dataclasses import dataclass

from algorithms.base import SimulationStateView
from algorithms.demand_mlp import DemandMLPForecaster
from core.demand import NUM_TICKS, expected_station_flows
from core.schemas import Scenario, SimulationConfig


@dataclass(frozen=True)
class HorizonContext:
    """Projected per-station targets and surplus/deficit metrics over lookahead."""

    needed_usable: dict[str, float]
    min_keep: dict[str, float]
    deficit: dict[str, float]
    surplus: dict[str, float]
    depleted_urgency: dict[str, float]
    candidate_stations: list[str]
    service_hubs: list[str]
    horizon_ticks: int
    end_of_day_weight: float


def build_horizon_context(
    scenario: Scenario,
    config: SimulationConfig,
    state: SimulationStateView,
    forecaster: DemandMLPForecaster | None,
    horizon_ticks: int = 8,
) -> HorizonContext:
    """Compute rolling-horizon station targets using MLP or analytical flows."""
    tick = state.tick
    end_t = min(NUM_TICKS, tick + horizon_ticks)

    out_sum: dict[str, float] = {sid: 0.0 for sid in state.stations}
    in_sum: dict[str, float] = {sid: 0.0 for sid in state.stations}
    for t in range(tick, end_t):
        o_t, i_t = expected_station_flows(
            scenario, t, config.is_weekend, state.surge_events
        )
        for sid in state.stations:
            out_sum[sid] += o_t[sid]
            in_sum[sid] += i_t[sid]

    # Pre-morning lookahead (03:30-07:00) ensures proactive deployment before 07:00.
    if 14 <= tick < 28:
        pre_weight = 0.40 + 0.60 * ((tick - 14) / 14.0)
        for t in range(28, 36):
            o_t, i_t = expected_station_flows(scenario, t, config.is_weekend)
            for sid in state.stations:
                out_sum[sid] += pre_weight * o_t[sid]
                in_sum[sid] += pre_weight * i_t[sid]

    if forecaster is not None and config.use_mlp_forecast:
        mlp_net = forecaster.predict_net_demand(
            tick=tick,
            is_weekend=config.is_weekend,
            stations=state.stations,
            surge_events=state.surge_events,
        )
        net_demand = {
            sid: (
                0.55 * mlp_net[sid] + 0.45 * (out_sum[sid] - in_sum[sid])
                if 14 <= tick < 28
                else 0.80 * mlp_net[sid] + 0.20 * (out_sum[sid] - in_sum[sid])
            )
            for sid in state.stations
        }
    else:
        net_demand = {sid: out_sum[sid] - in_sum[sid] for sid in state.stations}

    needed: dict[str, float] = {}
    min_keep: dict[str, float] = {}
    deficit: dict[str, float] = {}
    surplus: dict[str, float] = {}
    dep_urg: dict[str, float] = {}
    service_hubs: list[str] = []
    end_of_day_w = 1.9 if tick >= 78 else 1.0

    for sid, st in state.stations.items():
        if st.zone_type == "service_hub":
            service_hubs.append(sid)
            needed[sid] = 0.0
            min_keep[sid] = 0.0
            deficit[sid] = 0.0
            surplus[sid] = float(st.usable_count)
            dep_urg[sid] = 0.0
            continue

        cap_limit = max(1.0, 0.88 * st.capacity)
        active_buf = 0.7 if out_sum[sid] >= 0.8 else 0.0
        pos_net = max(0.0, net_demand[sid])
        # Net sinks need full net outflow + buffer; balanced nodes need burst buffer only.
        raw_need = 1.05 * pos_net + 0.25 * out_sum[sid] + active_buf
        target = min(cap_limit, raw_need)
        keep = min(cap_limit, pos_net + 0.35 * out_sum[sid] + 0.8)

        needed[sid] = target
        min_keep[sid] = keep
        deficit[sid] = max(0.0, target - st.usable_count)
        surplus[sid] = max(0.0, st.usable_count - keep)

        low_bat = sum(1 for b in st.scooters if 15.0 <= b < 22.0)
        dep_urg[sid] = float(st.depleted_count) * end_of_day_w + 0.15 * float(low_bat)

    scored_candidates: list[tuple[float, str]] = []
    for sid in state.stations:
        if state.stations[sid].zone_type == "service_hub":
            if not config.battery_swapping or surplus[sid] >= 1.0:
                scored_candidates.append((10.0 + surplus[sid], sid))
            continue
        priority = 3.2 * deficit[sid] + 1.4 * surplus[sid] + 2.0 * dep_urg[sid]
        if priority > 0.9:
            scored_candidates.append((priority, sid))

    scored_candidates.sort(key=lambda item: (-item[0], item[1]))
    max_cands = min(len(scored_candidates), max(12, len(state.vans) * 7))
    candidates = [sid for _, sid in scored_candidates[:max_cands]]
    if not config.battery_swapping:
        for sh in service_hubs:
            if sh not in candidates:
                candidates.append(sh)

    return HorizonContext(
        needed_usable=needed,
        min_keep=min_keep,
        deficit=deficit,
        surplus=surplus,
        depleted_urgency=dep_urg,
        candidate_stations=candidates,
        service_hubs=service_hubs,
        horizon_ticks=horizon_ticks,
        end_of_day_weight=end_of_day_w,
    )
