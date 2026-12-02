# Fixed-target scooter redistribution — benchmark v2

This is the default project workflow. The authoritative execution rules are the
supplied `benchmarks/v2/benchmarks_v2.zip` evaluator and the accompanying
`docs/benchmark-v2-rules.txt`. The former daily customer-demand simulator is a
legacy compatibility module, described in `docs/legacy-simulator-spec.md`.

## Inputs and physics

Use the 1,000 unchanged official manifest cases. Each case fixes a directed road
graph, separate stations linked to nodes, initial available stock, target stock,
empty capacity-10 trucks, a period, a deadline, and permanent road closures.
The official format requires 150–200 scooters and 2–5 trucks.

Road distances and `travel_minutes[period]` are authoritative. At a closure
minute, the edge becomes unavailable before new entries. A truck already on the
edge may finish crossing it. Loading/unloading is instantaneous; drop occurs
before pickup. There are no simulated customer trips or individual battery
decisions in this track, and a return to a depot is not required.

## Outputs and evaluation

A Solution JSON contains **only** `routes`; each route contains only `truck_id`
and `stops`. Each stop contains `station_id`, nonnegative integer `pickup` and
`drop`, and explicit `edge_ids` for its incoming leg. Use `[]` for a stop at the
current node. The same official evaluator checks connectivity, closed-edge
entry, time, load, stock, and completion. A separate wrapper rejects missing
`edge_ids`, which the official evaluator itself permits.

Only complete, valid solutions are eligible for ranking: all targets met, all
stops executed, all trucks empty, deadline respected. Report `distance_km` and
`makespan_minutes`. This project's declared local ordering is distance first,
then makespan; there is no invented weighted kilometre/minute utility. No-op
is an explicitly unranked diagnostic whenever it leaves a deficit.

## Solvers

- Closure-aware Dijkstra finds earliest-arrival road paths and retains edge IDs.
  Its edge-entry time check includes future closures, not only closures at the
  start of the leg. After the last closure, reuse shortest-path trees by source.
  Fastest paths are not claimed to minimize road distance under all deadlines.
- Greedy portfolio constructs pickup/delivery pairs using both distance-per-
  scooter and earliest-delivery assignment; retain the best complete plan.
- Simulated annealing searches destination permutations and assignment policy,
  accepting uphill distance moves with geometric cooling.
- Ant colony optimization samples destination permutations using pheromone and
  shortage/distance desirability, then reinforces successful tours.
- SA/ACO share the feasible transfer decoder and retain the complete greedy
  baseline if search finds no improvement. They are heuristics, not optimal solvers.
- The official greedy is evaluated in automatic mode first, then its actual
  traversals are materialized and re-evaluated as explicit paths for a comparison
  in the same full-solution mode. Never mix automatic and explicit metrics silently.

Seeds and iteration budgets control deterministic solver decisions. Solver runtime
is observational, not deterministic. Convergence records are separate metadata;
they must never be embedded into the strict Solution JSON.

Closures are known offline. The evaluator does not call solvers during execution,
so this workflow does not claim live discovery or online replanning. No fabricated
reroute log is produced.

## Rome custom case

`rome_morning` uses the original central-Rome OSM driving extract, retaining road
direction and separating road nodes from 24 synthetic stations. It has 180
scooters, three empty capacity-10 vans, morning targets, a 180-minute deadline,
and a closure chosen to retain graph connectivity. Distances are OSM lengths;
period travel times, stocks, targets and closure are synthetic. Optional edge
geometry preserves road shapes without changing the evaluator's weights.

Rome passes the same official validator/evaluator, but is stored and reported
separately from the immutable official corpus. Source and ODbL attribution are
included in the custom case and `benchmarks/v2/custom/README.md`.

## Interfaces

- CLI: `python -m benchmarks.v2 --case ID|--all|--custom|--input PATH` with
  `--algorithm`, `--seed`, `--iterations`, `--output`; `--evaluate` checks an
  existing explicit solution. Batch failures are recorded in CSV and cause a
  nonzero exit; custom cases are never included in `--all`.
- API: `/api/v2/cases`, `/api/v2/cases/{id}`, `/api/v2/solve`, `/api/v2/evaluate`.
- Dashboard: selects official/custom cases, runs comparable methods, shows
  completeness before distance/makespan, and downloads Case, Solution and
  evaluation separately. Same-origin messages load the supplied visualizer.
- Deprecated `/api/scenarios`, `/api/simulate`, `/api/compare` remain for legacy
  clients/tests. Neither their results nor their SA/ACO/MLP models enter v2 tables.

All Python and frontend commands run inside Docker. `./check.sh py` and
`./check.sh fe` are required gates. Existing legacy tests remain intact.

## Online closure/replanning demonstration

This separate mode addresses live event handling; its results do not enter the
offline benchmark ranking. `LiveSession` owns the future event queue. The initial
solver and `LiveReplanner` receive a copy of the case with `events: []`.
Only when the simulation reaches an event does it call `on_closure(event, fleet)`.
The fleet observation includes each van's node, current traversal, remaining
roads and load. Online play advances the server's simulation clock incrementally;
it is not playback of a solution precomputed with the closure schedule.

At a junction, if a newly known closure intersects the remaining leg, Dijkstra
replaces that remaining path using only revealed closures. Completed traversals,
pickup/drop history and an in-progress crossing are immutable. Vans already on
a closing road finish crossing, then replan at the next junction. This mode
replans road paths; it retains the current pickup/delivery assignments. If no
route meets the deadline, mark the van blocked and retain its cargo/deficit.
Do not fabricate a complete solution or silently drop an assignment.

The user may inject new closures after starting. A manual action is timestamped
at the next distinguishable instant (current minute + 0.000001), so it cannot
retroactively invalidate a road entered at the displayed instant. Scheduled
closures still occur before new edge entries at their exact timestamp.

Live mutation requests carry a revision and are serialized per session. Sessions
are in-memory, bounded to eight, expire after 30 idle minutes, and disappear on
server restart. The UI can pause, step, resume, select roads on the map, inject
closures and inspect the actual replanning log. Stopping/changing configuration
discards the session and leaves offline comparison results separate.

After completion, export Case, strict Solution, evaluation and `{reroutes: [...]}`
as separate files. The exported case includes injected closures. The final
executed route is independently replayed by the unchanged official evaluator.
Reroute logs contain the actual junction/time and old/new remaining road IDs.
The static evaluator validates the final route; information-hiding and live
reaction are additionally verified by online-engine tests and interaction.

Online API: `POST /api/v2/live`, `GET/DELETE /api/v2/live/{id}`,
`POST .../{id}/advance`, `POST .../{id}/closures`, `GET .../{id}/export`.
