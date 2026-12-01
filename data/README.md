# Central Rome road asset

`frontend/public/data/rome-map.json` contains real OpenStreetMap roads for the same
central-Rome extent as the initial prototype: west 12.435, south 41.855, east
12.555, north 41.945. The acquisition date and source graph counts are embedded in
its `metadata`. This covers central Rome, not the entire municipality.

Road data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright),
licensed under [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/). The
frontend must retain visible source attribution. The derived road database is
distributed with the same ODbL attribution and license. Preprocessing uses OSMnx.

## Model adaptation

The existing simulator's contract is an **undirected station graph**. We retain
the largest strongly connected component of OSM's simplified driving network,
then treat its roads as bidirectional. **One-way restrictions are ignored.**
This is an experimental service model, not a navigation service.

Twenty-four synthetic hubs are snapped to real road nodes. Their names describe
nearby neighbourhoods or landmarks; they are not actual scooter operator docks.
Ostiense and Monteverde act as service depots. The scenario starts with 240
scooters (10 per hub) and three vans of capacity 16.

The complete 24-station graph in `benchmarks/rome.json` uses shortest distances
through the underlying roads. The browser asset includes matching route
geometries in both directions. Coordinates are local kilometres:

```text
x = (longitude - 12.49) × 82.990
y = (latitude - 41.9) × 111.320
```

Each road weight is the greater of its OSM length and its projected polyline
length, keeping the simulator's Euclidean A* heuristic admissible. A 0.1-metre
margin per station edge makes the direct station edge preferable to an otherwise
equal-distance route via another station. This lets snapshot coordinates be
mapped unambiguously onto the displayed road geometry. Parallel road shapes are
retained for display; the shorter parallel connection is used for routing.

## Rebuild inside Docker

The committed assets are sufficient for normal frontend and backend operation;
no live map API is needed. Regeneration requires internet access:

```sh
docker compose run --rm dev uv run --no-project --with osmnx==2.2.0 python tools/prepare_rome.py
```

The script reuses a local GraphML and Overpass cache under `tools/.cache/`, which
is ignored by Git. `--refresh` rebuilds the GraphML from OSMnx's cache. To fetch
new OSM data, move the cache directory aside before regenerating. Rebuilding at a
later date can change the graph; the committed export fixes the demo's input.

The included asset was rebuilt from the initial prototype's exact downloaded
road export, using `--source-json <path>`. That optional input accepts its compact
`nodes`/`edges` JSON format and preserves the original download timestamp.
