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
Endpoints: `GET /api/health`, `GET /api/scenarios`, `POST /api/simulate`, `GET /api/compare/{scenario}`.
