"""Discrete-time 96-tick e-scooter rebalancing simulation engine."""

from __future__ import annotations

import time

import numpy as np

from algorithms.astar import AStarRouter
from algorithms.base import BaseOptimizer
from core import sim_state
from core.demand import NUM_TICKS, generate_demand_schedule
from core.metrics import build_metrics
from core.schemas import Scenario, SimulationConfig, SimulationResult, TickSnapshot, VanStop
from core.sim_state import StationRuntime, VanRuntime


class Simulator:
    """Runs deterministic 24-hour (96-tick) simulations with strict invariants."""

    def __init__(self, scenario: Scenario, router: AStarRouter | None = None) -> None:
        self.scenario = scenario
        self.router = router or AStarRouter(scenario)
        self.router.precompute_all_pairs()

    def run(self, optimizer: BaseOptimizer, config: SimulationConfig) -> SimulationResult:
        """Execute a complete 96-tick simulation and return snapshots and metrics."""
        t0 = time.perf_counter()
        stations = self._init_stations(config.seed)
        vans = self._init_vans()
        initial_total = sum(len(st.scooters) for st in stations.values())
        demand_schedule = generate_demand_schedule(
            self.scenario,
            seed=config.seed,
            is_weekend=config.is_weekend,
            surge_events=config.surge_events,
        )

        snapshots: list[TickSnapshot] = []
        cum_served = 0
        cum_unmet = 0

        for tick in range(NUM_TICKS):
            self._charge_service_hubs(stations)
            state_view = sim_state.build_state_view(tick, stations, vans, config)
            new_plans = optimizer.plan(state_view)
            self._apply_plans(vans, new_plans)
            self._advance_vans(vans, stations, config.battery_swapping)
            served_by_st, unmet_by_st = self._process_trips(demand_schedule[tick], stations)

            cum_served += sum(served_by_st.values())
            cum_unmet += sum(unmet_by_st.values())

            sim_state.verify_invariants(stations, vans, initial_total, tick)
            snapshots.append(
                sim_state.build_tick_snapshot(
                    tick, stations, vans, served_by_st, unmet_by_st, cum_served, cum_unmet
                )
            )

        depleted_end = sum(
            1 for st in stations.values() for b in st.scooters if b < sim_state.MIN_USABLE_BATTERY
        ) + sum(
            1 for v in vans.values() for b in v.scooters if b < sim_state.MIN_USABLE_BATTERY
        )
        total_van_km = sum(v.total_distance_km for v in vans.values())
        metrics = build_metrics(
            served_trips=cum_served,
            unmet_demand=cum_unmet,
            van_distance_km=total_van_km,
            depleted_scooters_end=depleted_end,
            runtime_sec=time.perf_counter() - t0,
        )
        return SimulationResult(
            scenario_name=self.scenario.name,
            config=config,
            metrics=metrics,
            snapshots=snapshots,
            convergence_history=optimizer.get_convergence_history(),
            scenario=self.scenario,
        )

    def _init_stations(self, seed: int) -> dict[str, StationRuntime]:
        rng = np.random.default_rng(seed + 9973)
        stations: dict[str, StationRuntime] = {}
        for spec in self.scenario.stations:
            low_mask = rng.random(spec.initial_scooters) < 0.16
            vals = np.where(
                low_mask,
                rng.uniform(8.0, 22.0, spec.initial_scooters),
                rng.uniform(45.0, 95.0, spec.initial_scooters),
            )
            stations[spec.id] = StationRuntime(
                spec=spec, scooters=[round(float(v), 2) for v in vals]
            )
        return stations

    def _init_vans(self) -> dict[str, VanRuntime]:
        vans: dict[str, VanRuntime] = {}
        for spec in self.scenario.vans:
            x, y = self.router.station_coords(spec.start_station_id)
            vans[spec.id] = VanRuntime(
                spec=spec, current_station_id=spec.start_station_id,
                x=x, y=y, leg_from_id=spec.start_station_id,
            )
        return vans

    @staticmethod
    def _charge_service_hubs(stations: dict[str, StationRuntime]) -> None:
        for st in stations.values():
            if st.spec.zone_type == "service_hub":
                st.scooters = [
                    min(100.0, b + sim_state.DEPOT_CHARGE_PER_TICK) for b in st.scooters
                ]

    @staticmethod
    def _apply_plans(
        vans: dict[str, VanRuntime],
        new_plans: dict[str, list[VanStop]],
    ) -> None:
        for van_id, stops in new_plans.items():
            if van_id not in vans:
                continue
            van = vans[van_id]
            van.route_queue = list(stops)
            if van.leg_dist_remaining > 1e-9 and van.leg_nodes:
                van.leg_nodes = [van.leg_nodes[0]]
            else:
                van.leg_nodes = []

    def _advance_vans(
        self,
        vans: dict[str, VanRuntime],
        stations: dict[str, StationRuntime],
        battery_swapping: bool,
    ) -> None:
        for van in vans.values():
            time_left = sim_state.TICK_HOURS
            did_action = False
            while time_left > 1e-9 and van.route_queue:
                target_stop = van.route_queue[0]
                if (
                    van.leg_dist_remaining <= 1e-9
                    and van.current_station_id == target_stop.station_id
                ):
                    sim_state.execute_van_stop(van, target_stop, stations, battery_swapping)
                    van.route_queue.pop(0)
                    van.status = "servicing"
                    did_action = True
                    time_left = max(0.0, time_left - sim_state.SERVICE_HOURS)
                    continue

                if van.leg_dist_remaining <= 1e-9:
                    if not van.leg_nodes or van.leg_nodes[-1] != target_stop.station_id:
                        path, _ = self.router.shortest_path(
                            van.current_station_id, target_stop.station_id
                        )
                        van.leg_nodes = path[1:]
                    if not van.leg_nodes:
                        continue
                    nxt = van.leg_nodes[0]
                    edge_d = self.router.edge_distance(van.current_station_id, nxt)
                    van.leg_from_id = van.current_station_id
                    van.leg_total_dist = edge_d
                    van.leg_dist_remaining = edge_d

                max_dist = van.spec.speed_kmh * time_left
                if max_dist >= van.leg_dist_remaining:
                    d_traveled = van.leg_dist_remaining
                    van.total_distance_km += d_traveled
                    time_left -= d_traveled / van.spec.speed_kmh
                    arrived = van.leg_nodes.pop(0)
                    van.current_station_id = arrived
                    van.x, van.y = self.router.station_coords(arrived)
                    van.leg_dist_remaining = 0.0
                    van.leg_total_dist = 0.0
                    van.status = "moving"
                    did_action = True
                else:
                    van.total_distance_km += max_dist
                    van.leg_dist_remaining -= max_dist
                    frac = 1.0 - (van.leg_dist_remaining / max(1e-9, van.leg_total_dist))
                    x0, y0 = self.router.station_coords(van.leg_from_id)
                    x1, y1 = self.router.station_coords(van.leg_nodes[0])
                    van.x = x0 + frac * (x1 - x0)
                    van.y = y0 + frac * (y1 - y0)
                    van.status = "moving"
                    did_action = True
                    time_left = 0.0

            if not did_action and not van.route_queue:
                van.status = "idle"

    def _process_trips(
        self,
        trips: list[tuple[str, str]],
        stations: dict[str, StationRuntime],
    ) -> tuple[dict[str, int], dict[str, int]]:
        served: dict[str, int] = {sid: 0 for sid in stations}
        unmet: dict[str, int] = {sid: 0 for sid in stations}

        for origin_id, dest_id in trips:
            origin = stations[origin_id]
            best_idx = -1
            best_bat = -1.0
            for idx, b in enumerate(origin.scooters):
                if b >= sim_state.MIN_USABLE_BATTERY and b > best_bat:
                    best_bat = b
                    best_idx = idx

            if best_idx < 0:
                unmet[origin_id] += 1
                continue

            battery = origin.scooters.pop(best_idx)
            target_id = dest_id
            if len(stations[target_id].scooters) >= stations[target_id].spec.capacity:
                target_id = self._nearest_available_station(dest_id, stations)

            dist = self.router.shortest_distance(origin_id, target_id)
            new_bat = max(0.0, min(100.0, battery - sim_state.BATTERY_DRAIN_PER_KM * dist))
            stations[target_id].scooters.append(new_bat)
            served[origin_id] += 1

        return served, unmet

    def _nearest_available_station(
        self,
        preferred_id: str,
        stations: dict[str, StationRuntime],
    ) -> str:
        best_id = preferred_id
        best_d = float("inf")
        for sid, st in stations.items():
            if len(st.scooters) < st.spec.capacity:
                d = self.router.shortest_distance(preferred_id, sid)
                if d < best_d:
                    best_d = d
                    best_id = sid
        return best_id
