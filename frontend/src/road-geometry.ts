export type Point = [number, number];
interface Node { x_km: number; y_km: number }
interface Edge { geometry?: Point[] }
const cache = new WeakMap<Edge, Point[]>();
const distance = (a: Point, b: Point): number => Math.hypot(a[0] - b[0], a[1] - b[1]);

export function roadShape(edge: Edge, from: Node, to: Node): Point[] {
  const cached = cache.get(edge);
  if (cached) return cached;
  let shape: Point[] = edge.geometry?.length ? edge.geometry : [[from.x_km, from.y_km], [to.x_km, to.y_km]];
  const origin: Point = [from.x_km, from.y_km];
  if (distance(origin, shape[0]) > distance(origin, shape[shape.length - 1])) shape = [...shape].reverse();
  cache.set(edge, shape); return shape;
}
export function sampleRoad(edge: Edge, from: Node, to: Node, fraction: number): { x: number; y: number } {
  const points = roadShape(edge, from, to);
  const lengths = points.slice(1).map((p, i) => distance(points[i], p));
  let remaining = lengths.reduce((sum, length) => sum + length, 0) * Math.max(0, Math.min(1, fraction));
  for (let i = 0; i < lengths.length; i++) {
    if (remaining <= lengths[i] && lengths[i] > 0) {
      const ratio = remaining / lengths[i], a = points[i], b = points[i + 1];
      return { x: a[0] + (b[0] - a[0]) * ratio, y: a[1] + (b[1] - a[1]) * ratio };
    }
    remaining -= lengths[i];
  }
  const end = points[points.length - 1]; return { x: end[0], y: end[1] };
}
