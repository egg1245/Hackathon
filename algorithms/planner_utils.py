"""Shared PEAS route evaluator and StopGene decoder for SA and ACO."""

from __future__ import annotations

import math
from dataclasses import dataclass

from algorithms.astar import AStarRouter
from algorithms.base import SimulationStateView
from algorithms.horizon import HorizonContext, build_horizon_context
from core.schemas import VanStop

__all__ = [
    "HorizonContext",
    "StopGene",
    "build_horizon_context",
    "evaluate_and_decode",
]


@dataclass(frozen=True)
class StopGene:
    """Single planned stop gene: station_id + transfer intensity scale."""

    station_id: str
    transfer_scale: float = 1.0


def _marginal_save_value(usable_before: float, usable_after: float, needed: float) -> float:
    """Convex reward weighting stockout prevention (<2 scooters) highest."""
    sb = max(0.0, needed - usable_before)
    sa = max(0.0, needed - usable_after)
    saved = sb - sa
    if saved <= 0.0:
        return 0.0
    crit_before = max(0.0, min(2.0, needed) - usable_before)
    crit_after = max(0.0, min(2.0, needed) - usable_after)
    crit_saved = crit_before - crit_after
    return 25.0 * saved + 8.0 * crit_saved


def evaluate_and_decode(
    routes: dict[str, list[StopGene]],
    state: SimulationStateView,
    ctx: HorizonContext,
    router: AStarRouter,
    battery_swapping: bool,
    active_van_ids: list[str] | None = None,
) -> tuple[float, dict[str, list[VanStop]]]:
    """Evaluate a multi-van StopGene plan with PEAS surrogate and decode VanStops."""
    usable = {sid: float(st.usable_count) for sid, st in state.stations.items()}
    depleted = {sid: float(st.depleted_count) for sid, st in state.stations.items()}
    low_bat = {
        sid: float(sum(1 for b in st.scooters if 15.0 <= b < 22.0))
        for sid, st in state.stations.items()
    }
    total_cnt = {sid: float(len(st.scooters)) for sid, st in state.stations.items()}

    total_reward = 0.0
    total_dist = 0.0
    decoded: dict[str, list[VanStop]] = {}
    target_vans = active_van_ids if active_van_ids is not None else sorted(state.vans.keys())

    for vid in target_vans:
        van = state.vans[vid]
        van_usable = van.usable_count
        van_depleted = van.depleted_count
        curr_sid = van.current_station_id
        t_ticks = 0.5 if van.is_in_transit else 0.0
        van_stops: list[VanStop] = []
        van_reward = 0.0
        van_dist = 0.0

        for gene in routes.get(vid, []):
            sid = gene.station_id
            st = state.stations[sid]
            dist = router.shortest_distance(curr_sid, sid)
            step_ticks = dist / max(1e-6, van.speed_kmh * 0.25) + (2.0 / 15.0)
            if t_ticks + step_ticks > float(ctx.horizon_ticks) + 0.5:
                break

            t_ticks += step_ticks
            w_time = max(0.35, 1.0 - 0.08 * t_ticks)
            free_docks = max(0, st.capacity - int(round(total_cnt[sid])))
            van_free = max(0, van.capacity - (van_usable + van_depleted))

            swap = False
            dropoff = 0
            pickup_dep = 0
            pickup = 0
            stop_reward = 0.0

            if battery_swapping and (
                depleted[sid] > 0.0 or low_bat[sid] > 0.0 or van_depleted > 0
            ):
                swap = True
                recovered = depleted[sid] + float(van_depleted)
                u_before = usable[sid]
                usable[sid] += depleted[sid]
                stop_reward += (
                    _marginal_save_value(u_before, usable[sid], ctx.needed_usable[sid]) * w_time
                    + 5.2 * ctx.end_of_day_weight * recovered
                    + 1.0 * low_bat[sid]
                )
                van_usable += van_depleted
                van_depleted = 0
                depleted[sid] = 0.0
                low_bat[sid] = 0.0

            if st.zone_type == "service_hub":
                if not battery_swapping and van_depleted > 0 and free_docks > 0:
                    dropoff = min(van_depleted, free_docks)
                    stop_reward += 14.0 * ctx.end_of_day_weight * dropoff
                    depleted[sid] += dropoff
                    total_cnt[sid] += dropoff
                    van_depleted -= dropoff
                    van_free += dropoff
                if usable[sid] >= 1.0 and van_free > 0:
                    raw_pick = int(usable[sid])
                    scaled_p = max(1, int(round(raw_pick * gene.transfer_scale)))
                    pickup = min(scaled_p, raw_pick, van_free)
                    if pickup > 0:
                        stop_reward += 0.5 * pickup
                        usable[sid] -= pickup
                        total_cnt[sid] -= pickup
                        van_usable += pickup
            else:
                need_gap = ctx.needed_usable[sid] - usable[sid]
                if need_gap > 0.65 and van_usable > 0 and free_docks > 0:
                    raw_drop = int(math.ceil(need_gap))
                    dropoff = min(
                        max(1, int(round(raw_drop * gene.transfer_scale))),
                        van_usable,
                        free_docks,
                    )
                    if dropoff > 0:
                        stop_reward += (
                            _marginal_save_value(
                                usable[sid], usable[sid] + dropoff, ctx.needed_usable[sid]
                            )
                            * w_time
                        )
                        usable[sid] += dropoff
                        total_cnt[sid] += dropoff
                        van_usable -= dropoff
                        van_free += dropoff
                if not battery_swapping and depleted[sid] >= 1.0 and van_free > 0:
                    pickup_dep = min(int(depleted[sid]), van_free)
                    stop_reward += 2.5 * ctx.end_of_day_weight * pickup_dep
                    depleted[sid] -= pickup_dep
                    total_cnt[sid] -= pickup_dep
                    van_depleted += pickup_dep
                    van_free -= pickup_dep
                if dropoff == 0 and usable[sid] - ctx.min_keep[sid] >= 1.0 and van_free > 0:
                    raw_pick = int(math.floor(usable[sid] - ctx.min_keep[sid]))
                    pickup = min(
                        max(1, int(round(raw_pick * gene.transfer_scale))),
                        int(usable[sid]),
                        van_free,
                    )
                    if pickup > 0:
                        if total_cnt[sid] >= 0.88 * st.capacity:
                            stop_reward += 1.0 * pickup
                        usable[sid] -= pickup
                        total_cnt[sid] -= pickup
                        van_usable += pickup

            van_dist += dist
            van_reward += stop_reward
            curr_sid = sid
            if swap or dropoff > 0 or pickup > 0 or pickup_dep > 0:
                van_stops.append(
                    VanStop(
                        station_id=sid,
                        pickup=pickup,
                        dropoff=dropoff,
                        swap_batteries=swap,
                        pickup_depleted=pickup_dep,
                    )
                )

        # Strip trailing pickup-only stops that never get dropped off in this tour.
        while (
            van_stops
            and van_stops[-1].dropoff == 0
            and not van_stops[-1].swap_batteries
            and van_stops[-1].pickup_depleted == 0
        ):
            van_stops.pop()

        if van_reward - 2.3 * van_dist > 10.0 and van_stops:
            decoded[vid] = van_stops
            total_reward += van_reward
            total_dist += van_dist
        else:
            decoded[vid] = []

    return total_reward - 2.3 * total_dist, decoded
