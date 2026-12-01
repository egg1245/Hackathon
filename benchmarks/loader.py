"""Adapter-pattern loader for benchmark scenarios."""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

from core.schemas import Scenario, ScenarioSummary

DEFAULT_BENCHMARKS_DIR = Path(__file__).resolve().parent


class ScenarioLoader(Protocol):
    """Adapter interface for loading scenarios from any backing store."""

    def load(self, name: str) -> Scenario:
        """Load a scenario by identifier."""

    def list_names(self) -> list[str]:
        """List available scenario identifiers."""


class JsonScenarioLoader:
    """Loads validated Pydantic Scenario models from JSON benchmark files."""

    def __init__(self, directory: Path = DEFAULT_BENCHMARKS_DIR) -> None:
        self._directory = directory
        self._cache: dict[str, Scenario] = {}

    def list_names(self) -> list[str]:
        """Return ordered scenario names available as JSON files."""
        preferred = ["easy", "medium", "hard"]
        discovered = sorted(p.stem for p in self._directory.glob("*.json"))
        ordered = [name for name in preferred if name in discovered]
        ordered.extend(name for name in discovered if name not in ordered)
        return ordered

    def load(self, name: str) -> Scenario:
        """Load and cache a scenario JSON file."""
        if name in self._cache:
            return self._cache[name].model_copy(deep=True)

        path = self._directory / f"{name}.json"
        if not path.exists():
            raise FileNotFoundError(f"Scenario {name!r} not found at {path}")

        scenario = Scenario.model_validate_json(path.read_text(encoding="utf-8"))
        self._cache[name] = scenario
        return scenario.model_copy(deep=True)

    def list_summaries(self) -> list[ScenarioSummary]:
        """Return compact summaries for all available benchmark scenarios."""
        summaries: list[ScenarioSummary] = []
        for name in self.list_names():
            sc = self.load(name)
            summaries.append(
                ScenarioSummary(
                    name=sc.name,
                    description=sc.description,
                    num_stations=len(sc.stations),
                    num_edges=len(sc.edges),
                    num_scooters=sum(s.initial_scooters for s in sc.stations),
                    num_vans=len(sc.vans),
                )
            )
        return summaries


_default_loader = JsonScenarioLoader()


def load_scenario(name: str) -> Scenario:
    """Convenience loader using the default JsonScenarioLoader adapter."""
    return _default_loader.load(name)


def list_scenario_summaries() -> list[ScenarioSummary]:
    """Convenience helper listing all benchmark scenario summaries."""
    return _default_loader.list_summaries()
