# Smart E-Scooter Rebalancing & Routing AI Platform

A discrete-time 24-hour (96 × 15-minute ticks) simulation engine, AI optimization suite, and FastAPI backend for shared electric scooter fleet rebalancing across multi-zone city graphs.

See [SPEC.md](SPEC.md) for the complete problem physics, invariants, and mathematical specification.

## Project Structure

```text
.
├── core/               # Pydantic v2 schemas, demand model, PEAS metrics, 96-tick simulator
├── algorithms/         # A* router, baselines, SA, ACO, MLP demand forecaster, rolling-horizon planner
├── benchmarks/         # Deterministic city generator, loader adapter, easy/medium/hard JSON scenarios
├── api/                # FastAPI REST server (CORS enabled for localhost:5173)
├── experiments/        # Benchmark runner, Markdown results table, and matplotlib plots
├── tests/              # Invariants, A* optimality, performance, and API integration tests
├── frontend/           # TypeScript/Vite UI, canvas road map, playback, comparison charts
├── tools/              # Reproducible Rome road preprocessing (optional offline preparation)
├── data/               # Road-data provenance and ODbL attribution
├── Dockerfile          # Python 3.12 + uv + Node 22 dev environment
├── docker-compose.yml  # Isolated dev container mounting workspace and /opt/venv volume
└── check.sh            # POSIX verification script (ruff, mypy, pytest)
```

## Implemented Introduction to AI Algorithms

- **PEAS & Utility Function (Week 3):** Evaluates fleet policies via `10 * served_trips - 15 * unmet_demand - 2 * van_distance_km - 5 * depleted_scooters_end` ([core/metrics.py](core/metrics.py)).
- **A\* Shortest-Path Search (Week 6):** Exact road-network pathfinding with `f(n) = g(n) + h(n)`, admissible Euclidean heuristic, and path/distance caching ([algorithms/astar.py](algorithms/astar.py)).
- **Baselines:** `NoRebalancingOptimizer` (`none`) and reactive nearest-pair `GreedyOptimizer` (`greedy`) ([algorithms/baselines.py](algorithms/baselines.py)).
- **Simulated Annealing (Week 6):** Rolling-horizon multi-van route optimization with geometric cooling, Boltzmann acceptance, and swap, relocate, 2-opt, transfer-scale, insert, and remove moves ([algorithms/sa.py](algorithms/sa.py)).
- **Ant Colony Optimization (Week 11):** Multi-van tour construction using exact transition probabilities `P_ij = (tau^alpha * eta^beta) / sum(tau^alpha * eta^beta)` and pheromone evaporation/deposition `tau(t+1) = (1 - rho) * tau(t) + sum(delta_tau)` ([algorithms/aco.py](algorithms/aco.py)).
- **Optional MLP Demand Forecaster (Week 13):** Deterministic `scikit-learn` `MLPRegressor` predicting next-window net demand from `(sin_hour, cos_hour, is_weekend, zone_type_onehot, current_scooters)` for proactive pre-positioning ([algorithms/demand_mlp.py](algorithms/demand_mlp.py)).

## Running via Docker (Cross-Platform)

All Python dependencies run inside the Docker container—nothing needs to be installed on the host machine.

Docker Compose works with Docker Desktop, Colima, or another compatible Docker
Engine. OrbStack is not required. The frontend uses pnpm inside the same dev image.

### Open the interactive frontend

```sh
docker compose up --build api frontend
```

Open **http://localhost:5173**. The API listens on http://localhost:8000. Both
published ports bind to loopback only. Vite proxies `/api` requests to the API
container, so the browser uses one origin. Stop with `docker compose down`;
this preserves the dependency volume.

The default Rome scenario includes 24 synthetic stations, 240 scooters and 3
vans. Its map uses the original central-Rome OpenStreetMap extract, with 10,616
road nodes. **Roads are treated as bidirectional** to preserve the existing
undirected backend contracts. Station-pair distances come from road shortest
paths; recorded van progress is displayed on the corresponding curved geometry.
See [data/README.md](data/README.md) for provenance, licensing and regeneration.

Use **Run simulation** for one strategy, or **Compare all four** to run identical
scenario/seed/day/forecast/charging/surge settings through every algorithm.
Completed results can be switched without rerunning. The timeline replays all
96 snapshots and can be paused or scrubbed. Map markers show usable inventory
after a run; initial markers show total starting inventory. Inspect station
batteries, van loads, cumulative missed trips and search convergence, or export
full results as JSON. Changing experimental settings clears previous results;
late responses from cancelled requests cannot replace a newer experiment.

Rome is real geography with synthetic demand; easy/medium/hard display their own
schematic graphs. The MLP still learns from analytical demand formulas, not
historical customer records. Switching MLP off retains analytical lookahead.

### Check the frontend

```sh
./check.sh fe
```

This installs locked dependencies, tests request-state isolation and route
geometry, type-checks strict TypeScript, and builds `frontend/dist`. It adds no
frontend runtime framework. To preview that production build with the running API:

```sh
docker compose run --rm -p 127.0.0.1:5174:5173 \
  -e API_PROXY_TARGET=http://api:8000 dev sh -c 'cd frontend && pnpm preview'
```

Open http://localhost:5174. The `api` service must already be running.

### 1. Sync dependencies (first run)
```sh
docker compose run --rm dev uv sync
```

### 2. Run linting, type checking, and tests
Using the helper script (Unix/POSIX shells or Git Bash):
```sh
./check.sh py
```

Or directly via Docker Compose (works identically in Windows PowerShell and Unix shells):
```sh
docker compose run --rm dev uv run ruff check .
docker compose run --rm dev uv run mypy core algorithms api
docker compose run --rm dev uv run pytest -v
```

### 3. Run full 4-algorithm benchmarks & regenerate plots
```sh
docker compose run --rm dev uv run python experiments/run_benchmarks.py
```
Outputs are written to `experiments/results.md` and `experiments/plots/`.

### 4. Start the FastAPI backend server
```sh
docker compose run --rm --service-ports dev uv run uvicorn api.main:app --host 0.0.0.0 --port 8000 --reload
```
Endpoints: `GET /api/health`, `GET /api/scenarios`, `GET /api/scenarios/{scenario}`, `POST /api/simulate`, `GET /api/compare/{scenario}`.
