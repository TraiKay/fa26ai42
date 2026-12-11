import { readAccessToken } from "../auth/storage";
import type { CaptureEvidence, EventDeliveryPage, GroupCounts, GroupDetail, GroupFilters, GroupHandlingRequest, GroupHandlingResult, GroupPage, OccurrencePage, RiskPolicy } from "../alerts/types";
import type { AlertCounts, AlertFilters, AlertPage, HandlingTransition } from "../alerts/individualTypes";

export type UserRole = "admin" | "user";

export interface CurrentUser {
  public_id: string;
  username: string;
  role: UserRole;
  is_active: boolean;
}

export interface TokenResponse {
  access_token: string;
  token_type: "bearer";
  expires_in: number;
}

export interface CameraSummary {
  public_id: string;
  name: string;
}

export interface ManagedCamera extends CameraSummary {
  source_type: "rtsp" | "file";
  enabled: boolean;
  health_status: "unknown" | "online" | "offline" | "degraded";
}

export interface CameraMediaSourcesResponse {
  media_root: string;
  items: import("../pages/cameraSourceMatch").CameraMediaSourceItem[];
}

export interface CameraChange {
  name: string;
  enabled: boolean;
  source_type?: ManagedCamera["source_type"];
  source_uri?: string;
  secret_ref?: string | null;
}

export interface AlertDelivery {
  delivery_ref: string;
  event_id: string | null;
  occurrence_id?: string | null;
  subject_type?: "security_event" | "behavior_occurrence" | "test";
  status: "pending" | "sending" | "sent" | "failed" | "rate_limited" | "uncertain";
  attempt_count: number;
  created_at: string;
  next_attempt_at: string | null;
  sent_at: string | null;
  last_error_code: string | null;
}

export type HandlingStatus = "new" | "acknowledged" | "resolved" | "dismissed" | "false_alarm";
export type HandlingAction = Exclude<HandlingStatus, "new">;

export interface SecurityEvent {
  event_id: string;
  revision?: number;
  hidden?: boolean;
  event_type: "intrusion" | "restricted" | "loitering";
  status: "active" | "ended";
  handling_status: HandlingStatus;
  handling_note: string | null;
  camera_id: string;
  roi_id: string;
  canonical_track_id: string;
  object_class: string;
  risk_score: number;
  risk_level: "LOW" | "MEDIUM" | "HIGH" | "CRITICAL";
  started_at: string;
  snapshot_path: string | null;
  clip_path?: string | null;
  bbox?: {x1:number;y1:number;x2:number;y2:number};
  last_observed_at?: string;
  ended_at?: string|null;
  metadata?: {
    roi_name?: string; semantic_class?: string | null;
    attributes?: {roi_name?:string;semantic_class?:string|null;evidence?:CaptureEvidence;risk_policy?:RiskPolicy};
    risk_factors?: Record<string,number>;
  };
}

export interface LiveFrameMetadata {
  schema_version?: "1.0.0" | "2.0.0";
  behaviors?: import("../behaviors/types").LiveBehavior[];
  camera_session_id: string;
  frame_sequence: number;
  captured_at: string;
  source: { width: number; height: number };
  objects: Array<{
    canonical_track_id: string;
    class_name: string;
    group: ObjectGroup;
    foot_point: { x: number; y: number };
    semantic_class: "person_moto" | null;
    bbox: { x1: number; y1: number; x2: number; y2: number };
  }>;
}

export interface CameraRoi {
  name: string;
  enabled: boolean;
  coordinate_space: { width: number; height: number; mode: "pixel" | "normalized" };
  polygon: Array<[number, number]>;
}

export type RoiRule = SecurityEvent["event_type"];
export type ObjectGroup = "people" | "two_wheelers" | "four_wheelers";

export interface RoiChange extends CameraRoi {
  rule_type: RoiRule;
  groups_watched: ObjectGroup[];
  groups_forbidden: ObjectGroup[];
  rule_parameters: Record<string, unknown>;
}

export interface ManagedRoi extends RoiChange {
  public_id: string;
}

export type ConfigScope = "global" | "camera" | "roi";
export type ConfigOverrides = Record<string, unknown>;
export interface EffectiveConfig {
  current_revision:number;config_version:"2.0.0"|"3.0.0";active_override:ConfigOverrides;effective_config:ConfigOverrides;checksum:string;
}

