export const enableBehaviors = import.meta.env.VITE_ENABLE_BEHAVIORS === "1";

export const behaviorKinds = ["long_presence", "person_near_moto", "gathering"] as const;
export const visibleBehaviorKinds = ["long_presence", "person_near_moto"] as const;
export type BehaviorKind = typeof behaviorKinds[number];
export type BehaviorLevel = "LOW" | "MEDIUM" | "HIGH" | "CRITICAL";
export type BehaviorHandling = "new" | "acknowledged" | "resolved" | "dismissed" | "false_alarm";

export interface LiveBehavior {
  occurrence_id: string;
  kind: BehaviorKind;
  people_count: number;
  person_track_ids: string[];
  vehicle_track_id: string | null;
  bbox: { x1:number; y1:number; x2:number; y2:number };
  observed_duration_ms: number;
}

export interface BehaviorOccurrence {
  occurrence_id:string; camera_id:string; camera_name:string; roi_name:string|null;
  roi_id?:string|null; camera_session_id?:string; group_id?:string|null;
  present_since?:string; handled_at?:string|null; end_reason?:string|null;
  kind:BehaviorKind; status:"active"|"ended"; started_at:string; last_observed_at:string;
  ended_at:string|null; observed_duration_ms:number; risk_level:BehaviorLevel;
  handling_status:BehaviorHandling; person_track_ids:string[]; vehicle_track_id:string|null;
  has_snapshot:boolean; has_clip:boolean;
}

export interface BehaviorPage {items:BehaviorOccurrence[];next_cursor:string|null}
export type BehaviorConfig = Record<string, unknown>;
export interface BehaviorEffective {current_revision:number;effective_config:BehaviorConfig;config_version?:string}

export const behaviorNames = {
  vi: {long_presence:"Hiện diện lâu", person_near_moto:"Người ở gần xe", gathering:"Tụ tập tại chỗ"},
  en: {long_presence:"Long presence", person_near_moto:"Person near motorbike", gathering:"Stationary gathering"},
};

export function elapsedLabel(milliseconds: number): string {
  const seconds = Math.floor(milliseconds / 1000);
  return [Math.floor(seconds / 3600), Math.floor(seconds / 60) % 60, seconds % 60]
    .map(value => String(value).padStart(2,"0")).join(":");
}

export function behaviorLabel(item: LiveBehavior, locale: "vi" | "en"): string {
  const count = item.kind === "gathering" ? ` · ${item.people_count} ${locale === "vi" ? "người" : "people"}` : "";
  return `${behaviorNames[locale][item.kind]}${count} · ${elapsedLabel(item.observed_duration_ms)}`;
}
