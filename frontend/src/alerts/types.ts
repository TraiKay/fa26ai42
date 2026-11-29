import type { AlertDelivery, HandlingStatus, SecurityEvent } from "../api/client";

export type EventType = SecurityEvent["event_type"];
export type RiskLevel = SecurityEvent["risk_level"];
export type AlertChip = "pending" | "high" | "today" | "closed" | "all";
export interface GroupFilters { camera_id?: string; roi_id?: string; event_type?: EventType; chip?: AlertChip }
export interface CaptureEvidence {
  version: string; full_snapshot_path: string;
  bbox_at_capture: {x1:number;y1:number;x2:number;y2:number};
  source_width: number; source_height: number; captured_at: string;
}
export interface RiskPolicy {
  version: string; mode: "manual_per_type"; event_type: EventType; level: RiskLevel; configuration_checksum: string;
}
export interface EventGroup {
  group_id: string; revision: number; camera_id: string; camera_name: string; roi_id: string; roi_name: string;
  event_type: EventType; risk_level: RiskLevel; event_count: number; pending_count: number;
  handling_counts: Record<HandlingStatus,number>; active_count: number; fresh_active_count: number;
  ongoing_risk_level: RiskLevel | null; first_started_at: string; last_started_at: string;
  today_event_count: number; representative_event_id: string;
}
export interface GroupDetail extends EventGroup {
  requested_group_id: string; representative_event: SecurityEvent; evidence: CaptureEvidence | null;
}
export interface GroupPage { items: EventGroup[]; next_cursor: string | null; as_of: string; timezone: string }
export interface ScopeCount {group_count:number;event_count:number}
export interface GroupCounts {
  as_of:string;timezone:string;today_start:string;today_end:string;
  pending:ScopeCount;high:ScopeCount;today:ScopeCount;closed:ScopeCount;ongoing:ScopeCount;
  top_ongoing_group_id:string|null;
}
export interface OccurrencePage { group_id:string;group_revision:number;items:SecurityEvent[];next_cursor:string|null;as_of:string }
export type GroupAction = "resolved" | "false_alarm";
export interface GroupHandlingRequest {
  operation_id:string;expected_revision:number;expected_pending_count:number;handling_status:GroupAction;note:string|null;
}
export interface GroupHandlingResult {
  operation_id:string;group_id:string;revision:number;updated_event_count:number;remaining_pending_count:number;
  handling_status:GroupAction;handled_at:string;replayed:boolean;stream_sync:"published"|"pending";
}
export interface EventDelivery extends AlertDelivery {channel_type:string;channel_name:string}
export interface EventDeliveryPage {items:EventDelivery[];next_cursor:string|null}

export const eventLabels: Record<EventType,string> = {intrusion:"Xâm nhập",restricted:"Vi phạm vùng cấm",loitering:"Lảng vảng"};
export const riskLabels: Record<RiskLevel,string> = {LOW:"Thấp",MEDIUM:"Trung bình",HIGH:"Cao",CRITICAL:"Nghiêm trọng"};
export const handlingLabels: Record<HandlingStatus,string> = {
  new:"Chưa xử lý",acknowledged:"Đã xác nhận",resolved:"Đã xử lý",dismissed:"Bỏ qua",false_alarm:"Báo nhầm"
};
