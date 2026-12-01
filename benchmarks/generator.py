"""Deterministic generator for easy, medium, and hard city benchmark scenarios."""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np

from benchmarks.presets import DEFAULT_PRESETS, ZONE_NAMES, BenchmarkPreset
from core.schemas import Edge, Scenario, Station, Van, ZoneType


def _zone_radius_range(zone: ZoneType, map_size: float) -> tuple[float, float]:
    half = map_size * 0.5
    if zone == "business":
        return 0.08 * half, 0.36 * half
    if zone == "leisure":
        return 0.22 * half, 0.52 * half
    if zone == "transit_hub":
        return 0.32 * half, 0.62 * half
    if zone == "service_hub":
        return 0.40 * half, 0.65 * half
    return 0.58 * half, 0.94 * half


def _build_connected_edges(
    stations: list[Station],
    rng: np.random.Generator,
    k_neighbors: int = 3,
) -> list[Edge]:
    """Build an undirected connected road graph with admissible road distances."""
    n = len(stations)
    coords = np.array([(s.x, s.y) for s in stations], dtype=np.float64)
    dist_mat = np.zeros((n, n), dtype=np.float64)
    for i in range(n):
        for j in range(i + 1, n):
            d = float(math.hypot(coords[i, 0] - coords[j, 0], coords[i, 1] - coords[j, 1]))
            dist_mat[i, j] = d
            dist_mat[j, i] = d

    edge_pairs: set[tuple[int, int]] = set()
    in_tree = {0}
    while len(in_tree) < n:
        best_u, best_v, best_d = -1, -1, math.inf
        for u in in_tree:
            for v in range(n):
                if v not in in_tree and dist_mat[u, v] < best_d:
                    best_u, best_v, best_d = u, v, dist_mat[u, v]
        a, b = (best_u, best_v) if best_u < best_v else (best_v, best_u)
        edge_pairs.add((a, b))
        in_tree.add(best_v)

    for i in range(n):
        order = np.argsort(dist_mat[i])
        added = 0
        for j_val in order:
            j = int(j_val)
            if j == i:
                continue
            a, b = (i, j) if i < j else (j, i)
            edge_pairs.add((a, b))
            added += 1
            if added >= k_neighbors:
                break

    edges: list[Edge] = []
    for a, b in sorted(edge_pairs):
        euclid = max(0.05, dist_mat[a, b])
        road_factor = float(rng.uniform(1.08, 1.32))
        road_dist = round(euclid * road_factor, 3)
        edges.append(
            Edge(
                source=stations[a].id,
                target=stations[b].id,
                distance_km=max(road_dist, round(euclid + 0.005, 3)),
            )
        )
    return edges


def _distribute_scooters(
    zones: list[ZoneType],
    capacities: list[int],
    total_scooters: int,
    rng: np.random.Generator,
) -> list[int]:
    """Assign initial midnight scooter counts summing strictly to total_scooters."""
    zone_init_weight: dict[ZoneType, float] = {
        "residential": 0.45,
        "business": 1.35,
        "leisure": 1.60,
        "transit_hub": 1.25,
        "service_hub": 0.35,
    }
    weights = np.array(
        [zone_init_weight[z] * rng.uniform(0.85, 1.15) for z in zones],
        dtype=np.float64,
    )
    weights /= weights.sum()
    counts = np.floor(weights * total_scooters).astype(int)
    for i in range(len(counts)):
        counts[i] = min(int(counts[i]), capacities[i])

    remaining = total_scooters - int(counts.sum())
    order = np.argsort(-weights)
    while remaining > 0:
        progressed = False
        for idx in order:
            i = int(idx)
            if counts[i] < capacities[i]:
                counts[i] += 1
                remaining -= 1
                progressed = True
                if remaining == 0:
                    break
        if not progressed:
            raise ValueError("Total station capacity is smaller than total_scooters")
    return [int(c) for c in counts]


