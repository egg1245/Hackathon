import type { Case, CaseSummary, Run, SolveRequest } from './v2-types';

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch('/api/v2' + path, init);
  if (!response.ok) {
    const body: { detail?: unknown } | null = await response.json().catch(() => null);
    throw new Error(typeof body?.detail === 'string' ? body.detail : `Request failed (${response.status})`);
  }
  return response.json() as Promise<T>;
}

export const api = {
  cases: (): Promise<CaseSummary[]> => request('/cases'),
  case: (id: string, signal: AbortSignal): Promise<Case> => request(`/cases/${encodeURIComponent(id)}`, { signal }),
  solve: (settings: SolveRequest, signal: AbortSignal): Promise<Run> => request('/solve', {
    method: 'POST', signal, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(settings),
  }),
};
