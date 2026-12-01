"""Baseline optimizers: NoRebalancingOptimizer and myopic GreedyOptimizer."""

from __future__ import annotations

from algorithms.astar import AStarRouter
from algorithms.base import BaseOptimizer, SimulationStateView
from core.schemas import AlgorithmName, Scenario, SimulationConfig, VanStop


class NoRebalancingOptimizer(BaseOptimizer):
    """Baseline with zero van movement (measures unmitigated imbalance)."""

    name: AlgorithmName = "none"

    def plan(self, state: SimulationStateView) -> dict[str, list[VanStop]]:
        """Issue no van actions."""
        return {}


class GreedyOptimizer(BaseOptimizer):
    """Myopic reactive nearest-pair baseline without multi-stop lookahead."""

    name: AlgorithmName = "greedy"

    def __init__(
        self,
        scenario: Scenario,
        config: SimulationConfig,
        seed: int = 42,
        router: AStarRouter | None = None,
    ) -> None:
        super().__init__(scenario, config, seed)
        self.router = router or AStarRouter(scenario)
        self.router.precompute_all_pairs()

    def plan(self, state: SimulationStateView) -> dict[str, list[VanStop]]:
        """Dispatch idle vans reactively to immediate shortages or depleted stations."""
        plans: dict[str, list[VanStop]] = {}
        claimed_targets: set[str] = set()
        claimed_sources: set[str] = set()

        service_hubs = [
            sid for sid, st in state.stations.items() if st.zone_type == "service_hub"
        ]

        for vid in sorted(state.vans.keys()):
            van = state.vans[vid]
            if van.remaining_route_len > 0 or van.is_in_transit:
                continue

            # 1. If depot-charging mode and carrying depleted scooters, deliver to service hub.
            if not self.config.battery_swapping and van.depleted_count >= 3 and service_hubs:
                hub = min(
                    service_hubs,
                    key=lambda sh: self.router.shortest_distance(van.current_station_id, sh),
                )
                plans[vid] = [
                    VanStop(
                        station_id=hub,
                        dropoff=van.depleted_count,
                        pickup=min(van.capacity, state.stations[hub].usable_count),
                    )
                ]
                continue

            # 2. If van already carries usable scooters, drop off at most starved station.
            if van.usable_count >= 2:
                starved = self._find_starved_station(state, van.current_station_id, claimed_targets)
                if starved is not None:
                    claimed_targets.add(starved)
                    st = state.stations[starved]
                    need = max(1, min(van.usable_count, st.capacity - len(st.scooters), 5))
                    plans[vid] = [
                        VanStop(
                            station_id=starved,
                            dropoff=need,
                            swap_batteries=self.config.battery_swapping,
                        )
                    ]
                    continue

            # 3. Reactive battery maintenance if any station has several depleted scooters.
            dep_sid = self._find_depleted_station(state, van.current_station_id, claimed_targets)
            if dep_sid is not None:
                claimed_targets.add(dep_sid)
                st = state.stations[dep_sid]
                if self.config.battery_swapping:
                    plans[vid] = [VanStop(station_id=dep_sid, swap_batteries=True)]
                elif service_hubs:
                    hub = min(
                        service_hubs,
                        key=lambda sh: self.router.shortest_distance(dep_sid, sh),
                    )
                    pick_n = min(st.depleted_count, van.capacity - len(van.scooters))
                    if pick_n > 0:
                        plans[vid] = [
                            VanStop(station_id=dep_sid, pickup_depleted=pick_n),
                            VanStop(station_id=hub, dropoff=pick_n),
                        ]
                continue

            # 4. Pair one immediate surplus station with one immediate starved station.
            starved = self._find_starved_station(state, van.current_station_id, claimed_targets)
            source = self._find_surplus_station(state, van.current_station_id, claimed_sources)
            if starved is not None and source is not None and source != starved:
                claimed_targets.add(starved)
                claimed_sources.add(source)
                src_st = state.stations[source]
                dst_st = state.stations[starved]
                avail = (
                    src_st.usable_count
                    if src_st.zone_type == "service_hub"
                    else max(0, src_st.usable_count - 3)
                )
                transfer = min(
                    avail,
                    van.capacity - len(van.scooters),
                    dst_st.capacity - len(dst_st.scooters),
                    5,
                )
                if transfer > 0:
                    plans[vid] = [
                        VanStop(
                            station_id=source,
                            pickup=transfer,
                            swap_batteries=self.config.battery_swapping,
                        ),
                        VanStop(
                            station_id=starved,
                            dropoff=transfer,
                            swap_batteries=self.config.battery_swapping,
                        ),
                    ]

        return plans

    def _find_starved_station(
        self,
        state: SimulationStateView,
        from_sid: str,
        excluded: set[str],
    ) -> str | None:
        candidates = [
            st
            for sid, st in state.stations.items()
            if sid not in excluded
            and st.zone_type != "service_hub"
            and st.usable_count <= 2
            and len(st.scooters) < st.capacity
        ]
        if not candidates:
            return None
        best = min(
            candidates,
            key=lambda st: (
                st.usable_count,
                self.router.shortest_distance(from_sid, st.station_id),
                st.station_id,
            ),
        )
        return best.station_id

    def _find_surplus_station(
        self,
        state: SimulationStateView,
        from_sid: str,
        excluded: set[str],
    ) -> str | None:
        candidates = [
            st
            for sid, st in state.stations.items()
            if sid not in excluded
            and (
                (st.zone_type == "service_hub" and st.usable_count >= 2)
                or (st.zone_type != "service_hub" and st.usable_count >= 5)
            )
        ]
        if not candidates:
            return None
        best = min(
            candidates,
            key=lambda st: (
                -st.usable_count,
                self.router.shortest_distance(from_sid, st.station_id),
                st.station_id,
            ),
        )
        return best.station_id

    def _find_depleted_station(
        self,
        state: SimulationStateView,
        from_sid: str,
        excluded: set[str],
    ) -> str | None:
        candidates = [
            st
            for sid, st in state.stations.items()
            if sid not in excluded
            and st.zone_type != "service_hub"
            and st.depleted_count >= 2
        ]
        if not candidates:
            return None
        best = min(
            candidates,
            key=lambda st: (
                -st.depleted_count,
                self.router.shortest_distance(from_sid, st.station_id),
                st.station_id,
            ),
        )
        return best.station_id
