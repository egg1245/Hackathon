"""Publication-quality matplotlib comparison and convergence plots."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np

from core.schemas import AlgorithmName, SimulationResult

ALGO_LABELS: dict[AlgorithmName, str] = {
    "none": "No Rebalancing",
    "greedy": "Greedy",
    "sa": "Simulated Annealing",
    "aco": "Ant Colony Opt.",
}
ALGO_COLORS: dict[AlgorithmName, str] = {
    "none": "#64748b",
    "greedy": "#f59e0b",
    "sa": "#2563eb",
    "aco": "#10b981",
}


def plot_utility_comparison(
    results: dict[str, dict[AlgorithmName, SimulationResult]],
    scenarios: tuple[str, ...],
    algorithms: tuple[AlgorithmName, ...],
    plots_dir: Path,
) -> None:
    """Save grouped bar chart of PEAS utility scores across scenarios."""
    fig, ax = plt.subplots(figsize=(10, 5.5), dpi=200)
    x = np.arange(len(scenarios))
    width = 0.19

    for idx, algo in enumerate(algorithms):
        vals = [results[sc][algo].metrics.utility_score for sc in scenarios]
        offset = (idx - 1.5) * width
        bars = ax.bar(
            x + offset,
            vals,
            width=width,
            label=ALGO_LABELS[algo],
            color=ALGO_COLORS[algo],
            edgecolor="white",
            linewidth=0.8,
        )
        for bar, val in zip(bars, vals, strict=True):
            y_pos = val + (140 if val >= 0 else -220)
            ax.text(
                bar.get_x() + bar.get_width() / 2.0,
                y_pos,
                f"{val:,.0f}",
                ha="center",
                va="bottom" if val >= 0 else "top",
                fontsize=7.5,
                fontweight="bold",
            )

    ax.axhline(0.0, color="#334155", linewidth=0.9, linestyle="--", alpha=0.7)
    ax.set_xticks(x)
    ax.set_xticklabels([s.title() for s in scenarios], fontsize=11)
    ax.set_ylabel("PEAS Utility Score", fontsize=11)
    ax.set_title("24-Hour E-Scooter Rebalancing — PEAS Utility Comparison", fontsize=13, pad=12)
    ax.grid(axis="y", linestyle=":", alpha=0.5)
    ax.legend(frameon=True, loc="upper left")
    fig.tight_layout()
    fig.savefig(plots_dir / "utility_comparison.png", dpi=200)
    plt.close(fig)


def plot_served_and_distance(
    results: dict[str, dict[AlgorithmName, SimulationResult]],
    scenarios: tuple[str, ...],
    algorithms: tuple[AlgorithmName, ...],
    plots_dir: Path,
) -> None:
    """Save side-by-side Served Ratio (%) and Van Distance (km) comparison."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4.8), dpi=200)
    x = np.arange(len(scenarios))
    width = 0.19

    for idx, algo in enumerate(algorithms):
        offset = (idx - 1.5) * width
        ratios = [results[sc][algo].metrics.served_ratio * 100.0 for sc in scenarios]
        dists = [results[sc][algo].metrics.van_distance_km for sc in scenarios]
        ax1.bar(
            x + offset, ratios, width=width, label=ALGO_LABELS[algo], color=ALGO_COLORS[algo]
        )
        ax2.bar(
            x + offset, dists, width=width, label=ALGO_LABELS[algo], color=ALGO_COLORS[algo]
        )

    ax1.set_xticks(x)
    ax1.set_xticklabels([s.title() for s in scenarios])
    ax1.set_ylim(0, 108)
    ax1.set_ylabel("Served Demand (%)")
    ax1.set_title("Trip Fulfillment Rate (Served Ratio)")
    ax1.grid(axis="y", linestyle=":", alpha=0.5)
    ax1.legend(loc="lower right", fontsize=8.5)

    ax2.set_xticks(x)
    ax2.set_xticklabels([s.title() for s in scenarios])
    ax2.set_ylabel("Total Van Distance (km)")
    ax2.set_title("Fleet Routing Distance (24h)")
    ax2.grid(axis="y", linestyle=":", alpha=0.5)
    ax2.legend(loc="upper left", fontsize=8.5)

    fig.tight_layout()
    fig.savefig(plots_dir / "served_ratio_and_distance.png", dpi=200)
    plt.close(fig)


def plot_convergence_curves(
    results: dict[str, dict[AlgorithmName, SimulationResult]],
    plots_dir: Path,
) -> None:
    """Save SA and ACO convergence plots on medium and hard scenarios."""
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.6), dpi=200)
    specs: tuple[tuple[AlgorithmName, str], ...] = (
        ("sa", "Simulated Annealing Convergence"),
        ("aco", "Ant Colony Optimization Convergence"),
    )

    for ax, (algo, title) in zip(axes, specs, strict=True):
        for sc_name, style in (("medium", "-"), ("hard", "--")):
            hist = results[sc_name][algo].convergence_history
            if not hist:
                continue
            iters = [pt.iteration for pt in hist]
            best_vals = [pt.best_score for pt in hist]
            curr_vals = [pt.current_score for pt in hist]
            color = ALGO_COLORS[algo] if sc_name == "medium" else "#7c3aed"
            ax.plot(
                iters,
                best_vals,
                linestyle=style,
                linewidth=2.0,
                color=color,
                label=f"{sc_name.title()} — Best",
            )
            ax.plot(
                iters,
                curr_vals,
                linestyle=":",
                linewidth=1.1,
                alpha=0.55,
                color=color,
                label=f"{sc_name.title()} — Current",
            )

        ax.set_xlabel("Iteration")
        ax.set_ylabel("Horizon Surrogate Utility")
        ax.set_title(title)
        ax.grid(True, linestyle=":", alpha=0.5)
        ax.legend(fontsize=8.5, loc="lower right")

    fig.tight_layout()
    fig.savefig(plots_dir / "convergence_curves.png", dpi=200)
    plt.close(fig)
