"""Runtime state structures, stop execution, invariants, and snapshot builders."""

from __future__ import annotations

from dataclasses import dataclass, field

from algorithms.base import SimulationStateView, StationView, VanView
from core.demand import get_phase, tick_to_time_label
from core.schemas import (
    SimulationConfig,
    Station,
    StationSnapshot,
    TickSnapshot,
    Van,
    VanSnapshot,
    VanStatus,
    VanStop,
)

TICK_HOURS: float = 0.25
SERVICE_HOURS: float = 2.0 / 60.0
MIN_USABLE_BATTERY: float = 15.0
BATTERY_DRAIN_PER_KM: float = 4.0
SWAP_THRESHOLD_BATTERY: float = 35.0
DEPOT_CHARGE_PER_TICK: float = 35.0


@dataclass
class StationRuntime:
    """Mutable station state during a simulation run."""

    spec: Station
    scooters: list[float]


@dataclass
class VanRuntime:
    """Mutable van state and active path progress during a simulation run."""

    spec: Van
    current_station_id: str
    x: float
    y: float
    scooters: list[float] = field(default_factory=list)
    route_queue: list[VanStop] = field(default_factory=list)
    leg_nodes: list[str] = field(default_factory=list)
    leg_from_id: str = ""
    leg_dist_remaining: float = 0.0
    leg_total_dist: float = 0.0
    total_distance_km: float = 0.0
    status: VanStatus = "idle"


def execute_van_stop(
    van: VanRuntime,
    stop: VanStop,
    stations: dict[str, StationRuntime],
    battery_swapping: bool,
) -> None:
    """Apply swap, dropoff, and pickup operations while conserving scooters."""
    st = stations[stop.station_id]

    if battery_swapping and stop.swap_batteries:
        st.scooters = [100.0 if b < SWAP_THRESHOLD_BATTERY else b for b in st.scooters]
        van.scooters = [100.0 if b < SWAP_THRESHOLD_BATTERY else b for b in van.scooters]

    if stop.dropoff > 0 and van.scooters:
        free_docks = st.spec.capacity - len(st.scooters)
        if st.spec.zone_type == "service_hub":
            van.scooters.sort()
            n_drop = min(stop.dropoff, len(van.scooters), free_docks)
            st.scooters.extend(van.scooters[:n_drop])
            van.scooters = van.scooters[n_drop:]
        else:
            usable = sorted(
                (b for b in van.scooters if b >= MIN_USABLE_BATTERY), reverse=True
            )
            depleted = [b for b in van.scooters if b < MIN_USABLE_BATTERY]
            n_drop = min(stop.dropoff, len(usable), free_docks)
            st.scooters.extend(usable[:n_drop])
            van.scooters = usable[n_drop:] + depleted

    if stop.pickup_depleted > 0 and st.spec.zone_type != "service_hub":
        free_space = van.spec.capacity - len(van.scooters)
        low = sorted(b for b in st.scooters if b < 25.0)
        other = [b for b in st.scooters if b >= 25.0]
        n_pick = min(stop.pickup_depleted, len(low), free_space)
        van.scooters.extend(low[:n_pick])
        st.scooters = low[n_pick:] + other

    if stop.pickup > 0:
        free_space = van.spec.capacity - len(van.scooters)
        usable = sorted(
            (b for b in st.scooters if b >= MIN_USABLE_BATTERY), reverse=True
        )
        depleted = [b for b in st.scooters if b < MIN_USABLE_BATTERY]
        n_pick = min(stop.pickup, len(usable), free_space)
        van.scooters.extend(usable[:n_pick])
        st.scooters = usable[n_pick:] + depleted


def build_state_view(
    tick: int,
    stations: dict[str, StationRuntime],
    vans: dict[str, VanRuntime],
    config: SimulationConfig,
) -> SimulationStateView:
    """Create immutable state snapshot passed to optimizers."""
    st_views = {
        sid: StationView(
            station_id=sid,
            zone_type=st.spec.zone_type,
            x=st.spec.x,
            y=st.spec.y,
            capacity=st.spec.capacity,
            scooters=tuple(st.scooters),
            usable_count=sum(1 for b in st.scooters if b >= MIN_USABLE_BATTERY),
            depleted_count=sum(1 for b in st.scooters if b < MIN_USABLE_BATTERY),
        )
        for sid, st in stations.items()
    }
    van_views = {
        vid: VanView(
            van_id=vid,
            current_station_id=v.current_station_id,
            x=v.x,
            y=v.y,
            capacity=v.spec.capacity,
            speed_kmh=v.spec.speed_kmh,
            scooters=tuple(v.scooters),
            usable_count=sum(1 for b in v.scooters if b >= MIN_USABLE_BATTERY),
            depleted_count=sum(1 for b in v.scooters if b < MIN_USABLE_BATTERY),
            remaining_route_len=len(v.route_queue),
            is_in_transit=v.leg_dist_remaining > 1e-9,
        )
        for vid, v in vans.items()
    }
    return SimulationStateView(
        tick=tick,
        phase=get_phase(tick),
        stations=st_views,
        vans=van_views,
        surge_events=tuple(config.surge_events),
    )


