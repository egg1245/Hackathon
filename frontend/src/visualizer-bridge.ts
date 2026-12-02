import type { Case, Evaluation, Solution } from './v2-types';
import { roadShape, sampleRoad } from './road-geometry';
import './visualizer-patches.css';
import { isLive, selectLiveRoad, stopLive, updateLive } from './live-visualizer';

Object.assign(window, { roadShape, sampleRoad });
if (parent !== window) {
  document.getElementById('in-case')?.closest<HTMLElement>('.card')?.setAttribute('hidden', '');
  document.getElementById('map')?.addEventListener('click', event => {
    // Embedded comparisons must replay the fixed case, not silently add manual closures.
    event.stopImmediatePropagation();
    if (isLive()) selectLiveRoad(event);
  }, { capture: true });
}

declare let caseData: Case | null;
declare let solutionData: Solution | null;
declare let solutionName: string;
declare let simResult: { ok: boolean; metrics?: Evaluation };
declare function initSim(reset: boolean): void;
declare function resetView(): void;
declare function resizeCanvas(): void;
declare function draw(): void;

const canvasWrap = document.getElementById('canvas-wrap');
if (canvasWrap) new ResizeObserver(() => { resizeCanvas(); draw(); }).observe(canvasWrap);

// Only the same-origin parent may supply a case/solution. The supplied visualizer
// keeps its own import buttons and evaluation/playback implementation.
window.addEventListener('message', event => {
  if (event.source !== parent || event.origin !== location.origin) return;
  if (event.data?.type === 'live-state') { updateLive(event.data); return; }
  if (event.data?.type === 'live-stop') { stopLive(); return; }
  if (event.data?.type === 'benchmark-v2-clear') {
    stopLive();
    caseData = null; solutionData = null; solutionName = '—'; initSim(true); return;
  }
  if (event.data?.type !== 'benchmark-v2') return;
  stopLive();
  caseData = event.data.case; solutionData = event.data.solution; solutionName = event.data.name;
  resizeCanvas(); initSim(true); resetView();
  if (solutionData) parent.postMessage({ type: 'v2-evaluated', requestId: event.data.requestId,
    metrics: simResult.metrics }, location.origin);
});
parent.postMessage({ type: 'v2-ready' }, location.origin);
