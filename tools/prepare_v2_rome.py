"""Convert the original directed Rome road extract into an official-compatible custom case."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

import networkx as nx

ROOT = Path(__file__).resolve().parents[1]
PERIOD_SPEEDS = {"morning": 20.0, "daytime": 25.0, "evening": 18.0, "night": 30.0}


def build(source: dict[str, Any]) -> dict[str, Any]:
    nodes = [{"id": f"n{i}", "x_km": round((lon - 12.49) * 82.990, 6),
              "y_km": round((lat - 41.9) * 111.320, 6)}
             for i, (lon, lat, _) in enumerate(source["nodes"])]
    edges = []
    graph = nx.DiGraph()
    graph.add_nodes_from(n["id"] for n in nodes)
    for i, (u, v, metres, shape, kind) in enumerate(source["edges"]):
        if u == v or metres <= 0:
            continue
        distance = metres / 1000
        edge = {"id": f"e{i}", "from": f"n{u}", "to": f"n{v}",
                "distance_km": distance, "road_type": kind,
                "travel_minutes": {period: round(distance / speed * 60, 6)
                                   for period, speed in PERIOD_SPEEDS.items()},
                "geometry": [[round((lon - 12.49) * 82.990, 6),
                              round((lat - 41.9) * 111.320, 6)] for lon, lat in shape]}
        edges.append(edge)
        graph.add_edge(edge["from"], edge["to"])
    # 180 scooters. Morning targets shift stock from homes toward transit/business.
    weights = {"residential": 3, "business": 14, "transport": 13, "leisure": 5}
    target_weights = [weights[h["kind"]] for h in source["hubs"]]
    targets = [int(180 * w / sum(target_weights)) for w in target_weights]
    for i in sorted(range(24), key=lambda i: (-target_weights[i], i))[:180 - sum(targets)]:
        targets[i] += 1
    stations = [{"id": f"s{i:03d}", "node_id": f"n{h['node']}", "name": h["name"],
                 "available": 8 if i < 12 else 7, "target": targets[i]}
                for i, h in enumerate(source["hubs"])]
    # Close a road on a station-to-station approach, retaining global connectivity.
    path = nx.shortest_path(graph, stations[19]["node_id"], stations[8]["node_id"])
    closed: list[str] = []
    for a, b in zip(path[1:], path[2:], strict=False):
        trial = graph.copy()
        trial.remove_edge(a, b)
        if trial.has_edge(b, a):
            trial.remove_edge(b, a)
        if nx.is_strongly_connected(trial):
            closed = [e["id"] for e in edges if (e["from"], e["to"]) in ((a, b), (b, a))]
            break
    if not closed:
        raise ValueError("Could not find a closure with a safe detour")
    return {
        "version": 2, "id": "rome_morning", "difficulty": "custom", "period": "morning",
        "day_type": "weekday", "deadline_minutes": 180, "synthetic": True,
        "distance_model": "weighted_graph", "nodes": nodes, "edges": edges,
        "stations": stations,
        "trucks": [{"id": f"v{i}", "start_node_id": stations[s]["node_id"],
                    "capacity": 10, "initial_load": 0} for i, s in enumerate((19, 15, 8))],
        "events": [{"at_minute": 1, "edge_ids": closed}],
        "provenance": {"source": "OpenStreetMap contributors", "license": "ODbL 1.0",
                       "url": "https://www.openstreetmap.org/copyright",
                       "downloaded_at": source["meta"]["downloadedAt"],
                       "bbox": source["meta"]["bbox"], "directed": True,
                       "notes": "Real roads; synthetic stocks, targets, closures and travel times"},
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-json", type=Path, required=True)
    args = parser.parse_args()
    raw = args.source_json.read_bytes()
    case = build(json.loads(raw))
    case["provenance"]["source_sha256"] = hashlib.sha256(raw).hexdigest()
    destination = ROOT / "benchmarks/v2/custom/rome_morning.json"
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(case, separators=(",", ":")) + "\n")
    print(f"{destination}: {len(case['nodes'])} nodes, {len(case['edges'])} directed roads")


if __name__ == "__main__":
    main()
