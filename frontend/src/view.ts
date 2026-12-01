import type { RomeMap, Scenario } from './contracts';
import { algorithmOrder, algorithms } from './contracts';
import { demandChart, convergenceChart } from './charts';
import { element, text, option, cell } from './dom';
import { endTime, number, percent, time, zoneName } from './format';
import type { SimulationStore } from './store';

let lastScenario: Scenario | null = null;

export function render(store: SimulationStore, asset: RomeMap | null): void {
  const { scenario, snapshot, result, config } = store;
  const isRome = scenario?.name === 'rome';
  element('error').hidden = !store.error; text('error-text', store.error);
  text('algorithm-help', algorithms[config.algorithm].description);
  element<HTMLSelectElement>('algorithm').value = config.algorithm;
  for (const id of ['run', 'compare']) element<HTMLButtonElement>(id).disabled = !scenario || store.busy;
  element('cancel').hidden = !store.busy;
  text('run', store.busy ? 'Computing…' : result ? 'Replay simulation' : 'Run simulation');
  text('run-status', store.progress || (store.error ? 'Resolve the error and retry.' : result
    ? 'Day computed. Play or scrub the recorded timeline.' : 'Ready. Run one algorithm or compare all four.'));
  text('fleet-summary', scenario ? `${number(scenario.stations.reduce((sum, s) => sum + s.initial_scooters, 0))} scooters · ${scenario.stations.length} stations · ${scenario.vans.length} vans` : '—');
  text('city-name', isRome ? 'Roma, Italia' : scenario ? `${scenario.name[0].toUpperCase()}${scenario.name.slice(1)} scenario` : 'Loading city…');
  text('map-model', isRome ? 'Bidirectional roads · synthetic stations' : 'Synthetic station graph');
  text('map-algorithm', snapshot ? algorithms[config.algorithm].name : 'Initial fleet');
  text('network-count', isRome && asset ? `${number(asset.metadata.nodeCount)} road nodes · 24 stations`
    : scenario ? `${scenario.stations.length} stations · ${scenario.edges.length} edges` : 'Loading the city…');
  text('network-source', isRome ? 'Central Rome · OpenStreetMap' : 'Generated benchmark · schematic view');
  element('attribution').hidden = !isRome;
  element('map-loading').hidden = !!scenario;
  text('map-loading', store.error ? 'City unavailable. Retry the request.' : 'Loading the city…');

  text('served', snapshot ? percent(snapshot.cumulative_served, snapshot.cumulative_unmet) : '—');
  text('served-note', snapshot ? `${number(snapshot.cumulative_served)} served / ${number(snapshot.cumulative_served + snapshot.cumulative_unmet)} requests` : 'Run an algorithm to see results');
  text('missed', snapshot ? number(snapshot.cumulative_unmet) : '—');
  text('distance', snapshot ? `${snapshot.cumulative_van_km.toFixed(1)} km` : '—');
  text('distance-note', snapshot ? `Across ${snapshot.vans.length} vans · through ${endTime(store.tick)}` : 'All rebalancing vans combined');
  text('depleted', snapshot ? number(snapshot.stations.reduce((sum, s) => sum + s.depleted_scooters, 0)) : '—');
  text('clock', snapshot ? endTime(store.tick) : '00:00');
  text('phase', snapshot ? snapshot.phase.toUpperCase() : 'INITIAL STATE');
  text('timeline-note', snapshot ? `Snapshot ${store.tick + 1} / 96 · interval ${time(store.tick * 15)}–${endTime(store.tick)} · marker numbers show usable scooters.`
    : 'Initial marker counts include all scooters. Run the model to see usable stock and batteries.');
  element<HTMLInputElement>('timeline').disabled = !result;
  element<HTMLInputElement>('timeline').value = String(store.tick);
  element<HTMLInputElement>('timeline').setAttribute('aria-valuetext', snapshot ? endTime(store.tick) : 'No simulation');
  element<HTMLButtonElement>('play').disabled = !result || store.busy;
  text('play', store.playing ? 'Pause' : 'Play');
  element('play').setAttribute('aria-label', store.playing ? 'Pause timeline' : 'Play timeline');
  element<HTMLButtonElement>('end').disabled = !result || store.busy;
  element<HTMLButtonElement>('export').disabled = store.results.size === 0 || store.busy;
  if (scenario !== lastScenario) {
    for (const id of ['station', 'surge-station']) {
      element(id).replaceChildren(...(scenario?.stations.map(s => option(s.id, s.name)) ?? []));
    }
    lastScenario = scenario;
  }
  element<HTMLSelectElement>('station').value = store.selectedStation;
  const station = scenario?.stations.find(s => s.id === store.selectedStation);
  const stationState = snapshot?.stations.find(s => s.station_id === store.selectedStation);
  text('station-zone', station ? zoneName(station.zone_type) : '—');
  text('station-stock', station ? `${stationState?.scooter_count ?? station.initial_scooters} / ${station.capacity}` : '—');
  text('station-usable', stationState ? String(stationState.usable_scooters) : '—');
  text('station-battery', stationState?.scooter_count ? `${stationState.avg_battery.toFixed(0)}%` : '—');
  text('station-note', stationState ? `This interval: ${stationState.served_this_tick} served, ${stationState.unmet_this_tick} missed. ${stationState.depleted_scooters} depleted scooters here.` : 'Initial allocation. Battery state is initialized by the backend when a run starts.');
  renderComparison(store);
  renderVans(store);
  const legend = element('chart-legend'); legend.replaceChildren();
  for (const algorithm of algorithmOrder) if (store.results.has(algorithm)) {
    const item = document.createElement('span'); item.textContent = algorithms[algorithm].name;
    item.style.setProperty('--line', algorithms[algorithm].color); legend.append(item);
  }
  demandChart(element<HTMLCanvasElement>('demand-chart'), store.results, store.tick);
  convergenceChart(element<HTMLCanvasElement>('convergence-chart'), result);
  text('convergence-note', result?.convergence_history.length
    ? 'Green: best score. Grey: current score. One selected planning window; this is a route-scoring proxy, not the full-day utility.'
    : 'Run SA or ACO to inspect optimizer iterations. Baselines do not produce a convergence trace.');
}

