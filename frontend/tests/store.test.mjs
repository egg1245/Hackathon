import test from 'node:test';
import assert from 'node:assert/strict';
import { SimulationStore } from '../.test-build/store.js';
import { endTime } from '../.test-build/format.js';

const scenario = { name: 'rome', stations: [{ id: 'S01' }], edges: [], vans: [] };
const result = request => ({ scenario_name: request.scenario, scenario,
  config: { ...request }, metrics: {}, snapshots: Array.from({ length: 96 }, (_, tick) => ({ tick })),
  convergence_history: [],
});
const deferred = () => {
  let resolve;
  const promise = new Promise(done => { resolve = done; });
  return { promise, resolve };
};

test('comparison sends identical experimental settings to all four algorithms and reuses results', async () => {
  const calls = [];
  const store = new SimulationStore({ scenario: async () => scenario,
    simulate: async request => { calls.push(request); return result(request); },
  }, () => {});
  await store.loadScenario('rome');
  store.configure({ seed: 78, is_weekend: true, battery_swapping: false,
    surge_events: [{ station_id: 'S01', tick: 72, extra_demand: 20 }] });
  await store.run(true);
  assert.deepEqual(calls.map(c => c.algorithm), ['none', 'greedy', 'sa', 'aco']);
  const expectedSettings = { ...store.config };
  delete expectedSettings.algorithm;
  for (const { algorithm, ...settings } of calls) {
    assert.deepEqual(settings, expectedSettings);
    assert.equal(settings.seed, 78);
    assert.equal(settings.is_weekend, true);
    assert.equal(settings.battery_swapping, false);
    assert.deepEqual(settings.surge_events, [{ station_id: 'S01', tick: 72, extra_demand: 20 }]);
    assert.ok(store.results.has(algorithm));
  }
  await store.run(true);
  assert.equal(calls.length, 4);
  store.selectAlgorithm('aco');
  store.seek(95);
  assert.equal(store.snapshot.tick, 95);
  assert.equal(endTime(store.tick), '24:00');
  store.configure({ seed: 79 });
  assert.equal(store.results.size, 0);
  assert.equal(store.snapshot, undefined);
  assert.equal(store.tick, 0);
});

test('a late response cannot overwrite a new configuration after cancellation', async () => {
  const pending = deferred(); let signal;
  const store = new SimulationStore({ scenario: async () => scenario,
    simulate: async (_, incoming) => { signal = incoming; return pending.promise; },
  }, () => {});
  await store.loadScenario('rome');
  const oldConfig = { ...store.config };
  const run = store.run();
  store.configure({ seed: 99 });
  assert.equal(signal.aborted, true);
  pending.resolve(result(oldConfig)); await run;
  assert.equal(store.results.size, 0);
  assert.equal(store.config.seed, 99);
  assert.equal(store.busy, false);
});

test('out-of-order scenario loads cannot mix a map with another scenario', async () => {
  const pending = deferred();
  const store = new SimulationStore({
    scenario: name => name === 'rome' ? pending.promise : Promise.resolve({ ...scenario, name }),
    simulate: async request => result(request),
  }, () => {});
  const first = store.loadScenario('rome');
  await store.loadScenario('easy'); pending.resolve(scenario); await first;
  assert.equal(store.scenario.name, 'easy');
  assert.equal(store.config.scenario, 'easy');
});

test('API failures remain visible and a retry can recover', async () => {
  let attempts = 0;
  const store = new SimulationStore({ scenario: async () => scenario,
    simulate: async request => { if (!attempts++) throw new Error('Backend unavailable'); return result(request); },
  }, () => {});
  await store.loadScenario('rome'); await store.run();
  assert.equal(store.error, 'Backend unavailable'); assert.equal(store.busy, false);
  await store.run(); assert.equal(store.error, ''); assert.equal(store.results.size, 1);
});

test('duplicate run clicks do not start concurrent requests', async () => {
  const pending = deferred(); let calls = 0;
  const store = new SimulationStore({ scenario: async () => scenario,
    simulate: async () => { calls++; return pending.promise; },
  }, () => {});
  await store.loadScenario('rome'); const run = store.run(); await store.run();
  assert.equal(calls, 1); pending.resolve(result(store.config)); await run;
});

test('incomplete snapshots are rejected instead of displaying invented data', async () => {
  const store = new SimulationStore({ scenario: async () => scenario,
    simulate: async request => ({ ...result(request), snapshots: [] }),
  }, () => {});
  await store.loadScenario('rome'); await store.run();
  assert.match(store.error, /unexpected simulation/); assert.equal(store.results.size, 0);
});
