import type { Point, RomeMap, Scenario, Snapshot } from './contracts';
import { roadVanPosition } from './geometry';

export class CityMap {
  private ctx: CanvasRenderingContext2D;
  private base = document.createElement('canvas');
  private scenario: Scenario | null = null;
  private asset: RomeMap | null = null;
  private snapshot: Snapshot | undefined;
  private selected = '';
  private center: Point = [0, 0];
  private scale = 40;
  private width = 0;
  private height = 0;
  private ratio = 1;
  private touched = false;
  private drag: { x: number; y: number; center: Point; moved: boolean } | null = null;

  constructor(private canvas: HTMLCanvasElement, private onSelect: (id: string) => void) {
    const context = canvas.getContext('2d');
    if (!context) throw new Error('Canvas rendering is unavailable.');
    this.ctx = context;
    new ResizeObserver(() => this.resize()).observe(canvas);
    canvas.addEventListener('wheel', event => {
      event.preventDefault(); this.zoom(Math.exp(-event.deltaY * 0.0015), [event.offsetX, event.offsetY]);
    }, { passive: false });
    canvas.addEventListener('pointerdown', event => {
      this.drag = { x: event.clientX, y: event.clientY, center: [...this.center], moved: false };
      canvas.setPointerCapture(event.pointerId);
    });
    canvas.addEventListener('pointermove', event => {
      if (!this.drag) return;
      const dx = event.clientX - this.drag.x, dy = event.clientY - this.drag.y;
      this.drag.moved ||= Math.hypot(dx, dy) > 4; this.touched ||= this.drag.moved;
      this.center = [this.drag.center[0] - dx / this.scale, this.drag.center[1] + dy / this.scale];
      this.background(); this.draw();
    });
    canvas.addEventListener('pointerup', event => {
      if (!this.drag?.moved && this.scenario) {
        const rect = canvas.getBoundingClientRect();
        const x = event.clientX - rect.left, y = event.clientY - rect.top;
        const hit = this.scenario.stations.map(s => ({ id: s.id, p: this.screen([s.x, s.y]) }))
          .map(s => ({ id: s.id, distance: Math.hypot(s.p[0] - x, s.p[1] - y) }))
          .sort((a, b) => a.distance - b.distance)[0];
        if (hit && hit.distance < 24) this.onSelect(hit.id);
      }
      this.drag = null;
    });
    canvas.addEventListener('pointercancel', () => { this.drag = null; });
  }

