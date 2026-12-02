"""Ant Colony Optimization multi-van rebalancing optimizer (Week 11 — Swarm AI)."""

from __future__ import annotations

import math
from bisect import bisect_right

import numpy as np

from algorithms.aco_helpers import apply_ant_local_update, compute_heuristic_eta
from algorithms.astar import AStarRouter
from algorithms.base import BaseOptimizer, SimulationStateView
from algorithms.demand_mlp import DemandMLPForecaster
from algorithms.planner_utils import (
    HorizonContext,
    StopGene,
    build_horizon_context,
    evaluate_and_decode,
)
from core.schemas import AlgorithmName, ConvergencePoint, Scenario, SimulationConfig, VanStop


class AntColonyOptimizer(BaseOptimizer):
    """Rolling-horizon Ant Colony Optimization with exact P_ij and evaporation updates."""

    name: AlgorithmName = "aco"

    def __init__(
        self,
        scenario: Scenario,
        config: SimulationConfig,
        seed: int = 42,
        router: AStarRouter | None = None,
        alpha: float = 1.0,
        beta: float = 2.4,
        rho: float = 0.25,
    ) -> None:
        super().__init__(scenario, config, seed)
        self.router = router or AStarRouter(scenario)
        self.router.precompute_all_pairs()
        self.alpha = alpha
        self.beta = beta
        self.rho = rho
        self._rng = np.random.default_rng(seed)
        self._forecaster: DemandMLPForecaster | None = (
            DemandMLPForecaster(scenario, seed=seed, horizon_ticks=8)
            if config.use_mlp_forecast
            else None
        )
        self._max_stops = 5
        n_st = len(scenario.stations)
        # Larger graphs offer more transitions per ant and need a smaller rolling search.
        self._n_iters = 14 if n_st <= 12 else 8
        self._n_ants = 10 if n_st <= 12 else 8
        self._best_window_gain = -math.inf
        self._last_empty_tick = -10

    def plan(self, state: SimulationStateView) -> dict[str, list[VanStop]]:
        """Construct and optimize multi-van rebalancing tours for idle vans via ACO."""
        surge_now = any(ev.tick == state.tick for ev in state.surge_events)
        if surge_now:
            target_vans = sorted(state.vans.keys())
        else:
            target_vans = sorted(
                vid
                for vid, v in state.vans.items()
                if v.remaining_route_len == 0 and not v.is_in_transit
            )
            if not target_vans or state.tick - self._last_empty_tick < 2:
                return {}

        ctx = build_horizon_context(
            self.scenario, self.config, state, self._forecaster, horizon_ticks=8
        )
        if not ctx.candidate_stations:
            self._last_empty_tick = state.tick
            return {}

        nodes = sorted(
            set(ctx.candidate_stations)
            | {state.vans[vid].current_station_id for vid in target_vans}
        )
        node_idx = {sid: i for i, sid in enumerate(nodes)}
        tau = np.ones((len(nodes), len(nodes)), dtype=np.float64)
        depleted = {sid: float(st.depleted_count) for sid, st in state.stations.items()}
        low = {
            sid: float(sum(1 for b in st.scooters if 15.0 <= b < 22.0))
            for sid, st in state.stations.items()
        }

        best_score = 0.0
        best_routes: dict[str, list[StopGene]] = {vid: [] for vid in target_vans}
        best_decoded: dict[str, list[VanStop]] = {vid: [] for vid in target_vans}
        first_iter_best: float | None = None
        window_trace: list[ConvergencePoint] = []

        for it in range(self._n_iters):
            ant_solutions: list[tuple[float, dict[str, list[StopGene]]]] = []
            iter_best_score = -math.inf

            trails = (tau**self.alpha).tolist()
            for _ in range(self._n_ants):
                routes = self._construct_ant_routes(
                    target_vans, state, ctx, node_idx, trails, depleted, low
                )
                score, decoded = evaluate_and_decode(
                    routes, state, ctx, self.router, self.config.battery_swapping, target_vans
                )
                ant_solutions.append((score, routes))
                if score > iter_best_score:
                    iter_best_score = score
                if score > best_score:
                    best_score = score
                    best_routes = routes
                    best_decoded = decoded

            if first_iter_best is None:
                first_iter_best = iter_best_score

            # Exact pheromone update: tau(t+1) = (1 - rho) * tau(t) + sum(delta_tau)
            self._update_pheromones(tau, node_idx, state, ant_solutions, best_routes, best_score)
            window_trace.append(
                ConvergencePoint(
                    iteration=it,
                    best_score=round(best_score, 3),
                    current_score=round(iter_best_score, 3),
                )
            )

        gain = best_score - (first_iter_best if first_iter_best is not None else 0.0)
        if gain > self._best_window_gain or not self._convergence_history:
            self._best_window_gain = gain
            self._convergence_history = window_trace

        if not any(best_decoded.values()):
            self._last_empty_tick = state.tick
            return {}
        return best_decoded

    def _construct_ant_routes(
        self,
        van_ids: list[str],
        state: SimulationStateView,
        ctx: HorizonContext,
        node_idx: dict[str, int],
        trails: list[list[float]],
        depleted: dict[str, float],
        low: dict[str, float],
    ) -> dict[str, list[StopGene]]:
        """Sample coordinated multi-van tours using P_ij = (tau^a * eta^b) / Z."""
        rem_def = dict(ctx.deficit)
        rem_sur = dict(ctx.surplus)
        rem_dep = depleted.copy()
        rem_low = low.copy()

        routes: dict[str, list[StopGene]] = {}
        for vid in van_ids:
            van = state.vans[vid]
            curr_sid = van.current_station_id
            v_use = van.usable_count
            v_dep = van.depleted_count
            seq: list[StopGene] = []
            visited: set[str] = set()

            for _ in range(self._max_stops):
                trail = trails[node_idx[curr_sid]]
                cands: list[str] = []
                cumulative: list[float] = []
                total = 0.0
                for sid in ctx.candidate_stations:
                    if sid in visited:
                        continue
                    eta = compute_heuristic_eta(
                        curr_sid, sid, v_use, v_dep, van.capacity, state, self.router,
                        self.config.battery_swapping, rem_def, rem_sur, rem_dep, rem_low,
                    )
                    if eta <= 0.0:
                        continue
                    cands.append(sid)
                    total += trail[node_idx[sid]] * eta**self.beta
                    cumulative.append(total)

                if total <= 0.0:
                    break
                index = bisect_right(cumulative, self._rng.random() * total)
                chosen = cands[min(index, len(cands) - 1)]
                seq.append(StopGene(chosen, 1.0))
                visited.add(chosen)
                curr_sid = chosen
                v_use, v_dep = apply_ant_local_update(
                    chosen, v_use, v_dep, van.capacity, state, self.config.battery_swapping,
                    rem_def, rem_sur, rem_dep, rem_low,
                )

            routes[vid] = seq
        return routes

    def _update_pheromones(
        self,
        tau: np.ndarray,
        node_idx: dict[str, int],
        state: SimulationStateView,
        ant_solutions: list[tuple[float, dict[str, list[StopGene]]]],
        best_routes: dict[str, list[StopGene]],
        best_score: float,
    ) -> None:
        """Apply evaporation (1 - rho) and deposit delta_tau from ants + global best."""
        tau *= 1.0 - self.rho
        norm_denom = abs(best_score) + 40.0
        ranked = sorted(ant_solutions, key=lambda item: item[0], reverse=True)
        for score, routes in ranked[: max(3, len(ranked) // 2)]:
            if score > 0.0:
                self._deposit(tau, node_idx, state, routes, 1.2 * score / norm_denom)
        if best_score > 0.0:
            self._deposit(tau, node_idx, state, best_routes, 2.0 * best_score / norm_denom)
        np.clip(tau, 0.1, 10.0, out=tau)

    @staticmethod
    def _deposit(
        tau: np.ndarray,
        node_idx: dict[str, int],
        state: SimulationStateView,
        routes: dict[str, list[StopGene]],
        delta: float,
    ) -> None:
        for vid, genes in routes.items():
            prev = state.vans[vid].current_station_id
            for gene in genes:
                tau[node_idx[prev], node_idx[gene.station_id]] += delta
                prev = gene.station_id
