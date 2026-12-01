"""Preset zone names and scenario parameters for benchmark generation."""

from __future__ import annotations

from dataclasses import dataclass

from core.schemas import ZoneType

ZONE_NAMES: dict[ZoneType, list[str]] = {
    "residential": [
        "Oakwood", "Maple Heights", "Riverside", "Pinecrest", "Sunset Park",
        "Willow Creek", "Meadowbrook", "Cedar Hills", "Northgate", "Eastview",
        "Greenfield", "Lakeside", "Birchwood", "Fairview", "Hilltop",
        "Elmwood", "Brookside", "Parkview",
    ],
    "business": [
        "Financial Plaza", "Tech Tower", "Commerce Hub", "Innovation Sq",
        "Civic Center", "Enterprise Park", "Exchange District", "Metro Plaza",
        "Foundry Row", "Venture Court", "Capital Mall", "Tower Quarter",
    ],
    "leisure": [
        "Botanical Garden", "Harbor Walk", "Arts District", "Old Town",
        "Arena Promenade", "Cinema Row", "Riverside Pier", "Music Quarter",
        "Central Park", "Night Market",
    ],
    "transit_hub": [
        "Central Station", "North Terminal", "West Interchange", "East Metro",
        "South Rail Hub", "Airport Express", "Union Junction", "Ring Transit",
    ],
    "service_hub": [
        "Main Depot", "North Service Hub", "South Service Hub",
    ],
}


@dataclass(frozen=True)
class BenchmarkPreset:
    """Parameters defining a reproducible city benchmark scenario."""

    name: str
    zone_counts: dict[ZoneType, int]
    total_scooters: int
    num_vans: int
    van_capacity: int
    van_speed_kmh: float
    map_size_km: float
    base_demand_scale: float
    description: str
    seed: int


DEFAULT_PRESETS: tuple[BenchmarkPreset, ...] = (
    BenchmarkPreset(
        name="easy",
        zone_counts={
            "residential": 3,
            "business": 2,
            "leisure": 2,
            "transit_hub": 2,
            "service_hub": 1,
        },
        total_scooters=40,
        num_vans=1,
        van_capacity=12,
        van_speed_kmh=28.0,
        map_size_km=6.0,
        base_demand_scale=0.95,
        description="Compact 10-station town with 40 scooters and 1 rebalancing van.",
        seed=101,
    ),
    BenchmarkPreset(
        name="medium",
        zone_counts={
            "residential": 8,
            "business": 6,
            "leisure": 5,
            "transit_hub": 4,
            "service_hub": 2,
        },
        total_scooters=150,
        num_vans=3,
        van_capacity=16,
        van_speed_kmh=30.0,
        map_size_km=9.5,
        base_demand_scale=1.10,
        description="Mid-size 25-station city with 150 scooters and 3 rebalancing vans.",
        seed=202,
    ),
    BenchmarkPreset(
        name="hard",
        zone_counts={
            "residential": 17,
            "business": 12,
            "leisure": 10,
            "transit_hub": 8,
            "service_hub": 3,
        },
        total_scooters=400,
        num_vans=5,
        van_capacity=20,
        van_speed_kmh=32.0,
        map_size_km=13.0,
        base_demand_scale=1.25,
        description="Large 50-station metro with 400 scooters and 5 rebalancing vans.",
        seed=303,
    ),
)
