export type Algorithm = 'none' | 'reference' | 'greedy' | 'sa' | 'aco';
export const algorithms: Algorithm[] = ['none', 'reference', 'greedy', 'sa', 'aco'];
export const names: Record<Algorithm, string> = {
  none: 'No transfers', reference: 'Official greedy', greedy: 'Greedy portfolio',
  sa: 'Simulated annealing', aco: 'Ant colony',
};
export interface CaseSummary {
  id: string; source: 'official' | 'custom'; period: string;
  difficulty: string; stations: number; trucks: number;
}
export interface Case {
  version: 2; id: string; period: string; deadline_minutes: number;
  nodes: { id: string; x_km: number; y_km: number }[];
  edges: { id: string; from: string; to: string; distance_km: number;
    travel_minutes: Record<string, number>; geometry?: [number, number][] }[];
  stations: { id: string; node_id: string; available: number; target: number; name?: string }[];
  trucks: { id: string; start_node_id: string; capacity: number; initial_load: number }[];
  events: { at_minute: number; edge_ids: string[] }[];
  provenance?: { source: string; url: string; license: string; notes: string };
}
export interface Solution {
  routes: { truck_id: string; stops: { station_id: string; pickup: number; drop: number; edge_ids: string[] }[] }[];
}
export interface Evaluation {
  complete: boolean; unmet_target: number; distance_km: number; makespan_minutes: number;
  routes: { truck_id: string; load: number; unserved_stops: string[] }[];
}
export interface Run {
  case_id: string; algorithm: Algorithm; seed: number; path_mode: 'explicit';
  solution: Solution; evaluation: Evaluation; runtime_ms: number;
  convergence: { iteration: number; best_distance_km: number; current_distance_km: number }[];
}
export interface Settings { case_id: string; seed: number; iterations: number }
export interface SolveRequest extends Settings { algorithm: Algorithm }