def generate_scenario(preset: BenchmarkPreset) -> Scenario:
    """Deterministically generate a complete city Scenario from a preset."""
    rng = np.random.default_rng(preset.seed)
    center = preset.map_size_km * 0.5

    zones: list[ZoneType] = []
    for z in ("residential", "business", "leisure", "transit_hub", "service_hub"):
        zones.extend([z] * preset.zone_counts[z])

    num_stations = len(zones)
    non_service = num_stations - preset.zone_counts["service_hub"]
    avg_scooters_per_active = preset.total_scooters / max(1, non_service)

    capacities: list[int] = []
    for z in zones:
        if z == "service_hub":
            capacities.append(max(24, int(math.ceil(preset.total_scooters * 0.65))))
        elif z in ("transit_hub", "business"):
            capacities.append(max(8, int(round(avg_scooters_per_active * 2.4))))
        else:
            capacities.append(max(7, int(round(avg_scooters_per_active * 2.0))))

    initial_counts = _distribute_scooters(zones, capacities, preset.total_scooters, rng)
    zone_counters: dict[ZoneType, int] = {
        "residential": 0,
        "business": 0,
        "leisure": 0,
        "transit_hub": 0,
        "service_hub": 0,
    }
    stations: list[Station] = []
    for idx, z in enumerate(zones):
        z_idx = zone_counters[z]
        zone_counters[z] += 1
        r_min, r_max = _zone_radius_range(z, preset.map_size_km)
        angle = (2.0 * math.pi * z_idx) / max(1, preset.zone_counts[z]) + float(
            rng.uniform(-0.35, 0.35)
        )
        radius = float(rng.uniform(r_min, r_max))
        x = round(
            float(np.clip(center + radius * math.cos(angle), 0.3, preset.map_size_km - 0.3)), 3
        )
        y = round(
            float(np.clip(center + radius * math.sin(angle), 0.3, preset.map_size_km - 0.3)), 3
        )
        names_pool = ZONE_NAMES[z]
        label = (
            names_pool[z_idx]
            if z_idx < len(names_pool)
            else f"{z.replace('_', ' ').title()} {z_idx + 1}"
        )
        stations.append(
            Station(
                id=f"S{idx + 1:02d}",
                name=label,
                x=x,
                y=y,
                zone_type=z,
                capacity=capacities[idx],
                initial_scooters=initial_counts[idx],
            )
        )

    edges = _build_connected_edges(stations, rng, k_neighbors=3 if num_stations <= 25 else 4)
    start_pool = [s.id for s in stations if s.zone_type == "service_hub"] + [
        s.id for s in stations if s.zone_type == "transit_hub"
    ]
    vans = [
        Van(
            id=f"V{i + 1}",
            start_station_id=start_pool[i % len(start_pool)],
            capacity=preset.van_capacity,
            speed_kmh=preset.van_speed_kmh,
        )
        for i in range(preset.num_vans)
    ]
    return Scenario(
        name=preset.name,
        description=preset.description,
        stations=stations,
        edges=edges,
        vans=vans,
        base_demand_scale=preset.base_demand_scale,
    )


def generate_default_benchmarks(output_dir: Path | None = None) -> dict[str, Scenario]:
    """Generate and persist easy.json, medium.json, and hard.json."""
    target_dir = output_dir or Path(__file__).resolve().parent
    target_dir.mkdir(parents=True, exist_ok=True)
    scenarios: dict[str, Scenario] = {}
    for preset in DEFAULT_PRESETS:
        sc = generate_scenario(preset)
        (target_dir / f"{sc.name}.json").write_text(
            sc.model_dump_json(indent=2) + "\n", encoding="utf-8"
        )
        scenarios[sc.name] = sc
    return scenarios


if __name__ == "__main__":
    generated = generate_default_benchmarks()
    for name, sc in generated.items():
        total = sum(s.initial_scooters for s in sc.stations)
        print(
            f"Generated {name}.json: {len(sc.stations)} stations, "
            f"{len(sc.edges)} edges, {total} scooters, {len(sc.vans)} vans"
        )
