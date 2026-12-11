import type { HandlingStatus, SecurityEvent } from "../api/client";
import type { BehaviorKind } from "../behaviors/types";
import type { AlertChip } from "./types";

export type AlertSubjectType = "security_event" | "behavior_occurrence";
export type AlertKind = SecurityEvent["event_type"] | BehaviorKind;
export interface AlertFilters {
  source?: AlertSubjectType | "all";
  camera_id?: string;
  roi_id?: string;
  kind?: AlertKind;
  status?: "active" | "ended";
  handling_status?: HandlingStatus;
  risk_level?: SecurityEvent["risk_level"];
  from_time?: string;
  to_time?: string;
  chip?: AlertChip;
  camera_session_id?: string;
  include_hidden?: boolean;
  limit?: number;
}
export interface AlertItem {
  subject_type: AlertSubjectType;
  subject_id: string;
  event_id: string | null;
  occurrence_id: string | null;
  camera_id: string;
  camera_name: string;
  roi_id: string | null;
  roi_name: string | null;
  camera_session_id: string | null;
  canonical_track_id: string | null;
  kind: AlertKind;
  object_class: string | null;
  person_track_ids: string[];
  vehicle_track_id: string | null;
  group_id: string | null;
  started_at: string;
  last_observed_at: string;
  ended_at: string | null;
  present_since: string | null;
  observed_duration_ms: number | null;
  status: "active" | "ended";
  handling_status: HandlingStatus;
  handled_at: string | null;
  risk_level: SecurityEvent["risk_level"];
  has_snapshot: boolean;
  has_clip: boolean;
  revision: number | null;
  hidden: boolean;
}
export interface AlertPage { items: AlertItem[]; next_cursor: string | null; as_of: string }
export interface AlertCounts {
  pending: number;
  high: number;
  today: number;
  closed: number;
  all: number;
  ongoing: number;
  top_ongoing_alert: AlertItem | null;
  as_of: string;
  today_start: string;
  today_end: string;
  timezone: string;
}
export interface HandlingTransition {
  from_status: HandlingStatus;
  to_status: HandlingStatus;
  handled_by_user_public_id: string;
  note: string | null;
  occurred_at: string;
}

/** UUIDs can coincide across source tables; all UI identity includes the source. */
export function alertKey(item: Pick<AlertItem, "subject_type" | "subject_id">): string {
  return `${item.subject_type}:${item.subject_id}`;
}
