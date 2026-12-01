# Smart E-Scooter Rebalancing & Routing — Technical Specification

## 1. Problem Formulation
We model the 24-hour operational rebalancing and routing of a shared electric scooter fleet across a city station network over **96 discrete 15-minute ticks** (`tick` `0..95`, representing `00:00`–`24:00`).

### 1.1 Four Time Phases
| Phase | Time Window | Ticks | Demand & Operational Dynamics |
| :--- | :--- | :--- | :--- |
| **Morning** | `07:00–10:00` | `28–39` | Strong commuter outflow: `residential` → `transit_hub` / `business` |
| **Daytime** | `10:00–17:00` | `40–67` | High intra-city activity in `business` and `leisure` (city center) |
| **Evening** | `17:00–22:00` | `68–87` | Reverse commute (`business` → `residential` / `transit_hub`) + surge to `leisure` |
| **Night** | `22:00–07:00` | `88–95`, `0–27` | Low demand on weekdays; collection, charging at `service_hub`, morning deployment before `07:00`. If `is_weekend=True`: strong nightlife surge in `leisure` during `22:00–03:00` (ticks `88–95`, `0–11`). |

### 1.2 Graph, Physics & Operational Constraints
- **City Graph $G = (V, E)$:**
  - Undirected, connected weighted road network.
  - Each station $v \in V$ has `(id, name, x, y, zone_type, capacity, initial_scooters)` where coordinates `(x, y)` are in kilometers and `zone_type` $\in$ `{"residential", "business", "leisure", "transit_hub", "service_hub"}`.
  - Each edge $e = (u, v, d_{uv}) \in E$ satisfies $d_{uv} \ge \| (x_u, y_u) - (x_v, y_v) \|_2$, ensuring Euclidean distance is an admissible and consistent heuristic for $A^*$.
- **Scooters & Battery Physics:**
  - Each scooter has battery state $b \in [0.0, 100.0]\%$.
  - Riders require a usable scooter with $b \ge 15.0\%$.
  - Riding a trip of shortest-path distance $d$ km drains $4.0 \times d$ percentage points of battery (clamped at $0.0\%$).
  - Trips initiate and complete within the same 15-minute tick; if the target destination station is at capacity, the rider docks at the nearest station with available capacity.
  - Scooters parked at a `service_hub` recharge automatically by $+35.0\%$ per tick (capped at $100.0\%$).
- **Rebalancing Vans:**
  - Each van has `(id, start_station_id, capacity, speed_kmh)`.
  - Vans travel along $A^*$ shortest paths on $G$ at `speed_kmh` (with a 2-minute servicing overhead per executed stop).
  - Vans pick up and drop off scooters respecting `0 <= van.load <= van.capacity` and `0 <= station.scooters <= station.capacity`.
  - **Battery Swapping Mode (`battery_swapping=True`):** vans may swap batteries of low-battery scooters on-site to `100.0%` at visited stations.
  - **Depot Charging Mode (`battery_swapping=False`):** vans cannot swap batteries on-site; they must pick up low-battery scooters and transport them to a `service_hub` for charging.
- **Dynamic Surge Events:**
  - Optional list of `surge_events: (station_id, tick, extra_demand)` injecting live extra trip demand for interactive scenarios.
- **Strict Invariants (Every Tick $t \in [0, 95]$):**
  1. Total scooters conserved: $\sum_{v \in V} |\text{scooters}(v)| + \sum_{k} |\text{scooters}(\text{van}_k)| = N_{\text{initial}}$.
  2. All scooter batteries satisfy $0.0 \le b \le 100.0$.
  3. All van loads satisfy $0 \le \text{load}_k \le \text{capacity}_k$.
  4. All station counts satisfy $0 \le \text{count}_v \le \text{capacity}_v$.
  5. Full determinism for a given `(scenario, config, seed)`.

## 2. Introduction to AI Formulation

### 2.1 PEAS & Utility Function (Week 3)
- **Performance Measure (Utility Function):**
  $$\text{utility\_score} = 10.0 \cdot \text{served\_trips} - 15.0 \cdot \text{unmet\_demand} - 2.0 \cdot \text{van\_distance\_km} - 5.0 \cdot \text{depleted\_scooters\_end}$$
  Secondary KPI: $\text{served\_ratio} = \frac{\text{served\_trips}}{\text{served\_trips} + \text{unmet\_demand}}$.
- **Environment:** Dynamic, partially stochastic (deterministic given seed), discrete-time (96 ticks), multi-agent fleet routing over spatial graph $G$.
- **Actuators:** Van multi-stop routes with `(pickup, dropoff, swap_batteries, pickup_depleted)` actions per station stop.
- **Sensors:** Current station inventories, scooter battery levels, van locations/loads, time phase, surge events, and forecasted next-window demand.

### 2.2 Pathfinding — $A^*$ Search (Week 6)
- Implemented in `algorithms/astar.py`.
- Evaluates $f(n) = g(n) + h(n)$ where $g(n)$ is accumulated road distance and $h(n) = \sqrt{(x_n - x_{\text{goal}})^2 + (y_n - y_{\text{goal}})^2}$ is the admissible Euclidean heuristic.
- Caches all queried shortest paths and distances for fast repeated routing.

### 2.3 Baselines
- Implemented in `algorithms/baselines.py`:
  - `NoRebalancingOptimizer` (`none`): Vans remain stationary; measures unmitigated demand imbalance and battery decay.
  - `GreedyOptimizer` (`greedy`): Reactive myopic baseline that dispatches idle vans to the single highest immediate shortage/surplus or depleted station without multi-stop lookahead routing.

