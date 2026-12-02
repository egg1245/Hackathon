import './style.css';
import { api } from './api';
import { Experiment, ranked } from './state';
import { LiveController } from './live';
import { algorithms, names } from './v2-types';
import type { Algorithm, CaseSummary, Run, Settings } from './v2-types';

function el<T extends HTMLElement = HTMLElement>(id: string): T {
  const found = document.getElementById(id);
  if (!found) throw new Error(`Missing element ${id}`);
  return found as T;
}
const experiment = new Experiment(api, render);
const iframe = el<HTMLIFrameElement>('visualizer');
let cases: CaseSummary[] = [], shown: Run | undefined, shownCase: object | null = null;
let ready = false;
let sentId = 0;
const live = new LiveController(iframe, () => ({ ...experiment.settings, algorithm: experiment.selected }), () => {
  render(); if (!live.active) send();
});
const format = (n: number): string => n.toLocaleString('en-GB', { maximumFractionDigits: 2 });

function send(): void {
  if (!ready || !experiment.case) return;
  if (live.active) { live.syncFrame(true); return; }
  iframe.contentWindow?.postMessage({ type: 'benchmark-v2', requestId: ++sentId, case: experiment.case,
    solution: experiment.result?.solution ?? null, name: experiment.result ? names[experiment.selected] : '—' }, location.origin);
}
function render(): void {
  const { busy, result, error, progress } = experiment;
  el('status').textContent = live.active ? 'Online demonstration active. Offline benchmark results are retained separately.'
    : error || progress || (result ? 'Evaluated by the official Python evaluator.' : 'Ready to solve.');
  el('status').dataset.error = String(!!error);
  el('retry').hidden = !error;
  el<HTMLButtonElement>('solve').disabled = busy || !experiment.case || live.active;
  el<HTMLButtonElement>('compare').disabled = busy || !experiment.case || live.active;
  el('cancel').hidden = !busy;
  el<HTMLButtonElement>('download-case').disabled = !experiment.case;
  el<HTMLButtonElement>('download-solution').disabled = !result;
  el<HTMLButtonElement>('download-evaluation').disabled = !result;
  const summary = cases.find(c => c.id === experiment.settings.case_id);
  el('title').textContent = experiment.case?.id ?? 'Loading case…';
  el('source').textContent = summary?.source === 'custom' ? 'CUSTOM · NOT IN OFFICIAL CORPUS' : 'OFFICIAL CASE';
  el('case-summary').textContent = experiment.case ? `${experiment.case.nodes.length.toLocaleString()} nodes · ${experiment.case.stations.length} stations · ${experiment.case.trucks.length} vans · ${experiment.case.deadline_minutes} min deadline` : '';
  el('provenance').replaceChildren();
  if (experiment.case?.provenance) {
    const link = document.createElement('a'); link.href = 'https://www.openstreetmap.org/copyright';
    link.textContent = '© OpenStreetMap contributors · ODbL 1.0'; link.target = '_blank'; link.rel = 'noreferrer';
    el('provenance').append(link, document.createTextNode(' · Real directed roads; synthetic stocks, traffic times and closures.'));
  }
  const e = result?.evaluation;
  const metrics = [['Complete', e ? (e.complete ? 'Yes' : 'No — incomplete') : '—'],
    ['Distance', e ? `${format(e.distance_km)} km` : '—'],
    ['Makespan', e ? `${format(e.makespan_minutes)} min` : '—'],
    ['Remaining deficit', e ? String(e.unmet_target) : '—']];
  el('metrics').replaceChildren(...metrics.map(([label, value]) => {
    const group = document.createElement('div'), title = document.createElement('small'), number = document.createElement('strong');
    title.textContent = label; number.textContent = value; group.append(title, number); return group;
  }));
  const body = el('comparison'); body.replaceChildren();
  for (const run of ranked([...experiment.runs.values()])) {
    const row = document.createElement('tr');
    row.className = run.algorithm === experiment.selected ? 'selected' : '';
    const evaluation = run.evaluation;
    for (const value of [names[run.algorithm], evaluation.complete ? 'Complete' : 'Incomplete · unranked',
      format(evaluation.distance_km), format(evaluation.makespan_minutes), evaluation.unmet_target]) {
      const cell = document.createElement('td'); cell.textContent = String(value); row.append(cell);
    }
    const cell = document.createElement('td'), button = document.createElement('button');
    button.disabled = live.active;
    button.textContent = 'View'; button.className = 'secondary'; button.onclick = () => {
      experiment.selected = run.algorithm; el<HTMLSelectElement>('algorithm').value = run.algorithm; render();
    }; cell.append(button); row.append(cell); body.append(row);
  }
  if (shown !== result || shownCase !== experiment.case) {
    shown = result; shownCase = experiment.case;
    if (experiment.case) send();
    else { sentId++; iframe.contentWindow?.postMessage({ type: 'benchmark-v2-clear' }, location.origin); }
  }
}
function settings(): Settings {
  return { case_id: el<HTMLSelectElement>('case').value,
    seed: Number(el<HTMLInputElement>('seed').value), iterations: Number(el<HTMLInputElement>('iterations').value) };
}
async function configure(): Promise<void> {
  if (el<HTMLFormElement>('config').reportValidity()) { live.reset(); await experiment.configure(settings()); }
}
function fillCases(): void {
  const filter = el<HTMLInputElement>('filter').value.toLowerCase(), selected = experiment.settings.case_id;
  const matches = cases.filter(c => c.id === selected || `${c.id} ${c.source}`.toLowerCase().includes(filter));
  el('case').replaceChildren(...matches.map(c => new Option(`${c.id} · ${c.source}`, c.id)));
  el<HTMLSelectElement>('case').value = selected;
}
async function initialize(): Promise<void> {
  try {
    cases = await api.cases(); fillCases(); el<HTMLSelectElement>('case').disabled = false;
    await configure();
  } catch (error) { experiment.error = String(error); render(); }
}
el('filter').addEventListener('input', fillCases);
for (const id of ['case', 'seed', 'iterations']) el(id).addEventListener('change', () => { void configure(); });
el('algorithm').addEventListener('change', () => {
  const value = el<HTMLSelectElement>('algorithm').value as Algorithm;
  if (algorithms.includes(value)) { live.reset(); experiment.selected = value; render(); send(); }
});
el('config').addEventListener('submit', event => { event.preventDefault(); if (!live.active) void experiment.run(); });
el('compare').onclick = () => { if (el<HTMLFormElement>('config').reportValidity()) void experiment.run(true); };
el('cancel').onclick = () => experiment.cancel();
el('retry').onclick = () => { if (!cases.length) void initialize(); else if (!experiment.case) void configure(); else void experiment.run(); };
function download(suffix: string, value: unknown): void {
  const url = URL.createObjectURL(new Blob([JSON.stringify(value, null, 2)], { type: 'application/json' }));
  const link = document.createElement('a'); link.href = url;
  link.download = `${experiment.settings.case_id}.${suffix}.json`; link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
el('download-case').onclick = () => download('case', experiment.case);
el('download-solution').onclick = () => download('solution', experiment.result?.solution);
el('download-evaluation').onclick = () => download('evaluation', experiment.result?.evaluation);
iframe.addEventListener('load', () => { ready = true; send(); });
window.addEventListener('message', event => {
  if (event.origin !== location.origin || event.source !== iframe.contentWindow) return;
  if (event.data?.type === 'live-road-selection' && live.active) {
    live.selectRoads(event.data.edge_ids); return;
  }
  if (event.data?.type === 'v2-ready') { ready = true; send(); }
  if (event.data?.type === 'v2-evaluated' && event.data.requestId === sentId && experiment.result) {
    const expected = experiment.result.evaluation, actual = event.data.metrics;
    if (!actual || actual.complete !== expected.complete
      || Math.abs(actual.distance_km - expected.distance_km) > 1e-6
      || Math.abs(actual.makespan_minutes - expected.makespan_minutes) > 1e-6) {
      experiment.error = 'Visualizer replay differs from the official Python evaluation.'; render();
    }
  }
});
void initialize();
