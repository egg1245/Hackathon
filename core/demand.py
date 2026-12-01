"""Time-phase definitions, expected demand model, and deterministic trip generator."""

from __future__ import annotations

import math

import numpy as np

from core.schemas import Scenario, SurgeEvent, TimePhase, ZoneType

NUM_TICKS: int = 96


def get_phase(tick: int) -> TimePhase:
    """Map tick index (0..95) to one of the 4 operational time phases."""
    t = tick % NUM_TICKS
    if 28 <= t < 40:
        return "morning"
    if 40 <= t < 68:
        return "daytime"
    if 68 <= t < 88:
        return "evening"
    return "night"


def tick_to_time_label(tick: int) -> str:
    """Format tick index (0..95) as HH:MM string."""
    t = tick % NUM_TICKS
    return f"{t // 4:02d}:{(t % 4) * 15:02d}"


def is_weekend_nightlife(tick: int, is_weekend: bool) -> bool:
    """True during 22:00-03:00 on weekends (strong leisure nightlife surge)."""
    t = tick % NUM_TICKS
    return is_weekend and (t >= 88 or t < 12)


def _zone_profiles(
    tick: int,
    is_weekend: bool,
) -> tuple[dict[ZoneType, float], dict[ZoneType, float]]:
    """Return (origin_rate_per_station, destination_zone_weight) for a tick."""
    t = tick % NUM_TICKS
    phase = get_phase(t)

    if phase == "morning":
        # Smooth peak around 08:30 (tick 34)
        wave = 0.8 + 0.4 * math.sin(math.pi * (t - 28) / 12.0)
        origins: dict[ZoneType, float] = {
            "residential": 1.60 * wave,
            "transit_hub": 0.80 * wave,
            "business": 0.18 * wave,
            "leisure": 0.15 * wave,
            "service_hub": 0.0,
        }
        dests: dict[ZoneType, float] = {
            "business": 0.48,
            "transit_hub": 0.42,
            "leisure": 0.07,
            "residential": 0.03,
            "service_hub": 0.0,
        }
        return origins, dests

    if phase == "daytime":
        wave = 0.85 + 0.3 * math.sin(math.pi * (t - 40) / 28.0)
        origins = {
            "business": 0.90 * wave,
            "leisure": 0.95 * wave,
            "transit_hub": 0.65 * wave,
            "residential": 0.25 * wave,
            "service_hub": 0.0,
        }
        dests = {
            "business": 0.38,
            "leisure": 0.42,
            "transit_hub": 0.15,
            "residential": 0.05,
            "service_hub": 0.0,
        }
        return origins, dests

    if phase == "evening":
        wave = 0.8 + 0.4 * math.sin(math.pi * (t - 68) / 20.0)
        origins = {
            "business": 1.50 * wave,
            "transit_hub": 0.85 * wave,
            "leisure": 0.70 * wave,
            "residential": 0.20 * wave,
            "service_hub": 0.0,
        }
        dests = {
            "residential": 0.44,
            "leisure": 0.34,
            "transit_hub": 0.18,
            "business": 0.04,
            "service_hub": 0.0,
        }
        return origins, dests

    if is_weekend_nightlife(t, is_weekend):
        origins = {
            "leisure": 1.85,
            "transit_hub": 0.65,
            "residential": 0.25,
            "business": 0.10,
            "service_hub": 0.0,
        }
        dests = {
            "leisure": 0.50,
            "residential": 0.32,
            "transit_hub": 0.15,
            "business": 0.03,
            "service_hub": 0.0,
        }
        return origins, dests

    # Quiet night (weekday 22:00-07:00 or weekend 03:00-07:00)
    origins = {
        "residential": 0.08,
        "business": 0.05,
        "leisure": 0.10,
        "transit_hub": 0.08,
        "service_hub": 0.0,
    }
    dests = {
        "residential": 0.40,
        "transit_hub": 0.30,
        "leisure": 0.20,
        "business": 0.10,
        "service_hub": 0.0,
    }
    return origins, dests


