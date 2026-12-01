"""Run full 4-algorithm benchmarks across easy, medium, and hard scenarios."""

from __future__ import annotations

import sys
from pathlib import Path

_PROJECT_ROOT = str(Path(__file__).resolve().parent.parent)
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

from algorithms import AStarRouter, create_optimizer  # noqa: E402
from benchmarks.loader import load_scenario  # noqa: E402
from core.schemas import AlgorithmName, SimulationConfig, SimulationResult  # noqa: E402
from core.simulator import Simulator  # noqa: E402
from experiments.plotting import (  # noqa: E402
    ALGO_LABELS,
    plot_convergence_curves,
    plot_served_and_distance,
    plot_utility_comparison,
)

SCENARIOS: tuple[str, ...] = ("easy", "medium", "hard")
ALGORITHMS: tuple[AlgorithmName, ...] = ("none", "greedy", "sa", "aco")


def run_all_benchmarks(seed: int = 42) -> dict[str, dict[AlgorithmName, SimulationResult]]:
    """Execute all 4 algorithms on easy, medium, and hard scenarios."""
    all_results: dict[str, dict[AlgorithmName, SimulationResult]] = {}
    for sc_name in SCENARIOS:
        scenario = load_scenario(sc_name)
        router = AStarRouter(scenario)
        router.precompute_all_pairs()
        sim = Simulator(scenario, router=router)
        sc_results: dict[AlgorithmName, SimulationResult] = {}
        for algo in ALGORITHMS:
            cfg = SimulationConfig(
                algorithm=algo,
                seed=seed,
                is_weekend=False,
                use_mlp_forecast=True,
                battery_swapping=True,
            )
            opt = create_optimizer(algo, scenario, cfg, seed=seed, router=router)
            sc_results[algo] = sim.run(opt, cfg)
        all_results[sc_name] = sc_results
    return all_results


def write_results_markdown(
    results: dict[str, dict[AlgorithmName, SimulationResult]],
    out_path: Path,
) -> str:
    """Write a clean Markdown summary table to experiments/results.md."""
    lines = [
        "# Benchmark Evaluation Results",
        "",
        "Configuration: `seed=42`, `is_weekend=False`, `use_mlp_forecast=True`, "
        "`battery_swapping=True`.",
        "",
        "| Scenario | Algorithm | Utility Score | Served Trips | Unmet Demand | "
        "Served Ratio | Van Dist (km) | Depleted End | Runtime (s) |",
        "| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for sc_name in SCENARIOS:
        for algo in ALGORITHMS:
            m = results[sc_name][algo].metrics
            lines.append(
                f"| `{sc_name}` | **{ALGO_LABELS[algo]}** (`{algo}`) | "
                f"{m.utility_score:,.2f} | {m.served_trips} | {m.unmet_demand} | "
                f"{m.served_ratio * 100:.1f}% | {m.van_distance_km:.2f} | "
                f"{m.depleted_scooters_end} | {m.runtime_sec:.2f} |"
            )

    lines.extend(["", "## Key Highlights", ""])
    for sc_name in SCENARIOS:
        g_u = results[sc_name]["greedy"].metrics.utility_score
        sa_u = results[sc_name]["sa"].metrics.utility_score
        aco_u = results[sc_name]["aco"].metrics.utility_score
        n_r = results[sc_name]["none"].metrics.served_ratio * 100
        sa_r = results[sc_name]["sa"].metrics.served_ratio * 100
        aco_r = results[sc_name]["aco"].metrics.served_ratio * 100
        lines.append(
            f"- **`{sc_name}`**: SA improves utility by **+{sa_u - g_u:,.1f}** over Greedy "
            f"({sa_r:.1f}% vs {n_r:.1f}% served for None); "
            f"ACO improves utility by **+{aco_u - g_u:,.1f}** over Greedy ({aco_r:.1f}% served)."
        )

    content = "\n".join(lines) + "\n"
    out_path.write_text(content, encoding="utf-8")
    return content


def main() -> None:
    """Run benchmarks, save Markdown report and PNG plots."""
    exp_dir = Path(__file__).resolve().parent
    plots_dir = exp_dir / "plots"
    plots_dir.mkdir(parents=True, exist_ok=True)

    results = run_all_benchmarks(seed=42)
    table_md = write_results_markdown(results, exp_dir / "results.md")
    plot_utility_comparison(results, SCENARIOS, ALGORITHMS, plots_dir)
    plot_served_and_distance(results, SCENARIOS, ALGORITHMS, plots_dir)
    plot_convergence_curves(results, plots_dir)
    print(table_md)


if __name__ == "__main__":
    main()
