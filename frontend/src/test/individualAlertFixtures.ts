import type { AlertCounts, AlertItem, AlertPage } from "../alerts/individualTypes";

export function alertFixture(changes: Partial<AlertItem> = {}): AlertItem {
  return { subject_type: "security_event", subject_id: "event-a", event_id: "event-a", occurrence_id: null,
    camera_id: "camera-a", camera_name: "CAM 01", roi_id: "roi-a", roi_name: "Vùng cổng",
    camera_session_id: "session-a", canonical_track_id: "session-a:8", kind: "intrusion", object_class: "person",
    person_track_ids: [], vehicle_track_id: null, group_id: null, started_at: "2026-11-29T00:00:00Z",
    last_observed_at: "2026-11-29T00:00:01Z", ended_at: null, present_since: null, observed_duration_ms: null,
    status: "active", handling_status: "new", handled_at: null, risk_level: "HIGH", has_snapshot: true, has_clip: false,
    revision: 1, hidden: false, ...changes };
}
export function alertPage(items: AlertItem[] = [], next: string | null = null): AlertPage {
  return { items, next_cursor: next, as_of: "2026-11-29T00:00:01Z" };
}
export function alertCounts(changes: Partial<AlertCounts> = {}): AlertCounts {
  return { pending: 1, high: 1, today: 1, closed: 0, all: 1, ongoing: 1, top_ongoing_alert: alertFixture(),
    as_of: "2026-11-29T00:00:01Z", today_start: "2026-11-28T17:00:00Z", today_end: "2026-11-29T17:00:00Z",
    timezone: "Asia/Saigon", ...changes };
}