export interface ConfigTarget {
  scope: ConfigScope;
  scope_public_id: string | null;
}

export interface ConfigRevision extends ConfigTarget {
  config: ConfigOverrides;
  config_version: string;
  revision: number;
  checksum: string;
  is_active: boolean;
}

export interface AuthApi {
  login: (username: string, password: string) => Promise<TokenResponse>;
  getCurrentUser: () => Promise<CurrentUser>;
  setUnauthorizedHandler: (handler: () => void) => void;
}

interface ApiClientOptions {
  baseUrl: string;
  getAccessToken: () => string | null;
  onUnauthorized?: () => void;
}

interface ErrorPayload {
  detail?: unknown;
}

export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

export type StorageSubjectType = "security_event" | "behavior_occurrence";
export type StorageCleanupMode = "orphans" | "retention" | "wipe_videos" | "wipe_videos_and_snapshots";

export interface StorageUiFlags {
  delete_all_enabled: boolean;
}

export interface StoragePolicy {
  delete_all_enabled: boolean;
  auto_cleanup_enabled: boolean;
  cleanup_interval_minutes: number;
  clip_retention_days: number;
  snapshot_retention_days: number;
  media_max_gb: number;
  history_retention_days: number;
  preserve_unhandled: boolean;
}

export interface StorageRecentMediaItem {
  subject_type: StorageSubjectType;
  subject_id: string;
  kind: string;
  camera_name: string;
  started_at: string;
  has_clip: boolean;
  has_snapshot: boolean;
  size_bytes: number;
}

export interface StorageStatsResponse {
  media_root: string;
  protected_directories: string[];
  storage: {
    events_bytes: number;
    events_files: number;
    behaviors_bytes: number;
    behaviors_files: number;
    roi_cache_bytes: number;
    roi_cache_files: number;
    total_evidence_bytes: number;
    total_clip_files: number;
    total_snapshot_files: number;
    orphan_directories_count: number;
    orphan_bytes: number;
  };
  database: {
    events: number;
    events_hidden: number;
    behavior_occurrences: number;
    event_evidence: number;
    deliveries: number;
  };
  policy: StoragePolicy;
  recent_items: StorageRecentMediaItem[];
}

export interface StorageCleanupResult {
  dry_run: boolean;
  mode: StorageCleanupMode;
  deleted_files: number;
  deleted_directories: number;
  freed_bytes: number;
  cleared_db_media_refs: number;
  deleted_db_events: number;
  deleted_db_behaviors: number;
}

export interface StorageDeleteSingleResult {
  subject_type: StorageSubjectType;
  subject_id: string;
  include_snapshots: boolean;
  deleted_files: number;
  deleted_directories: number;
  freed_bytes: number;
}

export interface DeleteAllResult {
  cutoff_at: string;
  deleted_events: number;
  deleted_event_groups: number;
  deleted_behavior_occurrences: number;
  deleted_deliveries: number;
  deleted_other_rows: number;
  deleted_files: number;
  deleted_directories: number;
  freed_bytes: number;
}

export class ApiClient implements AuthApi {
  private readonly baseUrl: string;
  private readonly getAccessToken: () => string | null;
  private onUnauthorized: () => void;

  constructor({ baseUrl, getAccessToken, onUnauthorized = () => undefined }: ApiClientOptions) {
    this.baseUrl = baseUrl.replace(/\/+$/, "");
    this.getAccessToken = getAccessToken;
    this.onUnauthorized = onUnauthorized;
  }

  setUnauthorizedHandler(handler: () => void): void {
    this.onUnauthorized = handler;
  }

  async login(username: string, password: string): Promise<TokenResponse> {
    return this.request<TokenResponse>(
      "/auth/token",
      {
        method: "POST",
        body: JSON.stringify({ username, password })
      },
      false
    );
  }

  async getCurrentUser(): Promise<CurrentUser> {
    return this.request<CurrentUser>("/auth/me");
  }

  async listCameras(signal: AbortSignal): Promise<ManagedCamera[]> {
    return this.request<ManagedCamera[]>("/cameras", { signal, cache: "no-store" });
  }

