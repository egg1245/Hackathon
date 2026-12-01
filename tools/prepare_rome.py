"""Download central Rome and export an undirected road-backed station scenario."""

from __future__ import annotations

import argparse
import json
import math
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import networkx as nx
import osmnx as ox
from shapely.geometry import LineString

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "tools/.cache"
BBOX = (12.435, 41.855, 12.555, 41.945)
HUBS = (
    ("Prati", "residential", 12.4610, 41.9145),
    ("Ottaviano", "transit_hub", 12.4583, 41.9092),
    ("Piazza del Popolo", "leisure", 12.4764, 41.9105),
    ("Flaminio", "residential", 12.4705, 41.9260),
    ("Parioli", "residential", 12.4935, 41.9290),
    ("Pinciano", "business", 12.4965, 41.9180),
    ("Piazza di Spagna", "leisure", 12.4825, 41.9055),
    ("Repubblica", "business", 12.4965, 41.9020),
    ("Termini", "transit_hub", 12.5010, 41.9010),
    ("Tiburtina", "transit_hub", 12.5290, 41.9105),
    ("San Lorenzo", "residential", 12.5160, 41.8985),
    ("Pigneto", "residential", 12.5275, 41.8890),
    ("San Giovanni", "transit_hub", 12.5095, 41.8855),
    ("Appio Latino", "residential", 12.5235, 41.8735),
    ("Garbatella", "residential", 12.4890, 41.8635),
    ("Ostiense depot", "service_hub", 12.4810, 41.8715),
    ("Piramide", "transit_hub", 12.4815, 41.8755),
    ("Testaccio", "residential", 12.4750, 41.8790),
    ("Trastevere", "leisure", 12.4700, 41.8890),
    ("Monteverde depot", "service_hub", 12.4540, 41.8755),
    ("San Pietro", "leisure", 12.4540, 41.8985),
    ("Piazza Navona", "leisure", 12.4725, 41.8990),
    ("Piazza Venezia", "business", 12.4825, 41.8950),
    ("Colosseo", "leisure", 12.4925, 41.8905),
)


def project(lon: float, lat: float) -> list[float]:
    """Use local kilometres consistently with the simulator and browser map."""
    return [round((lon - 12.49) * 82.990, 6), round((lat - 41.9) * 111.320, 6)]


def load_graph(refresh: bool, source_json: Path | None = None) -> nx.MultiDiGraph:
    CACHE.mkdir(parents=True, exist_ok=True)
    graph_path = CACHE / "rome-central.graphml"
    if source_json is not None:
        source = json.loads(source_json.read_text())
        graph = nx.MultiDiGraph(crs="EPSG:4326", simplified=True)
        for lon, lat, node in source["nodes"]:
            graph.add_node(node, x=lon, y=lat)
        for u, v, length, shape, kind in source["edges"]:
            graph.add_edge(source["nodes"][u][2], source["nodes"][v][2],
                           length=length, geometry=LineString(shape), highway=kind)
        graph.graph["downloaded_at"] = source["meta"]["downloadedAt"]
        ox.save_graphml(graph, graph_path)
        return graph
    if graph_path.exists() and not refresh:
        return ox.load_graphml(graph_path)
    ox.settings.cache_folder = CACHE / "overpass"
    ox.settings.log_console = True
    ox.settings.requests_timeout = 180
    graph = ox.graph_from_bbox(BBOX, network_type="drive", simplify=True)
    graph = graph.subgraph(max(nx.strongly_connected_components(graph), key=len)).copy()
    graph.graph["downloaded_at"] = datetime.now(UTC).isoformat()
    ox.save_graphml(graph, graph_path)
    return graph


def road_graph(directed: nx.MultiDiGraph) -> tuple[nx.Graph, list[dict[str, Any]]]:
    """Deduplicate road lines and use the shortest parallel edge for routing."""
    graph = nx.Graph()
    graph.add_nodes_from(directed.nodes(data=True))
    roads: list[dict[str, Any]] = []
    seen: set[tuple[tuple[float, ...], ...]] = set()
    for u, v, attrs in directed.edges(data=True):
        shape = attrs.get("geometry")
        points = list(shape.coords) if shape is not None else [
            (directed.nodes[u]["x"], directed.nodes[u]["y"]),
            (directed.nodes[v]["x"], directed.nodes[v]["y"]),
        ]
        coordinates = [project(x, y) for x, y in points]
        start = project(directed.nodes[u]["x"], directed.nodes[u]["y"])
        if math.dist(start, coordinates[-1]) < math.dist(start, coordinates[0]):
            coordinates.reverse()
        key = tuple(tuple(point) for point in coordinates)
        reverse = tuple(reversed(key))
        if key not in seen and reverse not in seen:
            road_type = attrs.get("highway", "unclassified")
            kinds = road_type if isinstance(road_type, list) else [road_type]
            roads.append({
                "coordinates": coordinates,
                "major": any(k.startswith(("motorway", "trunk", "primary", "secondary"))
                             for k in kinds),
            })
            seen.add(key)
        shape_length = sum(
            math.dist(a, b) for a, b in zip(coordinates, coordinates[1:], strict=False)
        )
        # A local projection can be slightly longer than geodesic OSM lengths.
        # This bound keeps the existing Euclidean A* heuristic admissible.
        length = max(float(attrs["length"]) / 1000, shape_length)
        if not graph.has_edge(u, v) or length < graph[u][v]["weight"]:
            graph.add_edge(u, v, weight=length, coordinates=coordinates, origin=u)
    return graph, roads


