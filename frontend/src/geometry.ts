import type { Point, RoadRoute, Scenario, VanSnapshot } from './contracts.js';

export const gap = (a: Point, b: Point): number => Math.hypot(a[0] - b[0], a[1] - b[1]);

export function alongPolyline(points: Point[], fraction: number): Point {
  if (!points.length) throw new Error('Empty road geometry');
  if (fraction <= 0 || points.length === 1) return points[0];
  if (fraction >= 1) return points[points.length - 1];
  const lengths = points.slice(1).map((p, i) => gap(points[i], p));
  let remaining = lengths.reduce((sum, length) => sum + length, 0) * fraction;
  for (let i = 0; i < lengths.length; i++) {
    if (remaining <= lengths[i] && lengths[i] > 0) {
      const t = remaining / lengths[i], a = points[i], b = points[i + 1];
      return [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t];
    }
    remaining -= lengths[i];
  }
  return points[points.length - 1];
}

/** Rome's complete station graph has direct edges for every pair. The API's
 * straight-edge progress can therefore be mapped onto the matching road curve. */
export function roadVanPosition(van: VanSnapshot, scenario: Scenario, routes: Record<string, RoadRoute>): Point {
  const from = scenario.stations.find(s => s.id === van.current_station_id);
  const to = scenario.stations.find(s => s.id === van.target_station_id);
  const route = routes[`${van.current_station_id}:${van.target_station_id}`];
  if (!from || !to || !route || van.status !== 'moving') return [van.x, van.y];
  const dx = to.x - from.x, dy = to.y - from.y, squared = dx * dx + dy * dy;
  if (!squared) return [van.x, van.y];
  const fraction = Math.max(0, Math.min(1, ((van.x - from.x) * dx + (van.y - from.y) * dy) / squared));
  return alongPolyline(route.coordinates, fraction);
}