  listCameraMediaSources(signal: AbortSignal): Promise<CameraMediaSourcesResponse> {
    return this.request<CameraMediaSourcesResponse>("/cameras/media-sources", { signal, cache: "no-store" });
  }

  getCamera(id: string, signal: AbortSignal): Promise<ManagedCamera> {
    return this.request(`/cameras/${encodeURIComponent(id)}`, { signal, cache: "no-store" });
  }

  saveCamera(id: undefined, change: CameraChange, signal: AbortSignal): Promise<ManagedCamera>;
  saveCamera(id: string, change: Partial<CameraChange>, signal: AbortSignal): Promise<ManagedCamera>;
  saveCamera(id: string | undefined, change: Partial<CameraChange>, signal: AbortSignal): Promise<ManagedCamera> {
    const path = id ? `/cameras/${encodeURIComponent(id)}` : "/cameras";
    return this.request(path, { method: id ? "PATCH" : "POST", signal, body: JSON.stringify(change) });
  }

  async removeCamera(id: string, signal: AbortSignal): Promise<void> {
    await this.fetchResponse(`/cameras/${encodeURIComponent(id)}`, { method: "DELETE", signal });
  }

  listEvents(signal: AbortSignal): Promise<SecurityEvent[]> {
    return this.request("/events", { signal, cache: "no-store" });
  }

  listAlerts(filters: AlertFilters, cursor: string | null, signal: AbortSignal): Promise<AlertPage> {
    return this.request(`/alerts${this.alertQuery(filters, cursor, true)}`, { signal, cache: "no-store" });
  }

  getAlertCounts(filters: AlertFilters, signal: AbortSignal): Promise<AlertCounts> {
    return this.request(`/alerts/counts${this.alertQuery(filters, null, false)}`, { signal, cache: "no-store" });
  }

  private alertQuery(filters: AlertFilters, cursor: string | null, list: boolean): string {
    const query = new URLSearchParams();
    for (const [key, value] of Object.entries(filters)) {
      if (key === "limit" || key === "chip" || value === undefined) continue;
      query.set(key, String(value));
    }
    if (list) {
      query.set("limit", String(filters.limit ?? 50));
      if (filters.chip) query.set("chip", filters.chip);
      if (cursor) query.set("cursor", cursor);
    }
    return query.size ? `?${query}` : "";
  }

  async deleteEvent(id: string, revision: number, signal: AbortSignal): Promise<void> {
    await this.fetchResponse(`/events/${encodeURIComponent(id)}`, {
      method: "DELETE", signal, headers: { "If-Match": `"${revision}"` },
    });
  }

  listEventHandlingTransitions(id: string, signal: AbortSignal): Promise<HandlingTransition[]> {
    return this.request(`/events/${encodeURIComponent(id)}/handling-transitions`, { signal, cache: "no-store" });
  }

  listBehaviorHandlingTransitions(id: string, signal: AbortSignal): Promise<HandlingTransition[]> {
    return this.request(`/behavior-occurrences/${encodeURIComponent(id)}/handling-transitions`, { signal, cache: "no-store" });
  }

  listBehaviorDeliveries(id: string, cursor: string | null, signal: AbortSignal): Promise<EventDeliveryPage> {
    const query = new URLSearchParams({ limit: "50" });
    if (cursor) query.set("cursor", cursor);
    return this.request(`/behavior-occurrences/${encodeURIComponent(id)}/deliveries?${query}`, { signal, cache: "no-store" });
  }

  listEventGroups(filters: GroupFilters, cursor: string | null, signal: AbortSignal): Promise<GroupPage> {
    return this.request(`/events/groups${this.groupQuery(filters, cursor, true)}`, {signal,cache:"no-store"});
  }

  getEventGroupCounts(filters: GroupFilters, signal: AbortSignal): Promise<GroupCounts> {
    return this.request(`/events/counts${this.groupQuery(filters, null, false)}`, {signal,cache:"no-store"});
  }

  getEventGroup(id: string, signal: AbortSignal): Promise<GroupDetail> {
    return this.request(`/events/groups/${encodeURIComponent(id)}`, {signal,cache:"no-store"});
  }

  async deleteEventGroup(id: string, revision: number, signal: AbortSignal): Promise<void> {
    await this.fetchResponse(`/events/groups/${encodeURIComponent(id)}`, {
      method:"DELETE",signal,headers:{"If-Match":`"${revision}"`}
    });
  }

