import { describe, expect, it } from "vitest";
import { IndividualAttentionTracker } from "./useIndividualAttention";
import type { AlertItem } from "./individualTypes";

const item = (id: string, change: Partial<AlertItem> = {}): AlertItem => ({
  subject_type: "security_event", subject_id: id, event_id: id, occurrence_id: null,
  camera_id: "camera-1", camera_name: "CAM 01", roi_id: "roi-1", roi_name: "Cổng",
  camera_session_id: "session", canonical_track_id: "session:1", kind: "intrusion",
  object_class: "person", person_track_ids: [], vehicle_track_id: null, group_id: null,
  started_at: "2026-11-29T10:00:01Z", last_observed_at: "2026-11-29T10:00:01Z", ended_at: null,
  present_since: null, observed_duration_ms: null, status: "active", handling_status: "new",
  handled_at: null, risk_level: "HIGH", has_snapshot: false, has_clip: false, revision: 1, hidden: false,
  ...change,
});

describe("individual attention identity", () => {
  it("hydrates silently and signals two independent tracks even in the same ROI", () => {
    const tracker = new IndividualAttentionTracker();
    expect(tracker.reconcile([item("old")], "2026-11-29T10:00:02Z")).toEqual([]);
    const first = item("a", {started_at: "2026-11-29T10:00:03Z"});
    const second = item("b", {started_at: "2026-11-29T10:00:04Z", canonical_track_id: "session:2"});
    expect(tracker.reconcile([second, first, item("old")], "2026-11-29T10:00:05Z")).toEqual([second, first]);
    expect(tracker.reconcile([{...first, status: "ended", revision: 2}, second], "2026-11-29T10:00:06Z")).toEqual([]);
  });

  it("does not confuse equal UUIDs in security and behavior tables", () => {
    const tracker = new IndividualAttentionTracker();
    tracker.reconcile([], "2026-11-29T10:00:00Z");
    const security = item("same");
    const behavior = item("same", {subject_type: "behavior_occurrence", event_id: null, occurrence_id: "same", kind: "gathering", group_id: "real-group"});
    expect(tracker.reconcile([security, behavior], "2026-11-29T10:00:02Z")).toEqual([security, behavior]);
    expect(tracker.reconcile([behavior], "2026-11-29T10:00:03Z")).toEqual([]);
  });

  it("signals delayed starts and ignores handled, hidden and low risk records", () => {
    const tracker = new IndividualAttentionTracker();
    tracker.reconcile([], "2026-11-29T10:00:00Z");
    const delayed = item("before", {started_at: "2026-11-29T09:59:59Z"});
    expect(tracker.reconcile([
      delayed,
      item("handled", {handling_status: "resolved"}),
      item("hidden", {hidden: true}),
      item("low", {risk_level: "LOW"}),
      item("medium", {risk_level: "MEDIUM"}),
    ], "2026-11-29T10:00:02Z")).toEqual([delayed]);
    expect(tracker.reconcile([item("critical", {risk_level: "CRITICAL"})], "2026-11-29T10:00:03Z")).toHaveLength(1);
  });
});
