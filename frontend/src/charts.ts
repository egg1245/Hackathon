import type { Algorithm, RunResult } from './contracts';
import { algorithms } from './contracts';

interface Series { color: string; points: { x: number; y: number }[] }

function plot(canvas: HTMLCanvasElement, series: Series[], maxX: number, tick?: number, timeAxis = true): void {
  const ctx = canvas.getContext('2d');
  if (!ctx) return;
  const { width, height } = canvas.getBoundingClientRect(), ratio = Math.min(devicePixelRatio || 1, 2);
  canvas.width = width * ratio; canvas.height = height * ratio; ctx.scale(ratio, ratio);
  const values = series.flatMap(s => s.points.map(p => p.y));
  const min = Math.min(0, ...values), max = Math.max(10, ...values), range = max - min;
  const left = 45, right = width - 12, top = 14, bottom = height - 26;
  const x = (n: number): number => left + n / Math.max(1, maxX) * (right - left);
  const y = (n: number): number => bottom - (n - min) / range * (bottom - top);
  ctx.font = '12px system-ui'; ctx.textBaseline = 'middle';
  for (let i = 0; i < 3; i++) {
    const value = min + range * i / 2;
    ctx.beginPath(); ctx.moveTo(left, y(value)); ctx.lineTo(right, y(value));
    ctx.strokeStyle = '#2c3c47'; ctx.lineWidth = 1; ctx.stroke();
    ctx.fillStyle = '#9bafbb'; ctx.textAlign = 'right'; ctx.fillText(String(Math.round(value)), left - 7, y(value));
  }
  for (const item of series) {
    ctx.beginPath();
    item.points.forEach((point, i) => { if (!i) ctx.moveTo(x(point.x), y(point.y)); else ctx.lineTo(x(point.x), y(point.y)); });
    ctx.strokeStyle = item.color; ctx.lineWidth = 2; ctx.stroke();
  }
  if (tick !== undefined) {
    ctx.beginPath(); ctx.moveTo(x(tick), top); ctx.lineTo(x(tick), bottom);
    ctx.setLineDash([3, 4]); ctx.strokeStyle = '#dde6ed88'; ctx.lineWidth = 1; ctx.stroke(); ctx.setLineDash([]);
  }
  for (let i = 0; i <= 4; i++) {
    ctx.fillStyle = '#9bafbb'; ctx.textAlign = i === 0 ? 'left' : i === 4 ? 'right' : 'center';
    ctx.fillText(timeAxis ? `${String(i * 6).padStart(2, '0')}:00` : String(Math.round(maxX * i / 4)), x(maxX * i / 4), height - 8);
  }
}

export function demandChart(canvas: HTMLCanvasElement, results: Map<Algorithm, RunResult>, tick: number): void {
  plot(canvas, [...results].map(([algorithm, result]) => ({ color: algorithms[algorithm].color,
    points: [{ x: 0, y: 0 }, ...result.snapshots.map(s => ({ x: s.tick + 1, y: s.cumulative_unmet }))],
  })), 96, results.size ? tick + 1 : undefined);
}

export function convergenceChart(canvas: HTMLCanvasElement, result: RunResult | undefined): void {
  const history = result?.convergence_history ?? [];
  plot(canvas, [
    { color: '#91a5b4', points: history.map(p => ({ x: p.iteration, y: p.current_score })) },
    { color: '#c9f36b', points: history.map(p => ({ x: p.iteration, y: p.best_score })) },
  ], history.at(-1)?.iteration ?? 1, undefined, false);
}
