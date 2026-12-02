import type { Algorithm, Settings } from './v2-types';
import type { LiveExport, LiveSnapshot, LiveStart } from './live-types';

function el<T extends HTMLElement = HTMLElement>(id: string): T {
  const found = document.getElementById(id);
  if (!found) throw new Error(`Missing live control ${id}`);
  return found as T;
}
async function request<T>(path: string, method = 'GET', body?: object): Promise<T> {
  const response = await fetch('/api/v2/live' + path, { method,
    headers: body ? { 'Content-Type': 'application/json' } : undefined,
    body: body ? JSON.stringify(body) : undefined });
  if (!response.ok) {
    const data: { detail?: string } = await response.json();
    throw new Error(data.detail ?? `Live request failed: ${response.status}`);
  }
  return response.json() as Promise<T>;
}

export class LiveController {
  private session: LiveStart | null = null;
  private busy = false;
  private starting = false;
  private playing = false;
  private playback = 0;
  private generation = 0;
  private message = 'Start an online session. Scheduled closures are hidden from the planner until they occur.';
  constructor(
    private frame: HTMLIFrameElement,
    private settings: () => Settings & { algorithm: Algorithm },
    private changed: () => void,
  ) {
    el('live-start').onclick = () => { void this.start(); };
    el('live-step').onclick = () => { this.playing = false; this.playback++; void this.step(); };
    el('live-play').onclick = () => {
      this.playing = !this.playing; this.playback++; this.render();
      if (this.playing) void this.play(this.playback);
    };
    el('live-stop').onclick = () => { this.reset(); this.changed(); };
    el('live-close').onclick = () => {
      const ids = el<HTMLInputElement>('live-road').value.split(',').map(s => s.trim()).filter(Boolean);
      void this.close(ids);
    };
    for (const key of ['case', 'solution', 'reroute_log', 'evaluation'] as const) {
      el(`live-export-${key}`).onclick = () => { void this.export(key); };
    }
    this.render();
  }
  get active(): boolean { return !!this.session || this.starting; }
  selectRoads(edgeIds: string[]): void { el<HTMLInputElement>('live-road').value = edgeIds.join(', '); }
  reset(): void {
    this.generation++; this.playback++; this.playing = false; this.busy = false; this.starting = false;
    if (this.session) void request(`/${this.session.session_id}`, 'DELETE').catch(() => {});
    this.session = null; this.message = 'Online session stopped. Benchmark results are unchanged.';
    this.frame.contentWindow?.postMessage({ type: 'live-stop' }, location.origin);
    this.render();
  }
  private async start(): Promise<void> {
    this.reset(); const generation = this.generation;
    this.starting = this.busy = true; this.message = 'Planning with no future closure information…';
    this.render(); this.changed();
    try {
      const session = await request<LiveStart>('', 'POST', this.settings());
      if (generation !== this.generation) {
        void request(`/${session.session_id}`, 'DELETE').catch(() => {}); return;
      }
      this.session = session;
      this.message = 'Live session started. Advance time, or close a road while vans move.';
      this.syncFrame(true);
    } catch (error) { if (generation === this.generation) this.message = String(error); }
    finally {
      if (generation === this.generation) { this.busy = this.starting = false; this.render(); this.changed(); }
    }
  }
  syncFrame(initial = false): void {
    if (!this.session) return;
    this.frame.contentWindow?.postMessage({ type: 'live-state', sessionId: this.session.session_id,
      case: initial ? this.session.case : undefined, plan: initial ? this.session.plan : undefined,
      snapshot: this.session.snapshot }, location.origin);
  }
  private async mutate(action: 'advance' | 'closures', values: object): Promise<void> {
    if (!this.session || this.busy) return;
    const { session_id, snapshot } = this.session, generation = this.generation;
    this.busy = true; this.render();
    try {
      const next = await request<LiveSnapshot>(`/${session_id}/${action}`, 'POST', { revision: snapshot.revision, ...values });
      if (generation !== this.generation || !this.session) return;
      this.session.snapshot = next;
      this.message = next.complete ? 'Live run completed. Exported routes will be checked by the official evaluator.'
        : next.terminal ? 'The live run is blocked or incomplete. It is not a valid complete solution.'
          : `Online time: ${next.minute.toFixed(2)} min. Only revealed closures are known to the planner.`;
      if (next.terminal) this.playing = false;
      this.syncFrame();
    } catch (error) { if (generation === this.generation) { this.playing = false; this.message = String(error); } }
    finally { if (generation === this.generation) { this.busy = false; this.render(); } }
  }
  private async step(): Promise<void> {
    if (!this.session || this.session.snapshot.terminal) return;
    const step = Number(el<HTMLSelectElement>('live-speed').value);
    await this.mutate('advance', { until_minute: this.session.snapshot.minute + step });
  }
  private async play(playback: number): Promise<void> {
    const generation = this.generation;
    while (this.playing && generation === this.generation && playback === this.playback) {
      if (!this.busy) await this.step();
      await new Promise(resolve => setTimeout(resolve, 300));
    }
  }
  async close(edgeIds: string[]): Promise<void> {
    if (!this.session || this.busy) return;
    await this.mutate('closures', { edge_ids: edgeIds });
  }
  private async export(key: keyof Pick<LiveExport, 'case' | 'solution' | 'evaluation' | 'reroute_log'>): Promise<void> {
    if (!this.session) return;
    try {
      const data = await request<LiveExport>(`/${this.session.session_id}/export`);
      const blob = new Blob([JSON.stringify(data[key], null, 2)], { type: 'application/json' });
      const url = URL.createObjectURL(blob), link = document.createElement('a'); link.href = url;
      link.download = `${data.case.id}.online.${key}.json`; link.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (error) { this.message = String(error); this.render(); }
  }
  private render(): void {
    const snapshot = this.session?.snapshot;
    el('live-status').textContent = this.message;
    el('live-play').textContent = this.playing ? 'Pause live' : 'Play live';
    el<HTMLButtonElement>('live-start').disabled = this.busy;
    el<HTMLButtonElement>('live-stop').disabled = !this.active;
    for (const id of ['live-step', 'live-play']) el<HTMLButtonElement>(id).disabled = !snapshot || snapshot.terminal || this.busy;
    el<HTMLButtonElement>('live-close').disabled = !snapshot || snapshot.minute <= 0 || snapshot.terminal || this.busy;
    for (const key of ['case', 'solution', 'reroute_log', 'evaluation']) {
      el<HTMLButtonElement>(`live-export-${key}`).disabled = !snapshot?.complete || this.busy;
    }
    el('live-metrics').textContent = snapshot ? `Elapsed ${snapshot.minute.toFixed(2)} min · Travelled ${snapshot.metrics.distance_km.toFixed(2)} km · Deficit ${snapshot.metrics.unmet_target} · Replans ${snapshot.reroutes.length}` : 'No online session yet.';
    const log = el('live-log'); log.replaceChildren();
    for (const event of snapshot?.revealed_events ?? []) {
      const li = document.createElement('li'); li.textContent = `${event.at_minute.toFixed(2)} min: revealed closure ${event.edge_ids.join(', ')}`; log.append(li);
    }
    for (const event of snapshot?.reroutes ?? []) {
      const li = document.createElement('li'); li.textContent = `${event.at_minute.toFixed(2)} min · ${event.truck_id} at ${event.node_id}: ${event.old_edge_ids.join(' → ')} replaced by ${event.new_edge_ids?.join(' → ') ?? 'NO FEASIBLE ROUTE'}`; log.append(li);
    }
    const vans = el('live-vans'); vans.replaceChildren();
    for (const van of Object.values(snapshot?.states ?? {})) {
      const row = document.createElement('p');
      row.textContent = `${van.truck_id}: ${van.active_edge ? `on ${van.active_edge.edge_id}` : `at ${van.node}`} · load ${van.load}/10${van.blocked ? ` · BLOCKED: ${van.blocked}` : ''}`;
      if (van.remaining_edge_ids[0]) {
        const button = document.createElement('button'); button.className = 'secondary';
        button.textContent = `Select next road ${van.remaining_edge_ids[0]}`;
        button.onclick = () => { el<HTMLInputElement>('live-road').value = van.remaining_edge_ids[0]; };
        row.append(button);
      }
      vans.append(row);
    }
  }
}