function renderComparison(store: SimulationStore): void {
  const body = element('comparison-body'); body.replaceChildren();
  for (const algorithm of algorithmOrder) {
    const row = document.createElement('tr'), result = store.results.get(algorithm);
    row.classList.toggle('selected', store.config.algorithm === algorithm);
    const name = cell(algorithms[algorithm].name); name.style.setProperty('--line', algorithms[algorithm].color);
    name.className = 'algorithm-cell'; row.append(name);
    const m = result?.metrics;
    row.append(...(m ? [`${(100 * m.served_ratio).toFixed(1)}%`, number(m.unmet_demand),
      m.van_distance_km.toFixed(1), String(m.depleted_scooters_end), number(m.utility_score)] : ['—', '—', '—', '—', '—']).map(cell));
    const action = cell(''), button = document.createElement('button');
    button.textContent = result ? 'View' : 'Not run'; button.className = 'text-button';
    button.disabled = !result || store.busy; button.dataset.algorithm = algorithm;
    button.setAttribute('aria-label', `View ${algorithms[algorithm].name} results`);
    action.append(button); row.append(action); body.append(row);
  }
}

function renderVans(store: SimulationStore): void {
  const box = element('vans'); box.replaceChildren();
  const snapshot = store.snapshot, scenario = store.scenario;
  text('van-time', snapshot ? `Through ${endTime(store.tick)}` : 'Initial fleet');
  for (const van of scenario?.vans ?? []) {
    const state = snapshot?.vans.find(v => v.van_id === van.id);
    const target = scenario?.stations.find(s => s.id === state?.target_station_id);
    const current = scenario?.stations.find(s => s.id === (state?.current_station_id ?? van.start_station_id));
    const card = document.createElement('article'), title = document.createElement('strong');
    title.textContent = `${van.id} · ${state?.status ?? 'idle'}`;
    const destination = document.createElement('span');
    destination.textContent = target ? `Next: ${target.name}` : `At ${current?.name ?? 'depot'}`;
    const detail = document.createElement('small');
    detail.textContent = `${state?.load ?? 0} / ${van.capacity} scooters · ${(state?.distance_km ?? 0).toFixed(1)} km`;
    card.append(title, destination, detail); box.append(card);
  }
}
