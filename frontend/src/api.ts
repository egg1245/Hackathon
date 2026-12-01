import type { RomeMap, RunRequest, RunResult, Scenario, ScenarioSummary } from './contracts';

async function request<T>(url: string, options: RequestInit = {}): Promise<T> {
  let response: Response;
  try { response = await fetch(url, options); }
  catch (error) {
    if (options.signal?.aborted) throw error;
    throw new Error('Cannot reach the API. Start the Docker services, then retry.');
  }
  if (!response.ok) {
    const body: unknown = await response.json().catch(() => null);
    const detail = body && typeof body === 'object' && 'detail' in body ? body.detail : null;
    throw new Error(typeof detail === 'string' ? detail : `Request failed (${response.status}). Check the API logs and retry.`);
  }
  return response.json() as Promise<T>;
}

export const api = {
  scenarios: () => request<ScenarioSummary[]>('/api/scenarios'),
  scenario: (name: string, signal: AbortSignal) => request<Scenario>(`/api/scenarios/${encodeURIComponent(name)}`, { signal }),
  map: () => request<RomeMap>('/data/rome-map.json'),
  simulate: (body: RunRequest, signal: AbortSignal) => request<RunResult>('/api/simulate', {
    method: 'POST', signal, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  }),
};