def make_stations(graph: nx.Graph) -> tuple[list[dict[str, Any]], list[int]]:
    stations: list[dict[str, Any]] = []
    nodes: list[int] = []
    for i, (name, kind, lon, lat) in enumerate(HUBS, start=1):
        target = project(lon, lat)
        node = min(graph, key=lambda n: math.dist(
            target, project(graph.nodes[n]["x"], graph.nodes[n]["y"])
        ))
        x, y = project(graph.nodes[node]["x"], graph.nodes[node]["y"])
        nodes.append(node)
        stations.append({
            "id": f"S{i:02d}", "name": name, "x": x, "y": y, "zone_type": kind,
            "capacity": 72 if kind == "service_hub" else 30, "initial_scooters": 10,
        })
    assert len(set(nodes)) == len(nodes), "Station snaps must be distinct"
    return stations, nodes


def station_routes(
    graph: nx.Graph, stations: list[dict[str, Any]], nodes: list[int],
) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    edges: list[dict[str, Any]] = []
    routes: dict[str, dict[str, Any]] = {}
    for i, source in enumerate(nodes):
        lengths, paths = nx.single_source_dijkstra(graph, source, weight="weight")
        for j in range(i + 1, len(nodes)):
            target = nodes[j]
            coordinates: list[list[float]] = []
            for u, v in zip(paths[target], paths[target][1:], strict=False):
                edge = graph[u][v]
                points = edge["coordinates"]
                if edge["origin"] != u:
                    points = list(reversed(points))
                coordinates.extend(points[1:] if coordinates else points)
            # Positive 0.1 m per station edge makes a direct metric edge win
            # ties against an equal road path routed through another station.
            length = round(lengths[target], 6) + 0.0001
            a, b = stations[i]["id"], stations[j]["id"]
            edges.append({"source": a, "target": b, "distance_km": length})
            routes[f"{a}:{b}"] = {"coordinates": coordinates, "distanceKm": length}
            routes[f"{b}:{a}"] = {
                "coordinates": list(reversed(coordinates)), "distanceKm": length,
            }
    return edges, routes


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh", action="store_true", help="Rebuild using OSMnx's cache")
    parser.add_argument("--source-json", type=Path, help="Use the initial prototype's road export")
    args = parser.parse_args()
    directed = load_graph(args.refresh, args.source_json)
    graph, roads = road_graph(directed)
    stations, nodes = make_stations(graph)
    edges, routes = station_routes(graph, stations, nodes)
    scenario = {
        "name": "rome",
        "description": "Central Rome: real OSM roads, 24 synthetic hubs, undirected routing.",
        "stations": stations, "edges": edges, "base_demand_scale": 1.10,
        "vans": [{"id": f"V{i + 1}", "start_station_id": sid,
                  "capacity": 16, "speed_kmh": 30.0}
                 for i, sid in enumerate(("S16", "S20", "S09"))],
    }
    map_data = {
        "metadata": {
            "name": "Central Rome", "source": "OpenStreetMap contributors",
            "sourceUrl": "https://www.openstreetmap.org/copyright", "license": "ODbL 1.0",
            "downloadedAt": directed.graph["downloaded_at"], "bbox": BBOX,
            "nodeCount": graph.number_of_nodes(), "edgeCount": graph.number_of_edges(),
            "sourceDirectedEdgeCount": directed.number_of_edges(), "oneWayRestrictions": False,
        },
        "roads": roads,
        "stations": {st["id"]: [st["x"], st["y"]] for st in stations},
        "routes": routes,
    }
    destination = ROOT / "frontend/public/data/rome-map.json"
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(map_data, separators=(",", ":")) + "\n")
    (ROOT / "benchmarks/rome.json").write_text(json.dumps(scenario, indent=2) + "\n")
    print(f"Exported {graph.number_of_nodes():,} nodes, {len(roads):,} road geometries, "
          f"{len(routes)} station routes; map {destination.stat().st_size / 1e6:.2f} MB")


if __name__ == "__main__":
    main()
