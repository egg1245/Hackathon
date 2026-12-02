"""Snapshots and independently evaluated exports for live sessions."""

from __future__ import annotations

import copy
from typing import Any

from benchmarks.v2.evaluator import evaluate_explicit
from core.live_session import LiveSession


def snapshot(session: LiveSession) -> dict[str, Any]:
    states: dict[str, Any] = {}
    for van in session.vans:
        traversals = copy.deepcopy(van.traversals)
        distance = van.distance
        if van.active:
            traversals.append(copy.deepcopy(van.active))
            progress = ((session.minute - van.active["depart_minute"])
                        / (van.active["arrive_minute"] - van.active["depart_minute"]))
            distance += session.roads[van.active["edge_id"]]["distance_km"] * progress
        states[van.id] = {
            "truck_id": van.id, "node": van.node, "load": van.load,
            "distance_km": distance, "minutes": van.finished_at if van.finished else session.minute,
            "edge_ids": [t["edge_id"] for t in traversals], "traversals": traversals,
            "visits": copy.deepcopy(van.visits), "reroutes": copy.deepcopy(van.reroutes),
            "unserved_stops": [s["station_id"] for s in van.stops[van.index:]],
            "active_edge": copy.deepcopy(van.active),
            "remaining_edge_ids": list(van.remaining or []),
            "blocked": van.blocked,
        }
    unmet = sum(max(0, st["target"] - session.stocks[sid])
                for sid, st in session.stations.items())
    logs = sorted([copy.deepcopy(log) for van in session.vans for log in van.reroutes],
                  key=lambda log: (log["at_minute"], log["truck_id"]))
    return {
        "mode": "online", "minute": session.minute, "revision": session.revision,
        "terminal": session.terminal, "complete": session.complete,
        "closed_edge_ids": sorted(session.planner.closed),
        "revealed_events": copy.deepcopy(session.revealed),
        "stocks": dict(session.stocks), "states": states, "reroutes": logs,
        "metrics": {"complete": session.complete, "unmet_target": unmet,
                    "distance_km": sum(s["distance_km"] for s in states.values()),
                    "makespan_minutes": session.minute,
                    "target_coverage": 1 - unmet / sum(st["target"]
                                                     for st in session.stations.values()),
                    "reroute_count": len(logs)},
    }


def export_session(session: LiveSession) -> dict[str, Any]:
    solution = session.solution()
    evaluation = evaluate_explicit(session.original, solution)
    if not evaluation["complete"]:
        raise AssertionError("Official replay rejected a completed online session")
    return {"case": copy.deepcopy(session.original), "solution": solution,
            "evaluation": evaluation, "reroute_log": {"reroutes": snapshot(session)["reroutes"]},
            "mode": "online", "note": "Separate online demonstration, not an offline ranking"}
