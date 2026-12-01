import './styles/base.css';
import './styles/layout.css';
import './styles/map.css';
import { api } from './api';
import { algorithms } from './contracts';
import type { Algorithm, RomeMap, RunRequest } from './contracts';
import { element, option, text } from './dom';
import { time } from './format';
import { CityMap } from './map';
import { SimulationStore } from './store';
import { render } from './view';

let asset: RomeMap | null = null;
const store = new SimulationStore(api, update);
const map = new CityMap(element<HTMLCanvasElement>('map'), id => { store.selectedStation = id; update(); });
let lastFrame = 0, accumulated = 0;

function update(): void {
  render(store, asset);
  map.setScenario(store.scenario, asset);
  map.update(store.snapshot, store.selectedStation);
}

async function initialize(): Promise<void> {
  store.error = ''; store.busy = true; store.progress = 'Connecting to the simulation API…'; update();
  try {
    const [scenarios, mapAsset] = await Promise.all([api.scenarios(), api.map()]);
    asset = mapAsset;
    const ordered = [...scenarios].sort((a, b) => Number(b.name === 'rome') - Number(a.name === 'rome'));
    element('scenario').replaceChildren(...ordered.map(s => option(s.name, s.name === 'rome' ? 'Rome · real road network' : `${s.name[0].toUpperCase()}${s.name.slice(1)} · synthetic graph`)));
    element<HTMLSelectElement>('scenario').disabled = false;
    text('map-provenance', `${asset.metadata.nodeCount.toLocaleString()} original road nodes; downloaded ${asset.metadata.downloadedAt.slice(0, 10)}. OpenStreetMap contributors, ODbL 1.0.`);
    await store.loadScenario(ordered[0]?.name ?? 'rome');
  } catch (error) {
    store.error = error instanceof Error ? error.message : 'Initialization failed.';
    store.busy = false; store.progress = ''; update();
  }
}

function numberInput(id: string, minimum: number, maximum: number, fallback: number): number {
  const input = element<HTMLInputElement>(id);
  const value = input.value === '' ? fallback : Number(input.value);
  const bounded = Math.max(minimum, Math.min(maximum, Math.trunc(Number.isFinite(value) ? value : fallback)));
  input.value = String(bounded); return bounded;
}

function configure(): void {
  const [hours, minutes] = element<HTMLInputElement>('surge-time').value.split(':').map(Number);
  const tick = Math.max(0, Math.min(95, Math.floor(((hours || 0) * 60 + (minutes || 0)) / 15)));
  element<HTMLInputElement>('surge-time').value = time(tick * 15);
  const changes: Partial<RunRequest> = {
    seed: numberInput('seed', 0, 2147483647, 42),
    is_weekend: element<HTMLSelectElement>('day-type').value === 'weekend',
    use_mlp_forecast: element<HTMLInputElement>('forecast').checked,
    battery_swapping: element<HTMLInputElement>('swapping').checked,
    surge_events: element<HTMLInputElement>('surge-enabled').checked ? [{
      station_id: element<HTMLSelectElement>('surge-station').value,
      tick, extra_demand: numberInput('surge-count', 1, 1000, 20),
    }] : [],
  };
  store.configure(changes);
}

element('scenario').addEventListener('change', () => {
  element<HTMLInputElement>('surge-enabled').checked = false;
  void store.loadScenario(element<HTMLSelectElement>('scenario').value);
});
element('algorithm').addEventListener('change', () => store.selectAlgorithm(element<HTMLSelectElement>('algorithm').value as Algorithm));
for (const id of ['seed', 'day-type', 'forecast', 'swapping', 'surge-enabled', 'surge-station', 'surge-time', 'surge-count']) {
  element(id).addEventListener('change', configure);
}
element('run').onclick = () => { void store.run(); };
element('compare').onclick = () => { void store.run(true); };
element('cancel').onclick = () => store.cancel();
element('retry').onclick = () => {
  if (!asset) void initialize();
  else if (!store.scenario) void store.loadScenario(store.config.scenario);
  else void store.run();
};
element('play').onclick = () => {
  if (store.tick === 95) store.tick = 0;
  store.playing = !store.playing; accumulated = 0; update();
};
element('end').onclick = () => { store.playing = false; store.seek(95); };
element('timeline').addEventListener('input', () => {
  store.playing = false; store.seek(Number(element<HTMLInputElement>('timeline').value));
});
element('station').addEventListener('change', () => {
  store.selectedStation = element<HTMLSelectElement>('station').value; update();
});
element('comparison-body').addEventListener('click', event => {
  const target = event.target;
  if (!(target instanceof HTMLElement)) return;
  const name = target.closest<HTMLButtonElement>('button[data-algorithm]')?.dataset.algorithm;
  if (name && Object.hasOwn(algorithms, name)) store.selectAlgorithm(name as Algorithm);
});
element('zoom-in').onclick = () => map.zoom(1.35);
element('zoom-out').onclick = () => map.zoom(1 / 1.35);
element('map-fit').onclick = () => map.fit();
for (const id of ['about', 'assumptions']) element(id).onclick = () => element<HTMLDialogElement>('about-dialog').showModal();
element('close-dialog').onclick = () => element<HTMLDialogElement>('about-dialog').close();
element('export').onclick = () => {
  const payload = { map: store.config.scenario === 'rome' ? asset?.metadata : null,
    results: Object.fromEntries(store.results), note: 'Full-day backend results. Synthetic demand; Rome uses bidirectional roads.' };
  const url = URL.createObjectURL(new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' }));
  const link = document.createElement('a'); link.href = url;
  link.download = `rebalance-${store.config.scenario}-seed-${store.config.seed}.json`; link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
};
document.addEventListener('visibilitychange', () => { if (document.hidden) { store.playing = false; update(); } });
window.addEventListener('resize', update);
function animate(timestamp: number): void {
  if (store.playing && store.result) {
    accumulated += Math.min(0.25, (timestamp - lastFrame) / 1000) * Number(element<HTMLSelectElement>('speed').value);
    if (accumulated >= 1) {
      const step = Math.floor(accumulated); accumulated -= step;
      if (store.tick + step >= 95) store.playing = false;
      store.seek(store.tick + step);
    }
  }
  lastFrame = timestamp; requestAnimationFrame(animate);
}
void initialize(); requestAnimationFrame(animate);