  listEventGroupOccurrences(id: string, cursor: string | null, signal: AbortSignal): Promise<OccurrencePage> {
    const query = new URLSearchParams({limit:"50"});
    if (cursor) query.set("cursor",cursor);
    return this.request(`/events/groups/${encodeURIComponent(id)}/events?${query}`, {signal,cache:"no-store"});
  }

  updateEventGroup(id: string, body: GroupHandlingRequest, signal: AbortSignal): Promise<GroupHandlingResult> {
    return this.request(`/events/groups/${encodeURIComponent(id)}`, {method:"PATCH",signal,body:JSON.stringify(body)});
  }

  async getEventFullSnapshot(id: string, signal: AbortSignal): Promise<Blob> {
    return (await this.fetchResponse(`/events/${encodeURIComponent(id)}/full-snapshot`, {
      signal,cache:"no-store",headers:{Accept:"image/jpeg"}
    })).blob();
  }

  async getEventClip(id: string, signal: AbortSignal, annotated: "none" | "roi" = "none"): Promise<Blob> {
    const suffix = annotated === "roi" ? "?annotated=roi" : "";
    return (await this.fetchResponse(`/events/${encodeURIComponent(id)}/clip${suffix}`, {
      signal,cache:"no-store",headers:{Accept:"video/mp4"}
    })).blob();
  }

  listEventDeliveries(id: string, cursor: string | null, signal: AbortSignal): Promise<EventDeliveryPage> {
    const query = new URLSearchParams({limit:"50"});
    if (cursor) query.set("cursor",cursor);
    return this.request(`/events/${encodeURIComponent(id)}/deliveries?${query}`, {signal,cache:"no-store"});
  }

  private groupQuery(filters: GroupFilters, cursor: string | null, list: boolean): string {
    const query = new URLSearchParams();
    for (const key of ["camera_id","roi_id","event_type"] as const) {
      if (filters[key]) query.set(key,filters[key]);
    }
    if (list) {
      if (filters.chip) query.set("chip",filters.chip);
      query.set("limit","50");
      if (cursor) query.set("cursor",cursor);
    }
    return query.size ? `?${query}` : "";
  }

  listCameraEvents(cameraId: string, signal: AbortSignal): Promise<SecurityEvent[]> {
    return this.request(`/events?camera_id=${encodeURIComponent(cameraId)}&limit=100`, { signal, cache: "no-store" });
  }

  openEventStream(cursor: string, signal: AbortSignal): Promise<Response> {
    const headers = new Headers({ Accept: "text/event-stream" });
    if (cursor) headers.set("Last-Event-ID", cursor);
    return this.fetchResponse("/events/stream", { signal, headers, cache: "no-store" });
  }

  getEvent(eventId: string, signal: AbortSignal): Promise<SecurityEvent> {
    return this.request(`/events/${encodeURIComponent(eventId)}`, { signal, cache: "no-store" });
  }

  async getEventSnapshot(eventId: string, signal: AbortSignal): Promise<Blob> {
    const response = await this.fetchResponse(`/events/${encodeURIComponent(eventId)}/snapshot`, {
      signal, cache: "no-store", headers: { Accept: "image/jpeg" }
    });
    return response.blob();
  }

  updateEventHandling(eventId: string, status: HandlingAction, note: string | null,
    signal: AbortSignal): Promise<SecurityEvent> {
    return this.request(`/events/${encodeURIComponent(eventId)}/handling`, {
      method: "PATCH", signal, body: JSON.stringify({ handling_status: status, note })
    });
  }

  listCameraRois(cameraId: string, signal: AbortSignal): Promise<ManagedRoi[]> {
    return this.request(`/cameras/${encodeURIComponent(cameraId)}/rois`, { signal, cache: "no-store" });
  }

  saveRoi(cameraId: string, roiId: string | undefined, change: RoiChange, signal: AbortSignal): Promise<ManagedRoi> {
    const path = roiId ? `/rois/${encodeURIComponent(roiId)}` : `/cameras/${encodeURIComponent(cameraId)}/rois`;
    return this.request(path, { method: roiId ? "PATCH" : "POST", signal, body: JSON.stringify(change) });
  }

