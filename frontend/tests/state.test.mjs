import test from 'node:test';
import assert from 'node:assert/strict';
import { Experiment, ranked } from '../.test-build/state.js';
const caseData = { id: 'rome_morning' };
const result = r => ({ case_id: r.case_id, algorithm: r.algorithm, seed: r.seed, path_mode: 'explicit', solution: { routes: [] }, evaluation: { complete: r.algorithm !== 'none', distance_km: r.algorithm === 'none' ? 0 : 10, makespan_minutes: 20 } });
const deferred = () => { let resolve; const promise = new Promise(done => { resolve = done; }); return { promise, resolve }; };

test('incomplete zero-distance runs never outrank complete solutions', () => {
  const runs = [result({algorithm:'none'}),result({algorithm:'sa'})];
  assert.equal(ranked(runs)[0].algorithm,'sa');
});
test('comparison uses identical settings and explicit result mode', async () => {
  const calls = [];
  const store = new Experiment({case:async()=>caseData,solve:async r=>{calls.push(r);return result(r);}},()=>{});
  await store.configure({case_id:'rome_morning',seed:7,iterations:32});
  await store.run(true);
  assert.deepEqual(calls.map(c=>c.algorithm),['none','reference','greedy','sa','aco']);
  assert.ok(calls.every(c=>c.seed===7&&c.iterations===32&&c.case_id==='rome_morning'));
  await store.run(true);assert.equal(calls.length,5);
});
test('configuration changes cancel requests and discard late results', async () => {
  const pending=deferred();let signal;
  const store=new Experiment({case:async()=>caseData,solve:async(r,s)=>{signal=s;return pending.promise;}},()=>{});
  await store.configure(store.settings);
  const run=store.run();await store.configure({...store.settings,seed:99});
  assert.equal(signal.aborted,true);
  pending.resolve(result({case_id:'rome_morning',algorithm:'greedy',seed:42}));await run;
  assert.equal(store.runs.size,0);assert.equal(store.settings.seed,99);
});
test('solution export remains separate from evaluator metadata', async()=>{
  const store=new Experiment({case:async()=>caseData,solve:async r=>result(r)},()=>{});
  await store.configure(store.settings);await store.run();
  assert.deepEqual(Object.keys(store.result.solution),['routes']);
});
test('failed API request recovers without fabricating a result',async()=>{
  let first=true;
  const store=new Experiment({case:async()=>caseData,solve:async r=>{if(first){first=false;throw new Error('offline');}return result(r);}},()=>{});
  await store.configure(store.settings);await store.run();assert.match(store.error,/offline/);assert.equal(store.runs.size,0);
  await store.run();assert.equal(store.error,'');assert.equal(store.runs.size,1);
});

test('Rome display geometry follows directed curves without changing evaluator weights', async()=>{
  const {roadShape,sampleRoad}=await import('../.test-build/road-geometry.js');
  const a={x_km:0,y_km:0},b={x_km:2,y_km:2};
  const edge={geometry:[[2,2],[0,2],[0,0]]};
  assert.deepEqual(roadShape(edge,a,b),[[0,0],[0,2],[2,2]]);
  assert.deepEqual(sampleRoad(edge,a,b,0.5),{x:0,y:2});
  assert.deepEqual(sampleRoad({},a,b,0.5),{x:1,y:1});
});
