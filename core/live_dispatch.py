"""Execute a van at a junction; preserve its completed route prefix when replanning."""

from __future__ import annotations

from algorithms.live_replanner import LiveReplanner
from algorithms.v2_types import Road, Station
from core.live_types import LiveVan, Reroute


def dispatch(
    van: LiveVan, minute: float, stocks: dict[str, int], stations: dict[str, Station],
    roads: dict[str, Road], period: str, planner: LiveReplanner,
) -> None:
    while not van.finished and not van.blocked and van.active is None:
        stop = van.stops[van.index]
        target = stations[stop["station_id"]]["node_id"]
        if van.remaining is None:
            van.remaining = list(stop["edge_ids"])
        affected = planner.closed.intersection(van.remaining)
        if affected:
            old = list(van.remaining)
            replacement = planner.route(van.node, target, minute)
            log: Reroute = {
                "at_minute": minute, "truck_id": van.id, "node_id": van.node,
                "station_id": stop["station_id"], "closed_edge_ids": sorted(affected),
                "old_edge_ids": old,
                "new_edge_ids": list(replacement.edges) if replacement else None,
            }
            van.reroutes.append(log)
            if replacement is None:
                van.blocked = "No open route to the next stop within the deadline"
                return
            van.remaining = list(replacement.edges)
        if van.remaining:
            edge = roads[van.remaining[0]]
            if edge["from"] != van.node or edge["id"] in planner.closed:
                raise ValueError("Invalid live route transition")
            arrival = minute + edge["travel_minutes"][period]
            if arrival > planner.case["deadline_minutes"] + 1e-9:
                van.blocked = "The next road would exceed the deadline"
                return
            van.remaining.pop(0)
            van.active = {"edge_id": edge["id"], "depart_minute": minute,
                          "arrive_minute": arrival}
            return
        if van.node != target:
            raise ValueError("Live route does not reach its stop")
        sid, pickup, drop = stop["station_id"], stop["pickup"], stop["drop"]
        if drop > van.load or pickup > stocks[sid] + drop:
            van.blocked = "Insufficient scooter stock or van load at the stop"
            return
        load = van.load - drop + pickup
        if load > van.capacity:
            van.blocked = "Van capacity exceeded"
            return
        stocks[sid] += drop - pickup
        van.load = load
        van.visits.append({"station_id": sid, "at_minute": minute, "pickup": pickup,
                           "drop": drop, "load_after": load,
                           "edges_traversed": len(van.traversals)})
        van.executed.append({"station_id": sid, "pickup": pickup, "drop": drop,
                             "edge_ids": list(van.leg_edges)})
        van.leg_edges.clear()
        van.remaining = None
        van.index += 1
        van.finished_at = minute
