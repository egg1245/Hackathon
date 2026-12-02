import { algorithms } from './v2-types.js';
import type { Algorithm, Case, Run, Settings, SolveRequest } from './v2-types.js';

interface Backend {
  case(id: string, signal: AbortSignal): Promise<Case>;
  solve(settings: SolveRequest, signal: AbortSignal): Promise<Run>;
}
export function ranked(runs: Run[]): Run[] {
  return [...runs].sort((a, b) => Number(b.evaluation.complete) - Number(a.evaluation.complete)
    || (a.evaluation.complete && b.evaluation.complete ? a.evaluation.distance_km - b.evaluation.distance_km
      || a.evaluation.makespan_minutes - b.evaluation.makespan_minutes : 0));
}
export class Experiment {
  settings: Settings = { case_id: 'rome_morning', seed: 42, iterations: 80 };
  selected: Algorithm = 'greedy';
  case: Case | null = null;
  runs = new Map<Algorithm, Run>();
  busy = false;
  progress = '';
  error = '';
  private revision = 0;
  private controller = new AbortController();
  constructor(private backend: Backend, private notify: () => void) {}
  get result(): Run | undefined { return this.runs.get(this.selected); }
  cancel(): void {
    this.revision++; this.controller.abort(); this.controller = new AbortController();
    this.busy = false; this.progress = ''; this.notify();
  }
  async configure(settings: Settings): Promise<void> {
    this.cancel(); const version = this.revision;
    const changed = settings.case_id !== this.settings.case_id || !this.case;
    this.settings = { ...settings }; this.runs.clear(); this.error = '';
    if (!changed) { this.notify(); return; }
    this.case = null; this.busy = true; this.progress = 'Loading case…'; this.notify();
    try {
      const data = await this.backend.case(settings.case_id, this.controller.signal);
      if (version === this.revision) this.case = data;
    } catch (error) {
      if (version === this.revision) this.error = String(error);
    } finally {
      if (version === this.revision) { this.busy = false; this.progress = ''; this.notify(); }
    }
  }
  async run(compare = false): Promise<void> {
    if (this.busy || !this.case) return;
    this.cancel(); const version = this.revision;
    this.busy = true; this.error = ''; this.notify();
    try {
      for (const algorithm of compare ? algorithms : [this.selected]) {
        if (this.runs.has(algorithm)) continue;
        this.progress = `Solving ${algorithm}…`; this.notify();
        const run = await this.backend.solve({ ...this.settings, algorithm }, this.controller.signal);
        if (version !== this.revision) return;
        if (run.case_id !== this.settings.case_id || run.algorithm !== algorithm
          || run.path_mode !== 'explicit') throw new Error('Unexpected API result');
        this.runs.set(algorithm, run); this.notify();
      }
    } catch (error) {
      if (version === this.revision) this.error = String(error);
    } finally {
      if (version === this.revision) { this.busy = false; this.progress = ''; this.notify(); }
    }
  }
}
