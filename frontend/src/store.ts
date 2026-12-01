import { algorithmOrder, algorithms } from './contracts.js';
import type { Algorithm, RunRequest, RunResult, Scenario, Snapshot } from './contracts.js';

interface Backend {
  scenario(name: string, signal: AbortSignal): Promise<Scenario>;
  simulate(request: RunRequest, signal: AbortSignal): Promise<RunResult>;
}

export class SimulationStore {
  config: RunRequest = { scenario: 'rome', algorithm: 'sa', seed: 42, is_weekend: false,
    use_mlp_forecast: true, battery_swapping: true, surge_events: [] };
  scenario: Scenario | null = null;
  results = new Map<Algorithm, RunResult>();
  tick = 0;
  playing = false;
  busy = false;
  progress = '';
  error = '';
  selectedStation = '';
  private controller = new AbortController();
  private revision = 0;

  constructor(private backend: Backend, private notify: () => void) {}
  get result(): RunResult | undefined { return this.results.get(this.config.algorithm); }
  get snapshot(): Snapshot | undefined { return this.result?.snapshots[this.tick]; }

  cancel(): void {
    this.controller.abort(); this.controller = new AbortController(); this.revision++;
    this.busy = false; this.progress = ''; this.playing = false;
    this.notify();
  }

  async loadScenario(name: string): Promise<void> {
    this.cancel();
    const revision = this.revision;
    this.config = { ...this.config, scenario: name, surge_events: [] };
    this.results.clear(); this.scenario = null; this.error = ''; this.tick = 0;
    this.busy = true; this.progress = 'Loading scenario…'; this.notify();
    try {
      const scenario = await this.backend.scenario(name, this.controller.signal);
      if (revision !== this.revision) return;
      this.scenario = scenario; this.selectedStation = scenario.stations[0]?.id ?? '';
    } catch (error) {
      if (revision === this.revision) this.error = error instanceof Error ? error.message : 'Could not load scenario.';
    } finally {
      if (revision === this.revision) { this.busy = false; this.progress = ''; this.notify(); }
    }
  }

  configure(changes: Partial<Omit<RunRequest, 'scenario' | 'algorithm'>>): void {
    this.cancel(); this.config = { ...this.config, ...changes };
    this.results.clear(); this.tick = 0; this.error = ''; this.notify();
  }

  selectAlgorithm(algorithm: Algorithm): void {
    this.playing = false; this.config = { ...this.config, algorithm }; this.error = ''; this.notify();
  }

  seek(tick: number): void {
    this.tick = Math.max(0, Math.min(95, Math.floor(tick))); this.notify();
  }

  async run(compare = false): Promise<void> {
    if (!this.scenario || this.busy) return;
    this.cancel();
    const revision = this.revision, signal = this.controller.signal;
    const config = structuredClone(this.config);
    const requested = compare ? algorithmOrder : [config.algorithm];
    this.busy = true; this.error = ''; this.notify();
    try {
      for (const [index, algorithm] of requested.entries()) {
        if (this.results.has(algorithm)) continue;
        this.progress = `${compare ? `${index + 1} / 4 · ` : ''}${algorithms[algorithm].name}…`;
        this.notify();
        const result = await this.backend.simulate({ ...config, algorithm }, signal);
        if (revision !== this.revision) return;
        if (result.snapshots.length !== 96 || result.config.algorithm !== algorithm
          || result.scenario_name !== config.scenario) throw new Error('API returned an unexpected simulation result.');
        this.results.set(algorithm, result);
      }
      this.tick = 0;
    } catch (error) {
      if (revision === this.revision) this.error = error instanceof Error ? error.message : 'Simulation failed.';
    } finally {
      if (revision === this.revision) { this.busy = false; this.progress = ''; this.notify(); }
    }
  }
}
