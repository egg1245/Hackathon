# Benchmark Evaluation Results

Configuration: `seed=42`, `is_weekend=False`, `use_mlp_forecast=True`, `battery_swapping=True`.

| Scenario | Algorithm | Utility Score | Served Trips | Unmet Demand | Served Ratio | Van Dist (km) | Depleted End | Runtime (s) |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `easy` | **No Rebalancing** (`none`) | 275.00 | 243 | 134 | 64.5% | 0.00 | 29 | 0.01 |
| `easy` | **Greedy** (`greedy`) | 2,544.81 | 346 | 31 | 91.8% | 225.09 | 0 | 0.01 |
| `easy` | **Simulated Annealing** (`sa`) | 2,843.30 | 358 | 19 | 95.0% | 225.85 | 0 | 0.25 |
| `easy` | **Ant Colony Opt.** (`aco`) | 3,020.54 | 365 | 12 | 96.8% | 224.73 | 0 | 0.48 |
| `medium` | **No Rebalancing** (`none`) | -4,395.00 | 588 | 636 | 48.0% | 0.00 | 147 | 0.03 |
| `medium` | **Greedy** (`greedy`) | 6,057.42 | 1052 | 172 | 85.9% | 941.29 | 0 | 0.06 |
| `medium` | **Simulated Annealing** (`sa`) | 9,049.21 | 1174 | 50 | 95.9% | 967.89 | 1 | 0.63 |
| `medium` | **Ant Colony Opt.** (`aco`) | 9,395.55 | 1190 | 34 | 97.2% | 992.22 | 2 | 1.85 |
| `hard` | **No Rebalancing** (`none`) | -15,055.00 | 1123 | 1621 | 40.9% | 0.00 | 394 | 0.05 |
| `hard` | **Greedy** (`greedy`) | 8,055.70 | 2128 | 616 | 77.6% | 1972.15 | 8 | 0.06 |
| `hard` | **Simulated Annealing** (`sa`) | 20,720.69 | 2627 | 117 | 95.7% | 1874.66 | 9 | 0.88 |
| `hard` | **Ant Colony Opt.** (`aco`) | 21,882.74 | 2676 | 68 | 97.5% | 1921.13 | 3 | 2.62 |

## Key Highlights

- **`easy`**: SA improves utility by **+298.5** over Greedy (95.0% vs 64.5% served for None); ACO improves utility by **+475.7** over Greedy (96.8% served).
- **`medium`**: SA improves utility by **+2,991.8** over Greedy (95.9% vs 48.0% served for None); ACO improves utility by **+3,338.1** over Greedy (97.2% served).
- **`hard`**: SA improves utility by **+12,665.0** over Greedy (95.7% vs 40.9% served for None); ACO improves utility by **+13,827.0** over Greedy (97.5% served).
