"""Simulated Annealing multi-van rebalancing optimizer (Week 6 — Local Search)."""

from __future__ import annotations

import math

import numpy as np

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


class SimulatedAnnealingOptimizer(BaseOptimizer):
    """Rolling-horizon Simulated Annealing with swap, relocate, 2-opt, and scale moves."""

    name: AlgorithmName = "sa"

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
        self._rng = np.random.default_rng(seed)
        self._forecaster: DemandMLPForecaster | None = (
            DemandMLPForecaster(scenario, seed=seed, horizon_ticks=8)
            if config.use_mlp_forecast
            else None
        )
        self._max_stops = 5
        n_st = len(scenario.stations)
        self._n_iters = 200 if n_st <= 25 else 150
        self._best_window_gain = -math.inf
        self._last_empty_tick = -10

    def plan(self, state: SimulationStateView) -> dict[str, list[VanStop]]:
        """Replan idle vans using rolling-horizon Simulated Annealing."""
        surge_now = any(ev.tick == state.tick for ev in state.surge_events)
        if surge_now:
            target_vans = sorted(state.vans.keys())
        else:
            target_vans = sorted(
                vid
                for vid, v in state.vans.items()
                if v.remaining_route_len == 0 and not v.is_in_transit
            )
            if not target_vans:
                return {}
            if state.tick - self._last_empty_tick < 2:
                return {}

        ctx = build_horizon_context(
            self.scenario, self.config, state, self._forecaster, horizon_ticks=8
        )
        if not ctx.candidate_stations:
            self._last_empty_tick = state.tick
            return {}

        current_routes = self._build_initial_routes(target_vans, state, ctx)
        curr_score, curr_decoded = evaluate_and_decode(
            current_routes, state, ctx, self.router, self.config.battery_swapping, target_vans
        )
        best_score = max(curr_score, 0.0)
        best_decoded = curr_decoded if curr_score > 0.0 else {vid: [] for vid in target_vans}
        init_score = curr_score

        t_start = 50.0
        t_end = 0.5
        cooling = (t_end / t_start) ** (1.0 / max(1, self._n_iters))
        temp = t_start

        window_trace: list[ConvergencePoint] = [
            ConvergencePoint(
                iteration=0,
                best_score=round(best_score, 3),
                current_score=round(curr_score, 3),
            )
        ]

        for it in range(1, self._n_iters + 1):
            neighbor = self._propose_neighbor(current_routes, target_vans, ctx)
            nb_score, nb_decoded = evaluate_and_decode(
                neighbor, state, ctx, self.router, self.config.battery_swapping, target_vans
            )
            delta = nb_score - curr_score
            if delta >= 0.0 or float(self._rng.random()) < math.exp(delta / max(temp, 1e-6)):
                current_routes = neighbor
                curr_score = nb_score
                if curr_score > best_score:
                    best_score = curr_score
                    best_decoded = nb_decoded

            temp *= cooling
            window_trace.append(
                ConvergencePoint(
                    iteration=it,
                    best_score=round(best_score, 3),
                    current_score=round(curr_score, 3),
                )
            )

        gain = best_score - init_score
        if gain > self._best_window_gain or not self._convergence_history:
            self._best_window_gain = gain
            self._convergence_history = window_trace

        if not any(best_decoded.values()):
            self._last_empty_tick = state.tick
            return {}
        return best_decoded

    def _build_initial_routes(
        self,
        van_ids: list[str],
        state: SimulationStateView,
        ctx: HorizonContext,
    ) -> dict[str, list[StopGene]]:
        """Seed SA with distance-aware alternating pickup/dropoff stops per van."""
        used: set[str] = set()
        routes: dict[str, list[StopGene]] = {vid: [] for vid in van_ids}
        for vid in van_ids:
            van = state.vans[vid]
            curr = van.current_station_id
            seq: list[StopGene] = []
            need_pick = van.usable_count < 3
            for _ in range(3):
                if need_pick:
                    pool = [
                        s for s in ctx.candidate_stations if s not in used and ctx.surplus[s] >= 1.0
                    ]
                    if pool:
                        pick = max(
                            pool,
                            key=lambda s: ctx.surplus[s]
                            / (self.router.shortest_distance(curr, s) + 0.7),
                        )
                        seq.append(StopGene(pick, 1.0))
                        used.add(pick)
                        curr = pick
                        need_pick = False
                        continue
                pool = [
                    s
                    for s in ctx.candidate_stations
                    if s not in used and (ctx.deficit[s] >= 0.8 or ctx.depleted_urgency[s] >= 1.0)
                ]
                if not pool:
                    break
                nxt = max(
                    pool,
                    key=lambda s: (ctx.deficit[s] + ctx.depleted_urgency[s])
                    / (self.router.shortest_distance(curr, s) + 0.7),
                )
                seq.append(StopGene(nxt, 1.0))
                used.add(nxt)
                curr = nxt
                need_pick = True
            routes[vid] = seq
        return routes

    def _propose_neighbor(
        self,
        routes: dict[str, list[StopGene]],
        van_ids: list[str],
        ctx: HorizonContext,
    ) -> dict[str, list[StopGene]]:
        """Apply swap, relocate, 2-opt, transfer-scale adjust, or insert/remove."""
        cand = {vid: list(stops) for vid, stops in routes.items()}
        non_empty = [vid for vid in van_ids if cand[vid]]
        move = float(self._rng.random())

        if move < 0.30 or not non_empty:
            vid = van_ids[int(self._rng.integers(0, len(van_ids)))]
            sid = ctx.candidate_stations[int(self._rng.integers(0, len(ctx.candidate_stations)))]
            scale = float(self._rng.choice([0.6, 0.8, 1.0]))
            if len(cand[vid]) < self._max_stops and (
                not cand[vid] or float(self._rng.random()) < 0.60
            ):
                pos = int(self._rng.integers(0, len(cand[vid]) + 1))
                cand[vid].insert(pos, StopGene(sid, scale))
            elif cand[vid]:
                pos = int(self._rng.integers(0, len(cand[vid])))
                cand[vid][pos] = StopGene(sid, scale)
            return cand

        if move < 0.50:
            v1 = non_empty[int(self._rng.integers(0, len(non_empty)))]
            v2 = non_empty[int(self._rng.integers(0, len(non_empty)))]
            i = int(self._rng.integers(0, len(cand[v1])))
            j = int(self._rng.integers(0, len(cand[v2])))
            cand[v1][i], cand[v2][j] = cand[v2][j], cand[v1][i]
            return cand

        if move < 0.68:
            v_from = non_empty[int(self._rng.integers(0, len(non_empty)))]
            v_to = van_ids[int(self._rng.integers(0, len(van_ids)))]
            if len(cand[v_to]) < self._max_stops or v_from == v_to:
                idx = int(self._rng.integers(0, len(cand[v_from])))
                gene = cand[v_from].pop(idx)
                pos = int(self._rng.integers(0, len(cand[v_to]) + 1))
                cand[v_to].insert(pos, gene)
            return cand

        if move < 0.80:
            long_vans = [vid for vid in non_empty if len(cand[vid]) >= 3]
            if long_vans:
                vid = long_vans[int(self._rng.integers(0, len(long_vans)))]
                n = len(cand[vid])
                i = int(self._rng.integers(0, n - 1))
                j = int(self._rng.integers(i + 1, n))
                cand[vid][i : j + 1] = list(reversed(cand[vid][i : j + 1]))
                return cand

        if move < 0.88:
            vid = non_empty[int(self._rng.integers(0, len(non_empty)))]
            idx = int(self._rng.integers(0, len(cand[vid])))
            old = cand[vid][idx]
            delta_s = float(self._rng.uniform(-0.35, 0.35))
            new_scale = float(np.clip(old.transfer_scale + delta_s, 0.4, 1.0))
            cand[vid][idx] = StopGene(old.station_id, round(new_scale, 2))
            return cand

        vid = non_empty[int(self._rng.integers(0, len(non_empty)))]
        idx = int(self._rng.integers(0, len(cand[vid])))
        cand[vid].pop(idx)
        return cand
