"""Solve v2 cases and export strict Solution JSON checked by the official evaluator."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Protocol, cast

from algorithms.v2_types import Algorithm, Case, Evaluation, Solution
from benchmarks.v2.corpus import ARCHIVE as ARCHIVE
from benchmarks.v2.corpus import custom_names, load_case, manifest
from benchmarks.v2.evaluator import evaluate_explicit, load_official
from benchmarks.v2.service import run_solver


class Evaluate(Protocol):
    def __call__(self, case: Case, solution: Solution, /) -> Evaluation: ...


def load_evaluator(archive: Path) -> Evaluate:
    """Compatibility for callers of the original upstream CLI helper."""
    return load_official(archive).evaluate


def write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    selection = parser.add_mutually_exclusive_group(required=True)
    selection.add_argument("--case", help="Official manifest ID or custom ID such as rome_morning")
    selection.add_argument("--input", type=Path, help="Path to a v2 case JSON")
    selection.add_argument("--all", action="store_true", help="Only the 1,000 official cases")
    selection.add_argument("--custom", action="store_true", help="Only custom cases, kept separate")
    parser.add_argument("--algorithm", choices=["none", "reference", "greedy", "sa", "aco"],
                        default="greedy")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--iterations", type=int, default=80)
    parser.add_argument("--output", type=Path, default=Path("artifacts/benchmark-v2"))
    parser.add_argument("--evaluate", type=Path, help="Evaluate an existing explicit Solution JSON")
    args = parser.parse_args()
    if not 0 <= args.iterations <= 1000:
        parser.error("--iterations must be between 0 and 1000")
    if args.evaluate and (args.all or args.custom):
        parser.error("--evaluate requires --case or --input")
    identifiers = ([e["id"] for e in manifest()] if args.all else custom_names()
                   if args.custom else [args.case or "input"])
    args.output.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, str | int | float]] = []
    failures = 0
    for identifier in identifiers:
        source = "official" if args.all or identifier not in custom_names() else "custom"
        if args.input:
            source = "external"
        row: dict[str, str | int | float] = {
            "case_id": identifier, "source": source, "algorithm": args.algorithm,
            "seed": args.seed, "path_mode": "explicit", "status": "ok", "complete": 0,
            "unmet_target": "", "distance_km": "", "makespan_minutes": "", "error": "",
        }
        try:
            case = (cast(Case, json.loads(args.input.read_text()))
                    if args.input else load_case(identifier))
            if args.evaluate:
                solution = cast(Solution, json.loads(args.evaluate.read_text()))
                evaluation = evaluate_explicit(case, solution)
            else:
                result = run_solver(
                    case, cast(Algorithm, args.algorithm), args.seed, args.iterations
                )
                solution, evaluation = result["solution"], result["evaluation"]
            row.update(complete=int(evaluation["complete"]),
                       unmet_target=evaluation["unmet_target"],
                       distance_km=evaluation["distance_km"],
                       makespan_minutes=evaluation["makespan_minutes"])
            if not evaluation["complete"] and args.algorithm != "none":
                failures += 1
                row.update(status="incomplete", error="Not eligible for complete-solution ranking")
            if len(identifiers) == 1:
                # Filenames come from the selected local ID, never arbitrary case JSON paths.
                name = Path(identifier).name
                write_json(args.output / f"{name}.case.json", case)
                write_json(args.output / f"{name}.solution.json", solution)
                write_json(args.output / f"{name}.evaluation.json", evaluation)
        except (ValueError, KeyError, TypeError, OSError) as exc:
            failures += 1
            row.update(status="error", error=str(exc))
        rows.append(row)
        if len(identifiers) > 1 and len(rows) % 100 == 0:
            print(f"Checked {len(rows)}/{len(identifiers)} cases; {failures} failures", flush=True)
    with (args.output / "metrics.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(json.dumps({"cases": len(rows), "complete": sum(r["complete"] == 1 for r in rows),
                      "failures": failures, "output": str(args.output)}, ensure_ascii=False))
    raise SystemExit(int(failures > 0))


if __name__ == "__main__":
    main()