def expected_station_flows(
    scenario: Scenario,
    tick: int,
    is_weekend: bool,
    surge_events: tuple[SurgeEvent, ...] | list[SurgeEvent] = (),
) -> tuple[dict[str, float], dict[str, float]]:
    """Compute expected (outbound, inbound) trips per station for one tick."""
    origins_profile, dests_profile = _zone_profiles(tick, is_weekend)
    active_stations = [s for s in scenario.stations if s.zone_type != "service_hub"]
    avg_cap = (
        sum(s.capacity for s in active_stations) / len(active_stations)
        if active_stations
        else 1.0
    )

    outbound: dict[str, float] = {s.id: 0.0 for s in scenario.stations}
    dest_weight: dict[str, float] = {s.id: 0.0 for s in scenario.stations}

    for s in active_stations:
        cap_factor = 0.75 + 0.25 * (s.capacity / max(1.0, avg_cap))
        outbound[s.id] = (
            origins_profile[s.zone_type] * scenario.base_demand_scale * cap_factor
        )
        dest_weight[s.id] = dests_profile[s.zone_type] * cap_factor

    for event in surge_events:
        if event.tick == tick and event.station_id in outbound:
            outbound[event.station_id] += float(event.extra_demand)

    total_out = sum(outbound.values())
    total_dest_w = sum(dest_weight.values())

    inbound: dict[str, float] = {s.id: 0.0 for s in scenario.stations}
    if total_out > 0.0 and total_dest_w > 0.0:
        for s in active_stations:
            # Approximate probability excluding self-loops
            share = dest_weight[s.id] / total_dest_w
            inbound[s.id] = total_out * share

    return outbound, inbound


def generate_demand_schedule(
    scenario: Scenario,
    seed: int,
    is_weekend: bool = False,
    surge_events: list[SurgeEvent] | tuple[SurgeEvent, ...] = (),
) -> list[list[tuple[str, str]]]:
    """Deterministically generate 96 ticks of (origin_id, destination_id) trips."""
    rng = np.random.default_rng(seed)
    active_stations = [s for s in scenario.stations if s.zone_type != "service_hub"]
    station_ids = [s.id for s in active_stations]
    avg_cap = (
        sum(s.capacity for s in active_stations) / len(active_stations)
        if active_stations
        else 1.0
    )

    surge_by_tick: dict[int, list[SurgeEvent]] = {}
    for ev in surge_events:
        surge_by_tick.setdefault(ev.tick, []).append(ev)

    schedule: list[list[tuple[str, str]]] = []
    for tick in range(NUM_TICKS):
        origins_profile, dests_profile = _zone_profiles(tick, is_weekend)
        base_dest_w = np.array(
            [
                dests_profile[s.zone_type] * (0.75 + 0.25 * (s.capacity / max(1.0, avg_cap)))
                for s in active_stations
            ],
            dtype=np.float64,
        )
        ticks_trips: list[tuple[str, str]] = []

        for idx, s in enumerate(active_stations):
            cap_factor = 0.75 + 0.25 * (s.capacity / max(1.0, avg_cap))
            lam = origins_profile[s.zone_type] * scenario.base_demand_scale * cap_factor
            count = int(rng.poisson(lam)) if lam > 0.0 else 0

            for ev in surge_by_tick.get(tick, ()):
                if ev.station_id == s.id:
                    count += ev.extra_demand

            if count <= 0:
                continue

            probs = base_dest_w.copy()
            probs[idx] = 0.0
            total_p = float(probs.sum())
            if total_p <= 0.0:
                probs = np.ones(len(station_ids), dtype=np.float64)
                probs[idx] = 0.0
                total_p = float(probs.sum())
            probs /= total_p

            dest_indices = rng.choice(len(station_ids), size=count, p=probs)
            for d_idx in dest_indices:
                ticks_trips.append((s.id, station_ids[int(d_idx)]))

        schedule.append(ticks_trips)

    return schedule
