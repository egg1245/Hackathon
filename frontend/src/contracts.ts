/** Browser subset of the existing FastAPI contracts; coordinates are kilometres. */
export type Algorithm = 'none' | 'greedy' | 'sa' | 'aco';
export type Zone = 'residential' | 'business' | 'leisure' | 'transit_hub' | 'service_hub';
export type Point = [number, number];

export interface Station {
  id: string; name: string; x: number; y: number; zone_type: Zone;
  capacity: number; initial_scooters: number;
}
export interface Scenario {
  name: string; description: string; stations: Station[];
  edges: { source: string; target: string; distance_km: number }[];
  vans: { id: string; start_station_id: string; capacity: number; speed_kmh: number }[];
  base_demand_scale: number;
}
export interface ScenarioSummary {
  name: string; description: string; num_stations: number;
  num_edges: number; num_scooters: number; num_vans: number;
}
export interface RunRequest {
  scenario: string; algorithm: Algorithm; seed: number;
  is_weekend: boolean; use_mlp_forecast: boolean; battery_swapping: boolean;
  surge_events: { station_id: string; tick: number; extra_demand: number }[];
}
export interface StationSnapshot {
  station_id: string; scooter_count: number; usable_scooters: number;
  depleted_scooters: number; avg_battery: number;
  served_this_tick: number; unmet_this_tick: number;
}
export interface VanSnapshot {
  van_id: string; x: number; y: number; current_station_id: string;
  target_station_id: string | null; load: number; capacity: number;
  avg_battery: number; distance_km: number; status: 'idle' | 'moving' | 'servicing';
}
export interface Snapshot {
  tick: number; time_label: string; phase: string;
  stations: StationSnapshot[]; vans: VanSnapshot[];
  served_this_tick: number; unmet_this_tick: number;
  cumulative_served: number; cumulative_unmet: number;
  cumulative_van_km: number; total_scooters: number;
}
export interface Metrics {
  served_trips: number; unmet_demand: number; served_ratio: number;
  van_distance_km: number; depleted_scooters_end: number; utility_score: number;
  runtime_sec: number;
}
export interface RunResult {
  scenario_name: string; config: Omit<RunRequest, 'scenario'>; scenario: Scenario;
  metrics: Metrics; snapshots: Snapshot[];
  convergence_history: { iteration: number; best_score: number; current_score: number }[];
}
export interface RoadRoute { coordinates: Point[]; distanceKm: number }
export interface RomeMap {
  metadata: {
    name: string; source: string; sourceUrl: string; license: string; downloadedAt: string;
    bbox: number[]; nodeCount: number; edgeCount: number; oneWayRestrictions: boolean;
  };
  roads: { coordinates: Point[]; major: boolean }[];
  stations: Record<string, Point>;
  routes: Record<string, RoadRoute>;
}

export const algorithms: Record<Algorithm, { name: string; color: string; description: string }> = {
  none: { name: 'No rebalancing', color: '#91a5b4', description: 'Vans stay parked. The baseline.' },
  greedy: { name: 'Greedy', color: '#e8b96f', description: 'React to shortages and depleted batteries.' },
  sa: { name: 'Simulated annealing', color: '#c9f36b', description: 'Improve multi-stop tours through local search.' },
  aco: { name: 'Ant colony', color: '#87caff', description: 'Reinforce promising tours across candidate routes.' },
};
export const algorithmOrder: Algorithm[] = ['none', 'greedy', 'sa', 'aco'];
