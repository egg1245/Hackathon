import type { Case, Solution } from './v2-types';
import type { LiveSnapshot } from './live-types';
import { roadShape } from './road-geometry';

declare let caseData: Case | null;
declare let solutionData: Solution | null;
declare let solutionName: string;
declare let simTime: number;
declare let isRunning: boolean;
declare let lastTs: number | null;
declare let effectiveEvents: Case['events'];
declare let simResult: { ok: boolean; states: LiveSnapshot['states']; metrics: LiveSnapshot['metrics']; stations: Record<string, Case['stations'][number]> };
declare const NODES: Record<string, Case['nodes'][number]>;
declare const EDGES: Record<string, Case['edges'][number]>;
declare const ROADPAIRS: { ids: string[]; a: string; b: string }[];
declare let drag: { moved: boolean };
declare function initSim(reset: boolean): void;
declare function buildTimelines(): void;
declare function updateUI(): void;
declare function draw(): void;
declare function resizeCanvas(): void;
declare function resetView(): void;
declare function getTransform(): { toPx(x: number, y: number): { x: number; y: number } };
declare function distToSeg(p: { x: number; y: number }, a: { x: number; y: number }, b: { x: number; y: number }): number;

let liveId: string | null = null;
export const isLive = (): boolean => liveId !== null;
export function stopLive(): void {
  liveId = null; Object.assign(window, { liveMode: false });
  for (const id of ['btn-play', 'btn-reset', 'sel-speed']) {
    (document.getElementById(id) as HTMLButtonElement | HTMLSelectElement).disabled = false;
  }
  const label = document.getElementById('m-makespan')?.parentElement?.querySelector('.lbl');
  if (label) label.textContent = 'Metric 1 · max van time';
}
export function updateLive(data: { sessionId: string; case?: Case; plan?: Solution; snapshot: LiveSnapshot }): void {
  if (liveId !== data.sessionId || data.case) {
    if (!data.case) return;
    liveId = data.sessionId;
    Object.assign(window, { liveMode: true });
    caseData = data.case; solutionData = null; solutionName = 'ONLINE · live observations';
    resizeCanvas(); initSim(true); resetView();
    solutionData = data.plan ?? null;
  }
  if (!caseData) return;
  const snapshot = data.snapshot;
  caseData.events = snapshot.revealed_events;
  effectiveEvents = snapshot.revealed_events;
  simTime = snapshot.minute; isRunning = false; lastTs = null;
  simResult = { ok: true, states: snapshot.states, metrics: snapshot.metrics,
    stations: Object.fromEntries(caseData.stations.map(s => [s.id, s])) };
  buildTimelines(); updateUI(); draw();
  for (const id of ['btn-play', 'btn-reset', 'sel-speed']) {
    (document.getElementById(id) as HTMLButtonElement | HTMLSelectElement).disabled = true;
  }
  const button = document.getElementById('btn-play');
  if (button) button.textContent = 'Live controls above';
  const label = document.getElementById('m-makespan')?.parentElement?.querySelector('.lbl');
  if (label) label.textContent = 'Elapsed online time';
}

export function selectLiveRoad(event: MouseEvent): void {
  if (!liveId || drag.moved) return;
  const canvas = document.getElementById('map');
  if (!canvas) return;
  const box = canvas.getBoundingClientRect(), point = { x: event.clientX - box.left, y: event.clientY - box.top };
  const toPx = getTransform().toPx;
  let best = 12, selected: string[] = [];
  for (const pair of ROADPAIRS) {
    const edge = EDGES[pair.ids[0]], from = NODES[edge.from], to = NODES[edge.to];
    const shape = roadShape(edge, from, to);
    for (let i = 1; i < shape.length; i++) {
      const distance = distToSeg(point, toPx(...shape[i - 1]), toPx(...shape[i]));
      if (distance < best) { best = distance; selected = pair.ids; }
    }
  }
  if (selected.length) parent.postMessage({ type: 'live-road-selection', edge_ids: selected }, location.origin);
}