  setScenario(scenario: Scenario | null, asset: RomeMap | null): void {
    if (this.scenario === scenario && this.asset === asset) return;
    this.scenario = scenario; this.asset = asset; this.touched = false;
    this.resize();
  }
  update(snapshot: Snapshot | undefined, selected: string): void {
    this.snapshot = snapshot; this.selected = selected; this.draw();
  }
  fit(): void { this.touched = false; this.resize(); }
  zoom(factor: number, anchor: Point = [this.width / 2, this.height / 2]): void {
    this.touched = true;
    const next = Math.max(10, Math.min(1400, this.scale * factor));
    this.center[0] += (anchor[0] - this.width / 2) * (1 / this.scale - 1 / next);
    this.center[1] -= (anchor[1] - this.height / 2) * (1 / this.scale - 1 / next);
    this.scale = next; this.background(); this.draw();
  }
  private screen([x, y]: Point): Point {
    return [(x - this.center[0]) * this.scale + this.width / 2, (this.center[1] - y) * this.scale + this.height / 2];
  }
  private resize(): void {
    const rect = this.canvas.getBoundingClientRect();
    this.width = rect.width; this.height = rect.height; this.ratio = Math.min(devicePixelRatio || 1, 2);
    if (!this.touched && this.scenario) {
      const xs = this.scenario.stations.map(s => s.x), ys = this.scenario.stations.map(s => s.y);
      const left = Math.min(...xs), right = Math.max(...xs), bottom = Math.min(...ys), top = Math.max(...ys);
      this.center = [(left + right) / 2, (bottom + top) / 2];
      this.scale = Math.min((this.width - 100) / Math.max(1, right - left), (this.height - 210) / Math.max(1, top - bottom));
    }
    for (const canvas of [this.canvas, this.base]) {
      canvas.width = Math.round(this.width * this.ratio); canvas.height = Math.round(this.height * this.ratio);
    }
    this.background(); this.draw();
  }
  private line(ctx: CanvasRenderingContext2D, points: Point[]): void {
    points.forEach((point, index) => {
      const [x, y] = this.screen(point);
      if (index === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
    });
  }
  private background(): void {
    const ctx = this.base.getContext('2d');
    if (!ctx || !this.width) return;
    ctx.setTransform(this.ratio, 0, 0, this.ratio, 0, 0);
    ctx.fillStyle = '#111c25'; ctx.fillRect(0, 0, this.width, this.height);
    ctx.lineJoin = 'round'; ctx.lineCap = 'round';
    if (this.scenario?.name === 'rome' && this.asset) {
      for (const major of [false, true]) {
        ctx.beginPath();
        for (const road of this.asset.roads) if (road.major === major) this.line(ctx, road.coordinates);
        ctx.strokeStyle = major ? '#405867' : '#2b3d4a'; ctx.lineWidth = major ? 1.4 : 0.8; ctx.stroke();
      }
    } else if (this.scenario) {
      const stations = new Map(this.scenario.stations.map(s => [s.id, s]));
      ctx.beginPath();
      for (const edge of this.scenario.edges) {
        const a = stations.get(edge.source), b = stations.get(edge.target);
        if (a && b) this.line(ctx, [[a.x, a.y], [b.x, b.y]]);
      }
      ctx.strokeStyle = '#3a5363'; ctx.lineWidth = 2; ctx.stroke();
    }
  }
  private draw(): void {
    const ctx = this.ctx;
    ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.drawImage(this.base, 0, 0);
    ctx.setTransform(this.ratio, 0, 0, this.ratio, 0, 0);
    if (!this.scenario) return;
    const isRome = this.scenario.name === 'rome' && this.asset;
    for (const van of this.snapshot?.vans ?? []) {
      if (!van.target_station_id) continue;
      const route = isRome ? this.asset?.routes[`${van.current_station_id}:${van.target_station_id}`] : null;
      const target = this.scenario.stations.find(s => s.id === van.target_station_id);
      const points: Point[] = route?.coordinates ?? (target ? [[van.x, van.y], [target.x, target.y]] : []);
      ctx.beginPath(); this.line(ctx, points); ctx.strokeStyle = '#87caff44'; ctx.lineWidth = 7; ctx.stroke();
      ctx.strokeStyle = '#87caff'; ctx.lineWidth = 2; ctx.stroke();
    }
    const labels: { x: number; y: number; w: number }[] = [];
    const ordered = [...this.scenario.stations].sort((a, b) => Number(b.id === this.selected) - Number(a.id === this.selected));
    const states = new Map(this.snapshot?.stations.map(s => [s.station_id, s]));
    for (const station of ordered) {
      const [x, y] = this.screen([station.x, station.y]);
      if (x < -40 || y < -40 || x > this.width + 40 || y > this.height + 40) continue;
      const state = states.get(station.id), count = state?.usable_scooters ?? station.initial_scooters;
      const color = count === 0 ? '#ff8b82' : station.zone_type === 'service_hub' ? '#b7a3ff' : count <= 2 ? '#e8b96f' : '#c9f36b';
      if (station.id === this.selected) {
        ctx.beginPath(); ctx.arc(x, y, 20, 0, Math.PI * 2); ctx.strokeStyle = color + '88'; ctx.lineWidth = 1; ctx.stroke();
      }
      ctx.beginPath(); ctx.arc(x, y, 12, 0, Math.PI * 2); ctx.fillStyle = '#101b23'; ctx.fill();
      ctx.strokeStyle = color; ctx.lineWidth = 1.8; ctx.stroke();
      ctx.font = '600 12px system-ui'; ctx.textAlign = 'center'; ctx.textBaseline = 'middle'; ctx.fillStyle = color;
      ctx.fillText(String(count), x, y);
      ctx.font = '12px system-ui';
      const w = ctx.measureText(station.name).width + 10, label = { x: x - w / 2, y: y + 17, w };
      const overlap = labels.some(b => label.x < b.x + b.w && label.x + w > b.x && Math.abs(label.y - b.y) < 21);
      const coversHub = ordered.some(s => {
        const [px, py] = this.screen([s.x, s.y]);
        return s.id !== station.id && px + 13 > label.x && px - 13 < label.x + w && py + 13 > label.y && py - 13 < label.y + 19;
      });
      if (station.id === this.selected || (!overlap && !coversHub)) {
        ctx.fillStyle = '#111c25e8'; ctx.fillRect(label.x, label.y, w, 19);
        ctx.fillStyle = '#c1d0da'; ctx.fillText(station.name, x, label.y + 9); labels.push(label);
      }
    }
    const vans = this.snapshot?.vans ?? this.scenario.vans.map(v => {
      const st = this.scenario?.stations.find(s => s.id === v.start_station_id);
      return { van_id: v.id, x: st?.x ?? 0, y: st?.y ?? 0, current_station_id: v.start_station_id,
        target_station_id: null, status: 'idle' as const, load: 0, capacity: v.capacity, avg_battery: 0, distance_km: 0 };
    });
    for (const van of vans) {
      const point = isRome && this.asset ? roadVanPosition(van, this.scenario, this.asset.routes) : [van.x, van.y] as Point;
      const [x, y] = this.screen(point);
      ctx.fillStyle = '#87caff'; ctx.beginPath(); ctx.roundRect(x - 11, y - 8, 22, 16, 3); ctx.fill();
      ctx.fillStyle = '#122636'; ctx.font = 'bold 10px system-ui'; ctx.fillText(van.van_id, x, y);
    }
    const kilometres = this.scale > 150 ? 0.25 : 1, length = kilometres * this.scale;
    ctx.strokeStyle = '#95afbf'; ctx.lineWidth = 1; ctx.beginPath();
    ctx.moveTo(this.width - 24 - length, this.height - 60); ctx.lineTo(this.width - 24, this.height - 60); ctx.stroke();
    ctx.fillStyle = '#b1c2cd'; ctx.font = '12px system-ui'; ctx.textAlign = 'right';
    ctx.fillText(kilometres === 1 ? '1 km' : '250 m', this.width - 24, this.height - 73);
  }
}
