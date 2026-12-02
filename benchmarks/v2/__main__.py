"""Solve the published v2 cases and validate explicit routes with their bundled evaluator."""

from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.util
import json
from pathlib import Path
from typing import Protocol, TypedDict, cast
from zipfile import ZipFile
from zipimport import zipimporter

from algorithms.v2_routes import Case, Solution, solve_case

ARCHIVE = Path(__file__).with_name("benchmarks_v2.zip")


class Entry(TypedDict):
    id: str
    file: str
    sha256: str


class Metrics(TypedDict):
    complete: bool
    unmet_target: int
    distance_km: float
    makespan_minutes: float


class Evaluate(Protocol):
    def __call__(self, case: Case, solution: Solution, /) -> Metrics: ...


def load_evaluator(archive: Path) -> Evaluate:
    loader = zipimporter(f"{archive.resolve()}/benchmarks_v2")
    spec = loader.find_spec("benchmark")
    if spec is None:
        raise ValueError(f"No official evaluator in {archive}")
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return cast(Evaluate, module.evaluate)


def write_json(path: Path, value: object) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def run(case_id: str | None, seed: int, output: Path | None) -> None:
    evaluate = load_evaluator(ARCHIVE)
    rows: list[dict[str, str | int | float]] = []
    with ZipFile(ARCHIVE) as archive:
        manifest = json.loads(archive.read("benchmarks_v2/manifest.json"))
        entries = [entry for entry in cast(list[Entry], manifest["cases"])
                   if case_id is None or entry["id"] == case_id]
        if not entries:
            raise ValueError(f"Unknown v2 benchmark case: {case_id}")
        if output is not None:
            output.mkdir(parents=True, exist_ok=True)
        for entry in entries:
            raw = archive.read(f"benchmarks_v2/{entry['file']}")
            if hashlib.sha256(raw).hexdigest() != entry["sha256"]:
                raise ValueError(f"{entry['id']}: case checksum differs from the manifest")
            case = cast(Case, json.loads(raw))
            solution = solve_case(case, seed)
            metrics = evaluate(case, solution)
            if not metrics["complete"]:
                raise ValueError(f"{case['id']}: official evaluator marked the route incomplete")
            rows.append({
                "case_id": case["id"],
                "complete": int(metrics["complete"]),
                "unmet_target": metrics["unmet_target"],
                "distance_km": metrics["distance_km"],
                "makespan_minutes": metrics["makespan_minutes"],
            })
            if output is not None and case_id is not None:
                (output / f"{case['id']}.case.json").write_bytes(raw)
                write_json(output / f"{case['id']}.solution.json", solution)
    if output is not None:
        with (output / "metrics.csv").open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    print(json.dumps(rows[0] if case_id else {
        "complete_cases": len(rows),
        "total_distance_km": round(sum(float(row["distance_km"]) for row in rows), 3),
        "mean_makespan_minutes": round(
            sum(float(row["makespan_minutes"]) for row in rows) / len(rows), 3,
        ),
    }, ensure_ascii=False))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    selection = parser.add_mutually_exclusive_group(required=True)
    selection.add_argument("--case", help="Case ID from the published manifest")
    selection.add_argument("--all", action="store_true", help="Validate every manifest case")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument(
        "--output", type=Path, help="Directory for metrics and single-case JSON files"
    )
    args = parser.parse_args()
    try:
        run(args.case, args.seed, args.output)
    except (ValueError, KeyError, OSError) as exc:
        parser.exit(1, f"Error: {exc}\n")


if __name__ == "__main__":
    main()
