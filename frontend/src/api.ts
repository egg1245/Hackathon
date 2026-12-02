export type Algorithm = 'none' | 'greedy' | 'sa' | 'aco';

export interface ScenarioSummary {
  name: string;
  num_stations: number;
  num_scooters: number;
  num_vans: number;
}

export interface Point { x: number; y: number }
export interface Station extends Point { id: string; name: string }

export interface City {
  stations: Station[];
  edges: { source: string; target: string }[];
}

export interface Snapshot {
  time_label: string;
  stations: {
    station_id: string;
    scooter_count: number;
    usable_scooters: number;
    avg_battery: number;
  }[];
  vans: Point[];
  served_this_tick: number;
  unmet_this_tick: number;
}

export interface Metrics {
  utility_score: number;
  served_ratio: number;
  served_trips: number;
  unmet_demand: number;
  van_distance_km: number;
  depleted_scooters_end: number;
  runtime_sec: number;
}

export interface Simulation {
  scenario_name: string;
  config: { algorithm: Algorithm };
  metrics: Metrics;
  snapshots: Snapshot[];
  scenario: City;
}

export interface Comparison {
  scenario_name: string;
  results: { algorithm: Algorithm; metrics: Metrics }[];
}

export async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch('/api' + path, init);
  if (!response.ok) {
    const body: { detail?: unknown } | null = await response.json().catch(() => null);
    throw new Error(typeof body?.detail === 'string' ? body.detail : `HTTP ${response.status}`);
  }
  return response.json();
}
