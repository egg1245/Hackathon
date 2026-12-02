# Scooter redistribution — benchmark v2

The default workflow now solves the supplied **fixed-target redistribution**
problem: move scooters to the given station targets over directed roads, respect
scheduled closures and the deadline, and finish with empty vans. Every exported
leg contains explicit `edge_ids` and is checked by the unmodified official Python
evaluator.

The 1,000 supplied cases and their manifest remain byte-for-byte unchanged in
`benchmarks/v2/benchmarks_v2.zip`. **Rome is a separate custom case**, not part of
an official-corpus aggregate. See [SPEC.md](SPEC.md) for the execution contract and
[the supplied rules](docs/benchmark-v2-rules.txt) for comparison requirements.

## Run the dashboard

All Python and frontend commands run inside Docker. Docker Desktop, Colima or
another Docker Engine works; OrbStack is not required.

```sh
docker compose up --build api frontend
```

Open [localhost:5173](http://localhost:5173). The API is at
[localhost:8000/docs](http://localhost:8000/docs); published ports bind to loopback.
The frontend waits for API health and uses pnpm inside the dev container.

Choose an official case or `rome_morning`, then solve or compare methods. The
supplied visualizer replays the selected case and explicit solution. Download
**Case JSON**, **Solution JSON** and **evaluation** separately. Solution JSON has
only a `routes` root; it can also be loaded directly into the original supplied
`vizualizator.html`. See [the guide](docs/visualizer-guide.md).

The embedded visualizer locks manual case imports/road edits to keep comparisons
on the selected input. Open `/visualizer/` separately to use its original file
imports and exploratory closure controls. The Python evaluator is authoritative;
the dashboard flags a visualizer metric mismatch. Rome additionally uses curved
road geometry for display; geometry does not replace edge lengths or travel times.

Stop local services with `docker compose down` (preserves dependency volumes).

## Solve and evaluate from the CLI

```sh
# Official case: strict solution + case + evaluation + metrics.csv
docker compose run --rm dev uv run python -m benchmarks.v2 \
  --case edge_closure_detour --algorithm greedy --output artifacts/detour

# Rome through the same solver and official evaluator
docker compose run --rm dev uv run python -m benchmarks.v2 \
  --case rome_morning --algorithm sa --seed 42 --output artifacts/rome

# Evaluate an existing explicit solution
docker compose run --rm dev uv run python -m benchmarks.v2 \
  --case edge_closure_detour --evaluate artifacts/detour/edge_closure_detour.solution.json

# An external v2 input file
docker compose run --rm dev uv run python -m benchmarks.v2 \
  --input /workspace/my-case.json --algorithm aco --output artifacts/external

# All 1,000 official cases; custom cases are deliberately excluded
docker compose run --rm dev uv run python -m benchmarks.v2 \
  --all --algorithm greedy --output artifacts/official-greedy

# Only custom cases
docker compose run --rm dev uv run python -m benchmarks.v2 \
  --custom --algorithm greedy --output artifacts/custom-greedy
```

Select `none`, `reference`, `greedy`, `sa` or `aco`. `--seed` defaults to 42;
`--iterations` defaults to 80 for SA/ACO. Batch errors are recorded in CSV and
cause a nonzero exit. `--all` writes aggregate metrics, while single-case runs
also export the three separate JSON files. No fake live-reroute log is produced.

## Methods and comparison

| Method | Behaviour |
|---|---|
| `none` | Diagnostic: no transfers; unranked if it leaves a deficit |
| `reference` | Official greedy, with its evaluated traversals materialized as explicit paths |
| `greedy` | Better complete plan from distance-per-scooter and earliest-delivery assignment |
| `sa` | Simulated annealing over destination order and assignment policy |
| `aco` | Pheromone-guided destination-order search, using the same feasible decoder |

SA and ACO retain the complete greedy baseline when they cannot improve it.
They optimize destination permutations and pickup/delivery assignments, not
continuous road geometry. All methods use directed closure-aware earliest-arrival
Dijkstra. It checks each road's entry time; a vehicle already on a closing road
may finish it. Fastest paths are not necessarily shortest in kilometres, so these
remain heuristics without an optimality guarantee.

Check validity and `complete` **before** comparing both `distance_km` and
`makespan_minutes`. Local UI ordering is distance first, makespan second; it is
explicitly a project convention, not a weighted score required by the slides.
Closures are known offline; passing the static evaluator is not proof of online
replanning. The reference baseline's global optimality is never assumed.

## Rome

The custom case uses the original central-Rome OSM driving extract:
**10,616 nodes, 20,519 directed roads, 24 synthetic stations, 180 scooters,
3 empty capacity-10 vans**, a morning target distribution, a scheduled closure,
and a 180-minute deadline. One-way directions are retained. Self-loop roads were
removed because the official schema forbids them. Stocks, targets, closures and
period travel times are synthetic; geometry and lengths are real OSM data.

See [Rome provenance and ODbL attribution](benchmarks/v2/custom/README.md).
The committed case is sufficient to run offline once Docker dependencies exist.

## Verification

```sh
./check.sh py
./check.sh fe
```

Python checks cover the preserved legacy tests plus v2 checksum integrity,
all nine published control answers, exact closure boundaries, directed paths,
period weights, deadlines, explicit-path enforcement, deterministic search,
reference-baseline equivalence, Rome format, and API exports. Frontend checks
cover complete-before-incomplete ranking, identical comparison settings,
stale-request cancellation, strict exports, and curved Rome geometry.

See [the validation report](docs/v2-validation.md): all 1,000 official cases
completed for greedy, SA, ACO and the explicit reference baseline at seed 42 and
budget 80. Rome is reported separately. These results do not prove optimality.

## API and compatibility

Primary endpoints:

- `GET /api/v2/cases` — source-labelled official/custom case summaries.
- `GET /api/v2/cases/{id}` — original case JSON.
- `POST /api/v2/solve` — `{case_id, algorithm, seed, iterations}`; returns a strict
  `solution`, separate `evaluation`, runtime and convergence metadata.
- `POST /api/v2/evaluate` — `{case_id, solution}`; rejects missing explicit paths.

The old 96-tick daily simulator, battery/MLP models, and tests are retained only
for compatibility. Its `/api/scenarios`, `/api/simulate`, and `/api/compare` routes
are deprecated. They are not used by the default UI or v2 CLI, and their metrics
must not be mixed into v2 comparisons. See [the legacy specification](docs/legacy-simulator-spec.md).