  async removeRoi(roiId: string, signal: AbortSignal): Promise<void> {
    await this.fetchResponse(`/rois/${encodeURIComponent(roiId)}`, { method: "DELETE", signal });
  }

  listConfigRevisions(signal: AbortSignal): Promise<ConfigRevision[]> {
    return this.request("/config-revisions", { signal, cache: "no-store" });
  }

  createConfigRevision(target: ConfigTarget, config: ConfigOverrides, signal: AbortSignal): Promise<ConfigRevision> {
    return this.request("/config-revisions", {
      method: "POST", signal, body: JSON.stringify({ ...target, config_version: "1.1.0", config })
    });
  }

  getEffectiveConfig(signal:AbortSignal):Promise<EffectiveConfig> {
    return this.request("/config-revisions/effective?scope=global",{signal,cache:"no-store"});
  }

  createConfigRevisionV2(target:ConfigTarget,config:ConfigOverrides,expectedRevision:number,signal:AbortSignal,version:"2.0.0"|"3.0.0"="2.0.0"):Promise<ConfigRevision> {
    return this.request("/config-revisions",{method:"POST",signal,body:JSON.stringify({...target,config_version:version,expected_revision:expectedRevision,config})});
  }

  async getLiveFrame(cameraId: string, signal: AbortSignal): Promise<LiveFrameMetadata | null> {
    const response = await this.fetchResponse(
      `/cameras/${encodeURIComponent(cameraId)}/live-frame`,
      { signal, cache: "no-store" }
    );
    return response.status === 204 ? null : (await response.json()) as LiveFrameMetadata;
  }

  async getBehaviorLiveFrame(cameraId: string, signal: AbortSignal): Promise<LiveFrameMetadata | null> {
    try {
      const response = await this.fetchResponse(`/cameras/${encodeURIComponent(cameraId)}/live-frame-v2`, {signal, cache:"no-store"});
      if (response.status !== 204) return await response.json() as LiveFrameMetadata;
    } catch (error) {
      if (!(error instanceof ApiError && error.status === 404)) throw error;
    }
    return this.getLiveFrame(cameraId, signal);
  }

  async getBehaviorLiveImage(cameraId: string, frame: LiveFrameMetadata, signal: AbortSignal): Promise<Blob> {
    const query = new URLSearchParams({camera_session_id:frame.camera_session_id, frame_sequence:String(frame.frame_sequence)});
    const response = await this.fetchResponse(`/cameras/${encodeURIComponent(cameraId)}/live-frame-v2/image?${query}`,
      {signal, cache:"no-store", headers:{Accept:"image/jpeg"}});
    return response.blob();
  }

  listBehaviors(params: URLSearchParams, signal: AbortSignal): Promise<import("../behaviors/types").BehaviorPage> {
    return this.request(`/behavior-occurrences?${params}`, {signal, cache:"no-store"});
  }

  getBehavior(id:string, signal: AbortSignal): Promise<import("../behaviors/types").BehaviorOccurrence> {
    return this.request(`/behavior-occurrences/${encodeURIComponent(id)}`, {signal, cache:"no-store"});
  }

  handleBehavior(id:string, state: import("../behaviors/types").BehaviorHandling, signal:AbortSignal): Promise<import("../behaviors/types").BehaviorOccurrence> {
    return this.request(`/behavior-occurrences/${encodeURIComponent(id)}/handling`, {method:"PATCH", signal,
      body:JSON.stringify({handling_status:state,note:null})});
  }

  async getBehaviorMedia(
    id: string,
    kind: "snapshot" | "clip",
    signal: AbortSignal,
    annotated: "none" | "roi" = "none",
  ): Promise<Blob> {
    const suffix = kind === "clip" && annotated === "roi" ? "?annotated=roi" : "";
    const result = await this.fetchResponse(`/behavior-occurrences/${encodeURIComponent(id)}/media/${kind}${suffix}`,
      {signal, cache:"no-store", headers:{Accept:kind === "clip" ? "video/mp4" : "image/jpeg"}});
    return result.blob();
  }

  getBehaviorConfig(target:ConfigTarget, signal:AbortSignal):Promise<import("../behaviors/types").BehaviorEffective> {
    const params = new URLSearchParams({scope:target.scope});
    if (target.scope_public_id) params.set("scope_public_id",target.scope_public_id);
    return this.request(`/config-revisions/behaviors?${params}`,{signal,cache:"no-store"});
  }

