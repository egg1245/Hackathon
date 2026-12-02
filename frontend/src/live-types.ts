import type { Case, Evaluation, Solution } from './v2-types';

export interface LiveTraversal { edge_id: string; depart_minute: number; arrive_minute: number }
export interface LiveReroute {
  at_minute: number; truck_id: string; node_id: string; station_id: string;
  closed_edge_ids: string[]; old_edge_ids: string[]; new_edge_ids: string[] | null;
}
export interface LiveVan {
  truck_id: string; node: string; load: number; minutes: number; distance_km: number;
  edge_ids: string[]; traversals: LiveTraversal[];
  visits: { station_id: string; at_minute: number; pickup: number; drop: number; load_after: number; edges_traversed: number }[];
  active_edge: LiveTraversal | null; remaining_edge_ids: string[]; blocked: string | null;
  reroutes: LiveReroute[]; unserved_stops: string[];
}
export interface LiveSnapshot {
  mode: 'online'; minute: number; revision: number; terminal: boolean; complete: boolean;
  closed_edge_ids: string[]; revealed_events: Case['events']; stocks: Record<string, number>;
  states: Record<string, LiveVan>; reroutes: LiveReroute[];
  metrics: { complete: boolean; unmet_target: number; distance_km: number;
    makespan_minutes: number; target_coverage: number; reroute_count: number };
}
export interface LiveStart { session_id: string; case: Case; plan: Solution; snapshot: LiveSnapshot }
export interface LiveExport {
  case: Case; solution: Solution; evaluation: Evaluation;
  reroute_log: { reroutes: LiveReroute[] }; mode: 'online'; note: string;
}
