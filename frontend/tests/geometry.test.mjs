import test from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { alongPolyline, roadVanPosition } from '../.test-build/geometry.js';

test('van progress follows a curved route by length instead of cutting through buildings', () => {
  const points = [[0, 0], [0, 2], [2, 2]];
  assert.deepEqual(alongPolyline(points, 0.5), [0, 2]);
  assert.deepEqual(alongPolyline(points, -1), [0, 0]);
  assert.deepEqual(alongPolyline(points, 2), [2, 2]);
  const scenario = { stations: [{ id: 'A', x: 0, y: 0 }, { id: 'B', x: 2, y: 2 }] };
  const van = { current_station_id: 'A', target_station_id: 'B', x: 1, y: 1, status: 'moving' };
  const routes = { 'A:B': { coordinates: points, distanceKm: 4 } };
  assert.deepEqual(roadVanPosition(van, scenario, routes), [0, 2]);
  assert.deepEqual(roadVanPosition({ ...van, status: 'idle' }, scenario, routes), [1, 1]);
});

test('station positions and route endpoints in the shipped Rome asset match the backend scenario', async () => {
  const map = JSON.parse(await readFile(new URL('../public/data/rome-map.json', import.meta.url), 'utf8'));
  const scenario = JSON.parse(await readFile(new URL('../../benchmarks/rome.json', import.meta.url), 'utf8'));
  assert.equal(map.metadata.oneWayRestrictions, false);
  assert.equal(Object.keys(map.routes).length, scenario.stations.length * (scenario.stations.length - 1));
  for (const from of scenario.stations) {
    assert.deepEqual(map.stations[from.id], [from.x, from.y]);
    for (const to of scenario.stations) if (to.id !== from.id) {
      const route = map.routes[`${from.id}:${to.id}`];
      assert.deepEqual(route.coordinates[0], [from.x, from.y]);
      assert.deepEqual(route.coordinates.at(-1), [to.x, to.y]);
      assert.deepEqual(map.routes[`${to.id}:${from.id}`].coordinates, [...route.coordinates].reverse());
    }
  }
});
