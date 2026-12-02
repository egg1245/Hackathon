"""Read immutable official cases by manifest checksum; keep custom cases separate."""

from __future__ import annotations

import hashlib
import json
from functools import lru_cache
from pathlib import Path
from typing import TypedDict, cast
from zipfile import ZipFile

from algorithms.v2_types import Case

ARCHIVE = Path(__file__).with_name("benchmarks_v2.zip")
ARCHIVE_SHA256 = "7dd6c9f8ff074483a3a477e8caa593c422783af6204f1bae64c200c528e63d7d"
CUSTOM = Path(__file__).with_name("custom")


class Entry(TypedDict):
    id: str
    file: str
    sha256: str
    difficulty: str
    period: str
    stations: int
    edges: int
    trucks: int
    closures: int


@lru_cache(maxsize=1)
def manifest() -> list[Entry]:
    if hashlib.sha256(ARCHIVE.read_bytes()).hexdigest() != ARCHIVE_SHA256:
        raise ValueError("The supplied official benchmark archive has changed")
    with ZipFile(ARCHIVE) as archive:
        content = json.loads(archive.read("benchmarks_v2/manifest.json"))
    return cast(list[Entry], content["cases"])


def custom_names() -> list[str]:
    return sorted(path.stem for path in CUSTOM.glob("*.json")
                  if not path.stem.endswith(".metadata"))


def load_case(identifier: str) -> Case:
    if identifier in custom_names():
        return cast(Case, json.loads((CUSTOM / f"{identifier}.json").read_text()))
    entry = next((entry for entry in manifest() if entry["id"] == identifier), None)
    if entry is None:
        raise ValueError(f"Unknown v2 case: {identifier}")
    with ZipFile(ARCHIVE) as archive:
        raw = archive.read(f"benchmarks_v2/{entry['file']}")
    if hashlib.sha256(raw).hexdigest() != entry["sha256"]:
        raise ValueError(f"{identifier}: case checksum differs from the official manifest")
    return cast(Case, json.loads(raw))


def case_summaries() -> list[dict[str, str | int]]:
    rows: list[dict[str, str | int]] = [dict(id=e["id"], source="official", period=e["period"],
                 stations=e["stations"], trucks=e["trucks"], difficulty=e["difficulty"])
            for e in manifest()]
    for name in custom_names():
        case = load_case(name)
        rows.insert(0, dict(id=name, source="custom", period=case["period"],
                            stations=len(case["stations"]), trucks=len(case["trucks"]),
                            difficulty=case["difficulty"]))
    return rows
