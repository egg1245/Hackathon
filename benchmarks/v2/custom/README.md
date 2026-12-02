# Rome — custom, not an official manifest case

`rome_morning.json` contains the same central-Rome OpenStreetMap driving extract
used in the original demo. Longitude 12.435–12.555, latitude 41.855–41.945.
It retains 10,616 nodes and 20,519 directed roads. Fifteen self-loop edges from
the original 20,534-edge extract were removed because the v2 validator forbids
equal edge endpoints. One-way directions and parallel road IDs are retained.

Road data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright),
under [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/). The derived road
database is distributed under that license. Acquisition time and original input
SHA-256 are in `provenance`. The committed case is the reproducible input; the
original raw export can be converted with:

```sh
docker compose run --rm dev uv run python tools/prepare_v2_rome.py --source-json PATH
```

The 24 hubs and station targets are synthetic. Exactly 180 scooters are initially
allocated across stations; three capacity-10 trucks start empty. Morning targets
move inventory toward business and transport areas. A permanent road closure at
minute 1 keeps the graph strongly connected and blocks a road on a topology-based
approach between Monteverde and Termini. The solver may avoid it from the outset.

Travel times are estimates, not measured Roman traffic: distance divided by
20/25/18/30 km/h for morning/daytime/evening/night. The deadline is 180 minutes.
Optional `geometry` and `name` fields are only presentation data. Explicit edge
IDs, distances and travel times remain the evaluator's source of truth.

Use `--custom` or `--case rome_morning`; `--all` exclusively covers the 1,000
official manifest cases. Do not mix Rome into an official-corpus aggregate.