  saveBehaviorConfig(target:ConfigTarget, changes:ConfigOverrides, expected_revision:number, signal:AbortSignal, version:"2.1.0"|"3.0.0"="2.1.0"):Promise<ConfigRevision> {
    return this.request("/config-revisions", {method:"POST",signal,
      body:JSON.stringify({...target,expected_revision,config_version:version,config:{behaviors:changes}})});
  }

  async getLiveImage(cameraId: string, sequence: number, signal: AbortSignal): Promise<Blob> {
    const response = await this.fetchResponse(
      `/cameras/${encodeURIComponent(cameraId)}/live-frame/image?frame_sequence=${sequence}`,
      { headers: { Accept: "image/jpeg" }, signal, cache: "no-store" }
    );
    return response.blob();
  }

  getStorageUiFlags(signal?: AbortSignal): Promise<StorageUiFlags> {
    return this.request("/storage/ui-flags", { signal, cache: "no-store" });
  }

  getStorageStats(signal?: AbortSignal): Promise<StorageStatsResponse> {
    return this.request("/storage/stats", { signal, cache: "no-store" });
  }

  updateStorageSettings(patch: Partial<StoragePolicy>, signal?: AbortSignal): Promise<StoragePolicy> {
    return this.request("/storage/settings", {
      method: "PATCH",
      signal,
      body: JSON.stringify(patch),
    });
  }

  deleteSubjectMedia(
    subjectType: StorageSubjectType,
    subjectId: string,
    includeSnapshots = false,
    signal?: AbortSignal,
  ): Promise<StorageDeleteSingleResult> {
    return this.request(
      `/storage/media/${encodeURIComponent(subjectType)}/${encodeURIComponent(subjectId)}?include_snapshots=${includeSnapshots ? "true" : "false"}`,
      { method: "DELETE", signal },
    );
  }

  runStorageCleanup(
    input: { mode: StorageCleanupMode; dry_run?: boolean; password?: string },
    signal?: AbortSignal,
  ): Promise<StorageCleanupResult> {
    return this.request("/storage/cleanup", {
      method: "POST",
      signal,
      body: JSON.stringify(input),
    }, true, false);
  }

  deleteAllHistory(password: string, signal?: AbortSignal): Promise<DeleteAllResult> {
    return this.request("/storage/delete-all", {
      method: "POST",
      signal,
      body: JSON.stringify({ password }),
    }, true, false);
  }

  private async request<T>(
    path: string,
    init: RequestInit = {},
    authenticated = true,
    triggerUnauthorized = true,
  ): Promise<T> {
    const response = await this.fetchResponse(path, init, authenticated, triggerUnauthorized);
    return (await response.json()) as T;
  }

  private async fetchResponse(
    path: string,
    init: RequestInit,
    authenticated = true,
    triggerUnauthorized = true,
  ): Promise<Response> {
    const headers = new Headers(init.headers);
    if (!headers.has("Accept")) headers.set("Accept", "application/json");
    if (init.body !== undefined) {
      headers.set("Content-Type", "application/json");
    }
    const token = authenticated ? this.getAccessToken() : null;
    if (token !== null) {
      headers.set("Authorization", `Bearer ${token}`);
    }

    const response = await fetch(`${this.baseUrl}${path}`, { ...init, headers });
    if (!response.ok) {
      const error = await this.createError(response);
      if (response.status === 401 && triggerUnauthorized) {
        this.onUnauthorized();
      }
      throw error;
    }
    return response;
  }

  private async createError(response: Response): Promise<ApiError> {
    let message = `Yêu cầu không thành công (${response.status})`;
    try {
      const body = (await response.json()) as ErrorPayload;
      if (typeof body.detail === "string" && body.detail.trim()) {
        message = body.detail;
      }
    } catch {
      // Public fallback above intentionally hides non-JSON upstream content.
    }
    return new ApiError(response.status, message);
  }
}

export const resolveApiBaseUrl = (configuredValue: string | undefined): string =>
  configuredValue?.trim() || "/api/v1";

export const apiClient = new ApiClient({
  baseUrl: resolveApiBaseUrl(import.meta.env.VITE_API_BASE_URL),
  getAccessToken: readAccessToken
});
