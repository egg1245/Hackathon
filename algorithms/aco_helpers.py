"""Heuristic desirability (eta_ij) and ant local state updates for ACO."""

from __future__ import annotations

import math

from algorithms.astar import AStarRouter
from algorithms.base import SimulationStateView


def compute_heuristic_eta(
    from_sid: str,
    to_sid: str,
    v_use: int,
    v_dep: int,
    v_cap: int,
    state: SimulationStateView,
    router: AStarRouter,
    battery_swapping: bool,
    rem_def: dict[str, float],
    rem_sur: dict[str, float],
    rem_dep: dict[str, float],
    rem_low: dict[str, float],
) -> float:
    """Compute heuristic desirability eta_ij = net_gain / (dist + 0.6)."""
    st = state.stations[to_sid]
    v_free = max(0, v_cap - (v_use + v_dep))
    gain = 0.0

    if battery_swapping and (rem_dep[to_sid] > 0.0 or rem_low[to_sid] > 0.0):
        gain += 7.5 * rem_dep[to_sid] + 1.2 * rem_low[to_sid]
    if st.zone_type == "service_hub":
        if not battery_swapping and v_dep > 0:
            gain += 18.0 * float(v_dep)
        if v_free > 0 and rem_sur[to_sid] >= 1.0:
            gain += 11.0 * min(float(v_free), rem_sur[to_sid])
    else:
        if v_use > 0 and rem_def[to_sid] > 0.65:
            gain += 25.0 * min(float(v_use), rem_def[to_sid])
        if not battery_swapping and v_free > 0 and rem_dep[to_sid] >= 1.0:
            gain += 7.0 * min(float(v_free), rem_dep[to_sid])
        if v_free > 0 and rem_sur[to_sid] >= 1.0:
            load_urg = 1.5 if v_use <= 3 else 0.55
            gain += 10.5 * load_urg * min(float(v_free), rem_sur[to_sid])

    dist = router.shortest_distance(from_sid, to_sid)
    if gain <= 2.2 * dist:
        return 0.0
    return gain / (dist + 0.6)


def apply_ant_local_update(
    sid: str,
    v_use: int,
    v_dep: int,
    v_cap: int,
    state: SimulationStateView,
    battery_swapping: bool,
    rem_def: dict[str, float],
    rem_sur: dict[str, float],
    rem_dep: dict[str, float],
    rem_low: dict[str, float],
) -> tuple[int, int]:
    """Update working station and van estimates during ant tour construction."""
    st = state.stations[sid]
    if battery_swapping:
        rem_def[sid] = max(0.0, rem_def[sid] - rem_dep[sid])
        rem_dep[sid] = 0.0
        rem_low[sid] = 0.0
        v_use += v_dep
        v_dep = 0

    v_free = max(0, v_cap - (v_use + v_dep))
    if st.zone_type == "service_hub":
        if not battery_swapping:
            v_dep = 0
            v_free = max(0, v_cap - v_use)
        picked = min(int(rem_sur[sid]), v_free)
        rem_sur[sid] = max(0.0, rem_sur[sid] - picked)
        return v_use + picked, v_dep

    if rem_def[sid] > 0.65 and v_use > 0:
        dropped = min(int(math.ceil(rem_def[sid])), v_use)
        rem_def[sid] = max(0.0, rem_def[sid] - dropped)
        v_use -= dropped
    else:
        if not battery_swapping and rem_dep[sid] >= 1.0 and v_free > 0:
            p_dep = min(int(rem_dep[sid]), v_free)
            rem_dep[sid] -= p_dep
            v_dep += p_dep
            v_free -= p_dep
        if rem_sur[sid] >= 1.0 and v_free > 0:
            picked = min(int(rem_sur[sid]), v_free)
            rem_sur[sid] = max(0.0, rem_sur[sid] - picked)
            v_use += picked
    return v_use, v_dep
