export type AlertType =
  | "seating"
  | "dish_suggestion"
  | "course_timing"
  | "shortage"
  | "allergen_flag"
  | "ticket_note"
  | "unclassified";

export type Severity = "info" | "warning" | "critical";

export interface Suggestion {
  label: string;
  detail?: string;
  source: string;
}

export interface NearbyOptions {
  source: string;
  options: { name: string; distance?: string; note?: string }[];
  note?: string;
}

export interface Alert {
  id: string;
  created_at: string;
  status: "open" | "resolved";
  type: AlertType;
  title: string;
  severity: Severity;
  transcript: string;
  transcript_source: string;
  details: Record<string, unknown>;
  suggestions: Suggestion[];
  nearby_options?: NearbyOptions | null;
  resolution?: string;
}

export interface TableState {
  table_id: string;
  section: string;
  capacity: number;
  status: "open" | "occupied";
  guest_name?: string | null;
  party_size?: number | null;
  current_course?: string | null;
  elapsed_minutes?: number | null;
  pacing_alert: boolean;
}

export interface FloorState {
  tables: TableState[];
  unavailable_dish_ids: string[];
  pacing_threshold_minutes: number;
}
