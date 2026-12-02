# Benchmark v2 migration validation

2026-12-02. Official archive SHA-256: `7dd6c9f8ff074483a3a477e8caa593c422783af6204f1bae64c200c528e63d7d`.
All official cases from the manifest, seed 42, search budget 80. Explicit paths for every method.

| Method | Complete | Errors | Mean distance km | Mean makespan min |
|---|---:|---:|---:|---:|
| reference | 1000/1000 | 0 | 101.240 | 65.714 |
| greedy | 1000/1000 | 0 | 72.083 | 69.577 |
| sa | 1000/1000 | 0 | 57.749 | 55.135 |
| aco | 1000/1000 | 0 | 59.581 | 61.047 |

sa: lower distance than greedy in 916 cases; higher distance in 0.

aco: lower distance than greedy in 909 cases; higher distance in 0.

## Rome custom case (excluded from official aggregate)

| Method | Complete | Distance km | Makespan min |
|---|---|---:|---:|
| reference | yes | 152.417 | 166.047 |
| greedy | yes | 112.895 | 152.164 |
| sa | yes | 97.219 | 149.081 |
| aco | yes | 98.394 | 147.054 |

These are heuristic results for one seed and budget, not optimality claims.
The official greedy baseline was replayed in automatic mode, then its actual traversals were materialized and re-evaluated in explicit mode.
No-op results with remaining deficit are excluded from rankings.

## Checks

- Python gate: Ruff, mypy and 44 tests passed, including existing legacy tests.
- Frontend gate: 6 tests, strict TypeScript and production build passed.
- Official control answers: all nine reference examples checked against the unchanged evaluator.
- All road-closure timing, load, target and deadline checks are performed by the official evaluator.
- Runtime and seeded search decisions are distinct; timings are not deterministic.
- Browser: Rome solution exported with only `routes`, explicit paths on every stop, then re-imported into `/api/v2/evaluate` with `complete=true`.
- Browser: the supplied visualizer matches the official `edge_closure_detour` metrics (4.9 km, 8 minutes, complete).
- Browser: playback, algorithm comparison, official/custom switching, same-origin bridge, locked embedded inputs and narrow-screen layout checked.

## Online demonstration validation

- The initial solver receives no future closure events. At minute 1, the engine
  reveals X–D's closure with the fleet state; the van finishes A–X and replans at
  X at minute 2. Final replay still yields 4.9 km / 8 minutes / complete.
- On `edge_single_transfer` (no scheduled events), a user-injected X–D closure
  at 0.5 minutes causes the observed X–C–D reroute at minute 2. The browser
  completes at 8 minutes / 3.4 km / zero deficit and exports the actual reroute log.
- Tests cover hidden future information, preserved travelled prefixes, closures
  during an entered edge, exact-time injection, infeasible detours/deadlines,
  scooter conservation, deterministic stepping and stale API revisions.
- Live exports keep Case, strict Solution, evaluation and reroute log separate.
  The original official evaluator independently validates completed executions.
- Online runs are separate from the unchanged offline aggregate above.
