import { request, type Algorithm, type Comparison, type Metrics, type ScenarioSummary, type Simulation } from './api';
import visualizerHtml from '../visualizer/index.html?raw';
import './style.css';

function element<T extends HTMLElement>(selector: string): T {
  const found = document.querySelector<T>(selector);
  if (!found) throw new Error(`Отсутствует элемент ${selector}`);
  return found;
}

const form = element<HTMLFormElement>('#config');
const scenario = element<HTMLSelectElement>('[name="scenario"]');
const submit = element<HTMLButtonElement>('[type="submit"]');
const compare = element<HTMLButtonElement>('#compare');
const status = element('#status');
const result = element('#result');
const comparison = element('#comparison');
const timeline = element<HTMLInputElement>('#timeline');
const visualizer = element<HTMLIFrameElement>('#visualizer');
const number = new Intl.NumberFormat('ru', { maximumFractionDigits: 2 });
const percent = new Intl.NumberFormat('ru', { style: 'percent', maximumFractionDigits: 1 });
const labels: Record<Algorithm, string> = {
  none: 'Без перераспределения', greedy: 'Жадный', sa: 'Имитация отжига (SA)', aco: 'Муравьиный (ACO)',
};
let simulation: Simulation | undefined;
let runId = 0;
let scenarios: ScenarioSummary[] = [];

function sendSimulation(): void {
  if (simulation) {
    visualizer.contentWindow?.postMessage({ type: 'simulation', runId, simulation }, location.origin);
  }
}

function fillRows(body: HTMLElement, rows: (string | number)[][]): void {
  body.replaceChildren(...rows.map(values => {
    const row = document.createElement('tr');
    for (const [index, value] of values.entries()) {
      const cell = document.createElement(index === 0 ? 'th' : 'td');
      if (index === 0) cell.scope = 'row';
      cell.textContent = String(value);
      row.append(cell);
    }
    return row;
  }));
}

function updateTimeline(): void {
  if (!simulation) return;
  const snapshot = simulation.snapshots[timeline.valueAsNumber];
  if (!snapshot) return;
  const names = new Map(simulation.scenario.stations.map(station => [station.id, station.name]));
  element('#time').textContent = snapshot.time_label;
  timeline.setAttribute('aria-valuetext', snapshot.time_label);
  element('#tick-summary').textContent =
    `Поездок: ${snapshot.served_this_tick} · Не обслужено: ${snapshot.unmet_this_tick}`;
  fillRows(element('#stations'), snapshot.stations.map(station => [
    `${station.station_id} · ${names.get(station.station_id) ?? ''}`,
    station.scooter_count, station.usable_scooters, percent.format(station.avg_battery / 100),
  ]));
}

function renderSimulation(data: Simulation): void {
  simulation = data;
  runId += 1;
  element('#run-title').textContent = `${data.scenario_name} · ${labels[data.config.algorithm]}`;
  const metrics: [string, string | number][] = [
    ['Полезность', number.format(data.metrics.utility_score)],
    ['Спрос обслужен', percent.format(data.metrics.served_ratio)],
    ['Поездок', data.metrics.served_trips],
    ['Не обслужено', data.metrics.unmet_demand],
    ['Пробег машин', `${number.format(data.metrics.van_distance_km)} км`],
    ['Разряжено к концу суток', data.metrics.depleted_scooters_end],
    ['Время расчёта', `${number.format(data.metrics.runtime_sec)} с`],
  ];
  element('#metrics').replaceChildren(...metrics.map(([label, value]) => {
    const group = document.createElement('div');
    const term = document.createElement('dt');
    const definition = document.createElement('dd');
    term.textContent = label;
    definition.textContent = String(value);
    group.append(term, definition);
    return group;
  }));
  timeline.max = String(data.snapshots.length - 1);
  timeline.value = '0';
  result.hidden = false;
  comparison.hidden = true;
  updateTimeline();
  sendSimulation();
}

function fields() {
  const formData = new FormData(form);
  const config = {
    seed: Number(formData.get('seed')),
    is_weekend: formData.has('weekend'),
    use_mlp_forecast: formData.has('forecast'),
    battery_swapping: formData.has('swap'),
  };
  return { formData, config };
}

async function run(message: string, action: () => Promise<void>): Promise<void> {
  submit.disabled = compare.disabled = true;
  status.dataset.error = 'false';
  status.textContent = message;
  try {
    await action();
    status.textContent = 'Расчёт завершён.';
  } catch (error) {
    status.dataset.error = 'true';
    status.textContent = `Ошибка запроса · ${error instanceof Error ? error.message : String(error)}`;
  } finally {
    submit.disabled = compare.disabled = false;
  }
}

form.addEventListener('submit', event => {
  event.preventDefault();
  const { formData, config } = fields();
  const station = String(formData.get('station') ?? '').trim().toUpperCase();
  const surge_events = station ? [{
    station_id: station,
    tick: Number(formData.get('tick')),
    extra_demand: Number(formData.get('extra')),
  }] : [];
  void run('Выполняется симуляция…', async () => {
    renderSimulation(await request<Simulation>('/simulate', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ ...config, scenario: scenario.value, algorithm: formData.get('algorithm'), surge_events }),
    }));
  });
});

compare.addEventListener('click', () => {
  if (!form.reportValidity()) return;
  const { config } = fields();
  const query = new URLSearchParams(Object.entries(config).map(([key, value]) => [key, String(value)]));
  void run('Сравниваем четыре алгоритма…', async () => {
    const data = await request<Comparison>(`/compare/${encodeURIComponent(scenario.value)}?${query}`);
    element('#compare-title').textContent = `Сравнение · ${data.scenario_name}`;
    const values = (metrics: Metrics): string[] => [
      number.format(metrics.utility_score), percent.format(metrics.served_ratio),
      `${number.format(metrics.van_distance_km)} км`, `${number.format(metrics.runtime_sec)} с`,
    ];
    fillRows(element('#ranks'), data.results.sort((a, b) => b.metrics.utility_score - a.metrics.utility_score)
      .map(row => [labels[row.algorithm], ...values(row.metrics)]));
    result.hidden = true;
    comparison.hidden = false;
  });
});

function updateScenario(): void {
  const selected = scenarios.find(item => item.name === scenario.value);
  element('#scenario-summary').textContent = selected
    ? `Станций: ${selected.num_stations} · Самокатов: ${selected.num_scooters} · Машин: ${selected.num_vans}` : '';
}

timeline.addEventListener('input', () => {
  updateTimeline();
  visualizer.contentWindow?.postMessage({
    type: 'seek', runId, tick: timeline.valueAsNumber,
  }, location.origin);
});
visualizer.addEventListener('load', sendSimulation);
window.addEventListener('message', event => {
  if (event.origin !== location.origin || event.source !== visualizer.contentWindow) return;
  const message = event.data;
  if (message?.type !== 'tick' || message.runId !== runId || !simulation?.snapshots[message.tick]) return;
  timeline.value = String(message.tick);
  updateTimeline();
});
visualizer.srcdoc = visualizerHtml;
scenario.addEventListener('change', updateScenario);

request<ScenarioSummary[]>('/scenarios').then(items => {
  scenarios = items;
  scenario.replaceChildren(...items.map(item => new Option(item.name, item.name)));
  updateScenario();
  submit.disabled = compare.disabled = items.length === 0;
  status.textContent = items.length ? 'Выберите параметры и запустите расчёт.' : 'Список сценариев пуст.';
}).catch(error => {
  status.dataset.error = 'true';
  status.textContent = `Не удалось загрузить сценарии · ${error.message}`;
});
