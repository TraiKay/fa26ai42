import type { ManagedRoi, ObjectGroup } from "../api/client";

export type RoiCapableRuleKey = "intrusion" | "restricted" | "loitering" | "person_near_moto";
export type DetectionRuleKey = RoiCapableRuleKey | "long_presence" | "gathering";
export type DetectionRuleMode = "full_frame" | "selected_rois";
export type DetectionRuleStatus = "active" | "disabled" | "unconfigured" | "outside_schedule";
export type WorkerApplyStatus = "applied" | "pending" | "stale" | "failed" | "unknown";
export type DetectionReasonCode =
  | "roi_none_selected"
  | "roi_missing_or_disabled"
  | "restricted_roi_missing_groups"
  | "near_moto_roi_unconfigured"
  | "restricted_full_frame_missing_groups"
  | "near_moto_full_frame_unconfigured"
  | "outside_schedule";

export interface NearMotoScheduleSlot {
  days: number[];
  start: string;
  end: string;
}

export interface NearMotoRoiConfig {
  enabled: boolean;
  always_on: boolean;
  confirm_seconds: number;
  schedules: NearMotoScheduleSlot[];
}

export interface NearMotoFullFrameConfig extends NearMotoRoiConfig {
  distance_ratio: number;
  parked_seconds: number;
  max_motion_ratio: number;
}

export interface DetectionAvailableRoi extends ManagedRoi {
  near_moto?: NearMotoRoiConfig;
}

export interface FullFrameParameters {
  groups_watched?: ObjectGroup[];
  groups_forbidden?: ObjectGroup[];
  dwell_seconds?: number;
  near_moto?: NearMotoFullFrameConfig;
}

export interface RoiRuleView {
  enabled: boolean;
  mode: DetectionRuleMode;
  selected_roi_ids: string[];
  full_frame_roi_id: string | null;
  available_rois: DetectionAvailableRoi[];
  full_frame_parameters: FullFrameParameters;
  ready: boolean;
  status: DetectionRuleStatus;
  reason: string | null;
  reason_code?: DetectionReasonCode | null;
}

export interface CameraRuleView {
  enabled: boolean;
  threshold_seconds: number;
  ready: boolean;
  status: DetectionRuleStatus;
  reason: string | null;
  reason_code?: DetectionReasonCode | null;
}

export interface CameraDetectionRules {
  intrusion: RoiRuleView;
  restricted: RoiRuleView;
  loitering: RoiRuleView;
  person_near_moto: RoiRuleView;
  long_presence: CameraRuleView;
  gathering: CameraRuleView;
}

export interface DetectionWorkerStatus {
  status: WorkerApplyStatus;
  applied_policy_checksum: string | null;
  desired_policy_checksum: string;
  camera_session_id: string | null;
  frame_sequence: number | null;
  reported_at: string | null;
  error_code: string | null;
}

export interface CameraDetectionSettings {
  camera_id: string;
  camera_name: string;
  current_revision: number;
  config_version: string;
  context_checksum: string;
  rules: CameraDetectionRules;
  worker_status: DetectionWorkerStatus;
}

export interface RoiRulePatch {
  enabled: boolean;
  mode: DetectionRuleMode;
  roi_ids: string[];
  full_frame_parameters?: {
    groups_watched?: ObjectGroup[];
    groups_forbidden?: ObjectGroup[];
    dwell_seconds?: number;
    near_moto?: Partial<NearMotoFullFrameConfig>;
  };
  roi_near_moto_overrides?: Record<string, Partial<NearMotoRoiConfig>>;
}

export interface CameraRulePatch {
  enabled?: boolean;
  threshold_seconds?: number;
}

export interface CameraDetectionSettingsPatch {
  expected_revision: number;
  expected_context_checksum: string;
  rules: {
    intrusion?: RoiRulePatch;
    restricted?: RoiRulePatch;
    loitering?: RoiRulePatch;
    person_near_moto?: RoiRulePatch;
    long_presence?: CameraRulePatch;
    gathering?: CameraRulePatch;
  };
}

export interface LiveDisplayPrefs {
  show_track_label: boolean;
  show_bounding_boxes: boolean;
  font_size_css_px: number | null;
}