### 2.4 Proactive MLP Demand Forecaster (Week 13)
- Implemented in `algorithms/demand_mlp.py`.
- Uses `scikit-learn`'s `MLPRegressor` trained deterministically (`random_state=seed`) to predict next-window net scooter demand per station from features:
  `[sin(2π·hour/24), cos(2π·hour/24), is_weekend, onehot(zone_type), current_scooters / capacity]`.
- When `use_mlp_forecast=True`, metaheuristic optimizers incorporate MLP predictions to proactively pre-position scooters before demand waves arrive.

### 2.5 Simulated Annealing (Week 6)
- Implemented in `algorithms/sa.py`.
- Optimizes multi-van rebalancing routes over a rolling lookahead horizon using a geometric cooling schedule $T_{k+1} = \alpha T_k$ and Boltzmann acceptance $\exp(\Delta U / T_k)$.
- Neighborhood operators:
  1. **Swap:** Swap two stops within or across vans.
  2. **Relocate:** Move a stop to another position or van.
  3. **2-opt:** Reverse a sub-segment of a van's route to eliminate crossings.
  4. **Adjust/Mutate:** Adjust pickup/dropoff transfer amounts, or insert/replace a high-priority candidate station.
- Records convergence history (`iteration`, `best_score`, `current_score`).

### 2.6 Ant Colony Optimization (Week 11)
- Implemented in `algorithms/aco.py`.
- Ants construct multi-stop van tours probabilistically via the exact ACO transition rule:
  $$P_{ij} = \frac{\tau_{ij}^{\alpha} \cdot \eta_{ij}^{\beta}}{\sum_{k \in \mathcal{N}_i} \tau_{ik}^{\alpha} \cdot \eta_{ik}^{\beta}}$$
  where $\tau_{ij}$ is edge pheromone intensity and $\eta_{ij}$ is heuristic desirability combining projected utility gain and inverse travel distance.
- Pheromone update with evaporation rate $\rho$:
  $$\tau_{ij}(t+1) = (1 - \rho)\,\tau_{ij}(t) + \sum_{a} \Delta \tau_{ij}^{(a)}$$
- Records convergence history across iterations.

## 3. Benchmarks & API Architecture

### 3.1 Benchmark Scenarios
Generated deterministically via `benchmarks/generator.py` and loaded via `benchmarks/loader.py` (adapter pattern):
- `benchmarks/easy.json`: 10 stations, 40 scooters, 1 van
- `benchmarks/medium.json`: 25 stations, 150 scooters, 3 vans
- `benchmarks/hard.json`: 50 stations, 400 scooters, 5 vans

### 3.2 FastAPI Backend (`api/main.py`)
CORS enabled for `http://localhost:5173`.
- `GET /api/health` — Service health check.
- `GET /api/scenarios` — Lists available scenarios and summary statistics.
- `GET /api/scenarios/{scenario_name}` — Returns the scenario's initial stations, edges and fleet without running an optimizer; unknown names return 404.
- `POST /api/simulate` — Executes simulation for chosen scenario, algorithm, seed, `is_weekend`, `use_mlp_forecast`, `battery_swapping`, and `surge_events`; returns full tick snapshots, metrics, and convergence history.
- `GET /api/compare/{scenario}` — Runs and compares `none`, `greedy`, `sa`, and `aco` on the requested scenario.

### 3.3 Rome Road Adapter

`benchmarks/rome.json` adds a 24-station, 240-scooter, three-van scenario. The
service area is central Rome (longitude 12.435–12.555, latitude 41.855–41.945).
The source is the initial prototype's OpenStreetMap driving extract with 10,616
nodes and 20,534 directed edges; demand and hub locations remain synthetic.

The simulator still consumes an undirected station graph. The adapter therefore
treats OSM roads as bidirectional, chooses the shortest parallel connection, and
computes a complete metric graph between stations. Road weights are bounded by
projected polyline lengths so the Euclidean A* heuristic remains admissible.
A 0.1-metre margin per station edge makes direct station pairs win equal-road-
distance ties against routing through another station. Both orientations of
each pair's geometry are stored in `frontend/public/data/rome-map.json`.

The browser converts the backend's straight station-edge progress into distance
along that pair's road geometry. This is snapshot visualization, not a second
simulation. One-way restrictions, traffic and access schedules are not modeled.
The original `Scenario` and optimizer contracts are unchanged. Road source,
license, processing assumptions and regeneration are documented in `data/README.md`.

### 3.4 Frontend

The TypeScript/Vite frontend provides the Rome map and schematic views for the
original benchmarks. Users choose an algorithm, seed, weekday/weekend, MLP mode,
battery-swapping mode and an optional surge. Simulation requests go to the
existing FastAPI backend. A comparison runs all four strategies with the same
configuration, including surge events, via sequential `POST /api/simulate` calls.

Playback is local replay of returned snapshots. Each snapshot represents the
end of its tick: tick 0 ends at 00:15 and tick 95 ends at 24:00. Live cards and
station/van details follow the selected tick; the comparison table always shows
full-day totals. Convergence plots show the optimizer's selected planning window
and route-score proxy, not a full-day utility trajectory. Export includes full
backend results and road provenance. Configuration changes invalidate results;
cancelled or stale requests cannot populate a newer experiment.

The UI identifies synthetic demand, undirected road assumptions, and the MLP's
model-generated training targets. It does not imply training on historical trips
or that disabling MLP removes analytical demand knowledge.