def verify_invariants(
    stations: dict[str, StationRuntime],
    vans: dict[str, VanRuntime],
    expected_total: int,
    tick: int,
) -> None:
    """Assert strict conservation, capacity, and battery invariants."""
    st_total = sum(len(st.scooters) for st in stations.values())
    van_total = sum(len(v.scooters) for v in vans.values())
    if st_total + van_total != expected_total:
        raise AssertionError(
            f"Scooter conservation violated at tick {tick}: "
            f"{st_total + van_total} != {expected_total}"
        )
    for st in stations.values():
        if not (0 <= len(st.scooters) <= st.spec.capacity):
            raise AssertionError(f"Station {st.spec.id} capacity violated at tick {tick}")
        for b in st.scooters:
            if not (0.0 <= b <= 100.0):
                raise AssertionError(f"Battery out of range at station {st.spec.id}: {b}")
    for v in vans.values():
        if not (0 <= len(v.scooters) <= v.spec.capacity):
            raise AssertionError(f"Van {v.spec.id} capacity violated at tick {tick}")
        for b in v.scooters:
            if not (0.0 <= b <= 100.0):
                raise AssertionError(f"Battery out of range in van {v.spec.id}: {b}")


def build_tick_snapshot(
    tick: int,
    stations: dict[str, StationRuntime],
    vans: dict[str, VanRuntime],
    served_by_st: dict[str, int],
    unmet_by_st: dict[str, int],
    cum_served: int,
    cum_unmet: int,
) -> TickSnapshot:
    """Serialize current runtime state into a validated TickSnapshot."""
    st_snaps: list[StationSnapshot] = []
    for sid, st in stations.items():
        cnt = len(st.scooters)
        usable = sum(1 for b in st.scooters if b >= MIN_USABLE_BATTERY)
        st_snaps.append(
            StationSnapshot(
                station_id=sid,
                scooter_count=cnt,
                usable_scooters=usable,
                depleted_scooters=cnt - usable,
                avg_battery=round(sum(st.scooters) / cnt, 2) if cnt else 0.0,
                min_battery=round(min(st.scooters), 2) if cnt else 0.0,
                max_battery=round(max(st.scooters), 2) if cnt else 0.0,
                served_this_tick=served_by_st[sid],
                unmet_this_tick=unmet_by_st[sid],
            )
        )
    van_snaps: list[VanSnapshot] = []
    for vid, v in vans.items():
        load = len(v.scooters)
        van_snaps.append(
            VanSnapshot(
                van_id=vid,
                x=round(v.x, 3),
                y=round(v.y, 3),
                current_station_id=v.current_station_id,
                target_station_id=v.route_queue[0].station_id if v.route_queue else None,
                load=load,
                capacity=v.spec.capacity,
                avg_battery=round(sum(v.scooters) / load, 2) if load else 0.0,
                min_battery=round(min(v.scooters), 2) if load else 0.0,
                max_battery=round(max(v.scooters), 2) if load else 0.0,
                distance_km=round(v.total_distance_km, 3),
                status=v.status,
            )
        )
    total_scooters = sum(s.scooter_count for s in st_snaps) + sum(v.load for v in van_snaps)
    return TickSnapshot(
        tick=tick,
        time_label=tick_to_time_label(tick),
        phase=get_phase(tick),
        stations=st_snaps,
        vans=van_snaps,
        served_this_tick=sum(served_by_st.values()),
        unmet_this_tick=sum(unmet_by_st.values()),
        cumulative_served=cum_served,
        cumulative_unmet=cum_unmet,
        cumulative_van_km=round(sum(v.total_distance_km for v in vans.values()), 3),
        total_scooters=total_scooters,
    )
