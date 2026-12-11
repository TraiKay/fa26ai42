import { act, cleanup, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { apiClient, type LiveFrameMetadata, type SecurityEvent } from "../api/client";
import type { BehaviorOccurrence } from "../behaviors/types";
import { groupFixture } from "../test/alertFixtures";
import { alertFixture, alertPage as page } from "../test/individualAlertFixtures";
import { attentionConfig } from "./attentionConfig";
import { listenForEvents } from "./eventBus";
import { EMPTY_HIGHLIGHTS, useStickyTrackHighlights } from "./useStickyTrackHighlights";

vi.mock("./eventBus", () => ({ listenForEvents: vi.fn() }));
type Listener = Parameters<typeof listenForEvents>[0];
let listeners: Listener[];
const close = vi.fn();

const frame = (session = "session-a"): LiveFrameMetadata =>
  ({ camera_session_id: session }) as LiveFrameMetadata;

const securityEvent = (changes: Partial<SecurityEvent> = {}): SecurityEvent => ({
  ...groupFixture().representative_event,
  event_id: "event-a",
  event_type: "intrusion",
  camera_id: "camera-a",
  canonical_track_id: "session-a:8",
  ...changes,
});

const behaviorEvent = (changes: Partial<BehaviorOccurrence> = {}): BehaviorOccurrence => ({
  occurrence_id: "occ-a",
  camera_id: "camera-a",
  camera_name: "CAM 01",
  roi_id: null,
  roi_name: null,
  camera_session_id: "session-a",
  kind: "person_near_moto",
  status: "active",
  started_at: "2026-12-10T00:00:00Z",
  last_observed_at: "2026-12-10T00:00:05Z",
  ended_at: null,
  observed_duration_ms: 5000,
  risk_level: "HIGH",
  handling_status: "new",
  person_track_ids: ["session-a:1"],
  vehicle_track_id: "session-a:99",
  has_snapshot: true,
  has_clip: false,
  ...changes,
});

const securityItem = (changes: Partial<SecurityEvent> = {}) => {
  const value = securityEvent(changes);
  return alertFixture({
    subject_id: value.event_id,
    event_id: value.event_id,
    kind: value.event_type,
    camera_id: value.camera_id,
    camera_session_id: "session-a",
    canonical_track_id: value.canonical_track_id,
    status: value.status,
    handling_status: value.handling_status,
  });
};

const behaviorItem = (changes: Partial<BehaviorOccurrence> = {}) => {
  const value = behaviorEvent(changes);
  return alertFixture({
    subject_type: "behavior_occurrence",
    subject_id: value.occurrence_id,
    event_id: null,
    occurrence_id: value.occurrence_id,
    kind: value.kind,
    camera_id: value.camera_id,
    camera_session_id: value.camera_session_id ?? "session-a",
    canonical_track_id: null,
    person_track_ids: value.person_track_ids,
    vehicle_track_id: value.vehicle_track_id,
    status: value.status,
    handling_status: value.handling_status,
  });
};

beforeEach(() => {
  vi.useFakeTimers();
  listeners = [];
  vi.mocked(listenForEvents).mockImplementation((listener) => {
    listeners.push(listener);
    return close;
  });
  vi.spyOn(apiClient, "listAlerts").mockResolvedValue(page());
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.clearAllMocks();
  vi.useRealTimers();
});

it("does no work before the first live session is observed", async () => {
  const hook = renderHook(() => useStickyTrackHighlights());
  expect(hook.result.current.getCamera("camera-a")).toBeUndefined();
  expect(listenForEvents).not.toHaveBeenCalled();
  expect(apiClient.listAlerts).not.toHaveBeenCalled();
});

it("hydrates all cursor pages across security and behaviors for multiple cameras", async () => {
  for (let index = 0; index < 4; index++) {
    vi.mocked(apiClient.listAlerts).mockResolvedValueOnce(
      page(
        Array.from({ length: 50 }, (_, value) =>
          securityItem({ event_id: `old-${index}-${value}`, canonical_track_id: `old-session:${value}` }),
        ),
        `next-${index}`,
      ),
    );
  }
  vi.mocked(apiClient.listAlerts).mockResolvedValueOnce(
    page([
      { ...securityItem({ event_id: "e1", status: "ended", handling_status: "resolved" }), hidden: true },
      securityItem({ event_id: "e2", event_type: "restricted", canonical_track_id: "session-a:9" }),
      securityItem({ event_id: "e3", event_type: "loitering", canonical_track_id: "session-a:10" }),
      securityItem({ event_id: "e-false", event_type: "intrusion", canonical_track_id: "session-a:11", handling_status: "false_alarm" }),
      { ...securityItem({ event_id: "e-other", canonical_track_id: "session-a:12" }), camera_session_id: "session-other" },
      { ...securityItem({ event_id: "e-null" }), canonical_track_id: null },
      behaviorItem({
        occurrence_id: "b1",
        kind: "person_near_moto",
        person_track_ids: ["session-a:1", "session-a:10"],
        vehicle_track_id: "session-a:99",
      }),
      behaviorItem({ occurrence_id: "b-false", kind: "gathering", person_track_ids: ["session-a:13"], handling_status: "false_alarm" }),
    ]),
  );

  const hook = renderHook(() => useStickyTrackHighlights());
  await act(async () => {
    hook.result.current.observeFrame("camera-a", frame("session-a"));
  });

  const camA = hook.result.current.getCamera("camera-a");
  expect(camA?.sessionId).toBe("session-a");
  expect(camA?.trackLevels.get("session-a:8")).toBe("violation");
  expect(camA?.trackLevels.get("session-a:9")).toBe("violation");
  expect(camA?.trackLevels.get("session-a:10")).toBe("warning");
  expect(camA?.trackLevels.get("session-a:1")).toBe("warning");
  // Stationary motorbike from person_near_moto is NOT made sticky
  expect(camA?.trackLevels.has("session-a:99")).toBe(false);
  expect(camA?.trackLevels.has("session-a:11")).toBe(false);
  expect(camA?.trackLevels.has("session-a:13")).toBe(false);
  expect(apiClient.listAlerts).toHaveBeenNthCalledWith(
    1,
    { source: "all", camera_id: "camera-a", camera_session_id: "session-a", chip: "all", include_hidden: true },
    null,
    expect.any(AbortSignal),
  );
  expect(apiClient.listAlerts).toHaveBeenCalledTimes(5);
  expect(apiClient.listAlerts).toHaveBeenNthCalledWith(5, expect.any(Object), "next-3", expect.any(AbortSignal));

  // Observing the same session again is a no-op; adding camera-b reuses the single SSE stream and reconciles camera-b
  vi.mocked(apiClient.listAlerts).mockResolvedValue(page([]));
  await act(async () => {
    hook.result.current.observeFrame("camera-a", frame("session-a"));
    hook.result.current.observeFrame("camera-b", frame("session-b"));
  });
  expect(listenForEvents).toHaveBeenCalledOnce();
  expect(hook.result.current.getCamera("camera-b")).toEqual({
    sessionId: "session-b",
    trackLevels: EMPTY_HIGHLIGHTS,
  });
});

it("enforces monotonic upgrade, downgrades on false_alarm, and ignores unrelated tracks", async () => {
  const hook = renderHook(() => useStickyTrackHighlights());
  await act(async () => {
    hook.result.current.observeFrame("camera-a", frame("session-a"));
  });
  const listener = listeners[0];

  await act(async () => {
    listener.onStatus("connected");
    // Ignored: wrong camera, wrong session, empty suffix
    listener.onEvent(securityEvent({ camera_id: "camera-other" }));
    listener.onEvent(securityEvent({ canonical_track_id: "old-session:8" }));
    listener.onEvent(securityEvent({ canonical_track_id: "session-a:" }));
    listener.onBehavior?.(behaviorEvent({ camera_id: "camera-a", camera_session_id: "wrong-session" }));
    listener.onBehavior?.(behaviorEvent({ person_track_ids: ["wrong-session:1"] }));
  });
  expect(hook.result.current.getCamera("camera-a")?.trackLevels.size).toBe(0);

  // Warning (gathering/loitering) -> Violation (intrusion) -> extra warning does NOT downgrade violation!
  await act(async () => {
    listener.onBehavior?.(
      behaviorEvent({ occurrence_id: "occ-warn", kind: "gathering", person_track_ids: ["session-a:1"] }),
    );
  });
  expect(hook.result.current.getCamera("camera-a")?.trackLevels.get("session-a:1")).toBe("warning");

  await act(async () => {
    listener.onEvent(securityEvent({ event_id: "ev-viol", event_type: "intrusion", canonical_track_id: "session-a:1" }));
    listener.onBehavior?.(
      behaviorEvent({ occurrence_id: "occ-warn-2", kind: "long_presence", person_track_ids: ["session-a:1"] }),
    );
  });
  const afterUpgrade = hook.result.current.getCamera("camera-a")?.trackLevels;
  expect(afterUpgrade?.get("session-a:1")).toBe("violation");

  // Duplicate event keeps the exact map reference (no redundant state churn)
  await act(async () => {
    listener.onEvent(securityEvent({ event_id: "ev-viol", event_type: "intrusion", canonical_track_id: "session-a:1" }));
  });
  expect(hook.result.current.getCamera("camera-a")?.trackLevels).toBe(afterUpgrade);

  // Marking ev-viol as false_alarm cleanly downgrades session-a:1 back to warning (since occ-warn is still valid)
  await act(async () => {
    listener.onEvent(
      securityEvent({
        event_id: "ev-viol",
        event_type: "intrusion",
        canonical_track_id: "session-a:1",
        handling_status: "false_alarm",
      }),
    );
  });
  expect(hook.result.current.getCamera("camera-a")?.trackLevels.get("session-a:1")).toBe("warning");

  // Marking the remaining warnings false_alarm reverts session-a:1 back to normal (removed from trackLevels)
  await act(async () => {
    listener.onBehavior?.(
      behaviorEvent({
        occurrence_id: "occ-warn",
        kind: "gathering",
        person_track_ids: ["session-a:1"],
        handling_status: "false_alarm",
      }),
    );
    listener.onBehavior?.(
      behaviorEvent({
        occurrence_id: "occ-warn-2",
        kind: "long_presence",
        person_track_ids: ["session-a:1"],
        handling_status: "false_alarm",
      }),
    );
  });
  expect(hook.result.current.getCamera("camera-a")?.trackLevels.size).toBe(0);

  // Resolved status keeps sticky highlight
  await act(async () => {
    listener.onEvent(
      securityEvent({
        event_id: "ev-res",
        event_type: "restricted",
        canonical_track_id: "session-a:5",
        handling_status: "resolved",
      }),
    );
  });
  expect(hook.result.current.getCamera("camera-a")?.trackLevels.get("session-a:5")).toBe("violation");
});

it("prunes cleared records on full reconcile while keeping concurrent SSE arrivals", async () => {
  vi.mocked(apiClient.listAlerts).mockResolvedValueOnce(
    page([
      securityItem({ event_id: "e1", canonical_track_id: "session-a:1" }),
      securityItem({ event_id: "e2", canonical_track_id: "session-a:1", event_type: "loitering" }),
    ]),
  );
  const hook = renderHook(() => useStickyTrackHighlights());
  await act(async () => {
    hook.result.current.observeFrame("camera-a", frame("session-a"));
  });
  expect(hook.result.current.getCamera("camera-a")?.trackLevels.get("session-a:1")).toBe("violation");

  // Next reconcile removes e2 (leaving trackLevels identical -> map reference stays), AND later Delete All removes e1 while in-flight SSE adds e3!
  let resolveSlow!: (value: ReturnType<typeof page>) => void;
  vi.mocked(apiClient.listAlerts).mockResolvedValueOnce(
    page([securityItem({ event_id: "e1", canonical_track_id: "session-a:1" })]),
  );
  await act(async () => {
    await vi.advanceTimersByTimeAsync(attentionConfig.reconcileMs);
  });
  expect(hook.result.current.getCamera("camera-a")?.trackLevels.get("session-a:1")).toBe("violation");

  vi.mocked(apiClient.listAlerts).mockReturnValueOnce(new Promise((resolve) => { resolveSlow = resolve; }));
  await act(async () => {
    await vi.advanceTimersByTimeAsync(attentionConfig.reconcileMs);
  });
  await act(async () => {
    listeners[0].onEvent(securityEvent({ event_id: "e-inflight", canonical_track_id: "session-a:3" }));
    resolveSlow(page([]));
  });
  const levels = hook.result.current.getCamera("camera-a")?.trackLevels;
  expect(levels?.has("session-a:1")).toBe(false);
  expect(levels?.get("session-a:3")).toBe("violation");
});

it("handles failures, incomplete pagination, repeated cursors and queued reconnects", async () => {
  vi.mocked(apiClient.listAlerts)
    .mockRejectedValueOnce(new Error("offline"))
    .mockResolvedValueOnce(page([securityItem({ event_id: "e1", canonical_track_id: "session-a:1" })], "next"))
    .mockRejectedValueOnce(new Error("page-2-fail"))
    .mockResolvedValueOnce(page([securityItem({ event_id: "e8", canonical_track_id: "session-a:8" })], "repeat"))
    .mockResolvedValueOnce(page([securityItem({ event_id: "e9", canonical_track_id: "session-a:9" })], "repeat"));

  const hook = renderHook(() => useStickyTrackHighlights());
  await act(async () => {
    hook.result.current.observeFrame("camera-a", frame("session-a"));
  });
  await act(async () => {
    await vi.advanceTimersByTimeAsync(attentionConfig.reconcileMs);
  });
  expect(hook.result.current.getCamera("camera-a")?.trackLevels.get("session-a:1")).toBe("violation");

  await act(async () => {
    await vi.advanceTimersByTimeAsync(attentionConfig.reconcileMs);
  });
  expect(hook.result.current.getCamera("camera-a")?.trackLevels.get("session-a:8")).toBe("violation");

  let finish!: (value: ReturnType<typeof page>) => void;
  vi.mocked(apiClient.listAlerts).mockReturnValueOnce(new Promise((resolve) => { finish = resolve; }));
  await act(async () => {
    listeners[0].onOpen();
  });
  await act(async () => {
    listeners[0].onOpen();
    finish(page());
  });
  const callsBeforeDebounce = vi.mocked(apiClient.listAlerts).mock.calls.length;
  await act(async () => {
    await vi.advanceTimersByTimeAsync(attentionConfig.refreshDebounceMs);
  });
  expect(vi.mocked(apiClient.listAlerts).mock.calls.length).toBe(callsBeforeDebounce + 1);
});

it("resets on session change and discards late old-session responses and post-unmount signals", async () => {
  let resolveOld!: (value: ReturnType<typeof page>) => void;
  vi.mocked(apiClient.listAlerts)
    .mockReturnValueOnce(new Promise((resolve) => { resolveOld = resolve; }))
    .mockResolvedValue(page([]));

  const hook = renderHook(() => useStickyTrackHighlights());
  await act(async () => {
    hook.result.current.observeFrame("camera-a", frame("session-a"));
  });
  await act(async () => {
    listeners[0].onEvent(securityEvent({ canonical_track_id: "session-a:8" }));
  });
  expect(hook.result.current.getCamera("camera-a")?.trackLevels.size).toBe(1);

  await act(async () => {
    hook.result.current.observeFrame("camera-a", frame("session-b"));
  });
  expect(hook.result.current.getCamera("camera-a")?.sessionId).toBe("session-b");
  expect(hook.result.current.getCamera("camera-a")?.trackLevels.size).toBe(0);

  // Late response from session-a does not revive old tracks into session-b
  await act(async () => {
    resolveOld(page([securityItem({ canonical_track_id: "session-a:8" })]));
  });
  expect(hook.result.current.getCamera("camera-a")?.trackLevels.size).toBe(0);

  // Test late cursor failure/resolve after unmount & SSE fired after abort
  let resolveUnmount!: (value: ReturnType<typeof page>) => void;
  vi.mocked(apiClient.listAlerts).mockReturnValueOnce(new Promise((resolve) => { resolveUnmount = resolve; }));
  await act(async () => {
    await vi.advanceTimersByTimeAsync(attentionConfig.reconcileMs);
  });
  const signal = vi.mocked(apiClient.listAlerts).mock.calls.at(-1)![2];
  hook.unmount();
  expect(signal.aborted).toBe(true);
  expect(close).toHaveBeenCalledOnce();

  await act(async () => {
    listeners[0].onOpen();
    listeners[0].onEvent(securityEvent({ canonical_track_id: "session-b:8" }));
    resolveUnmount(page([securityItem({ canonical_track_id: "session-b:8" })]));
  });
});

it("handles session change occurring mid-page before reconciliation completes", async () => {
  let resolveMid!: (value: ReturnType<typeof page>) => void;
  vi.mocked(apiClient.listAlerts)
    .mockReturnValueOnce(new Promise((resolve) => { resolveMid = resolve; }))
    .mockResolvedValue(page([]));

  const hook = renderHook(() => useStickyTrackHighlights());
  await act(async () => {
    hook.result.current.observeFrame("camera-a", frame("session-a"));
  });
  await act(async () => {
    // Switch to session-b, then resolve session-a's promise
    hook.result.current.observeFrame("camera-a", frame("session-b"));
    resolveMid(page([securityItem({ canonical_track_id: "session-a:8" })]));
  });
  expect(hook.result.current.getCamera("camera-a")?.sessionId).toBe("session-b");
  expect(hook.result.current.getCamera("camera-a")?.trackLevels.size).toBe(0);
});

it("latches behavior warnings optimistically from live frames without dropping between SSE/reconcile, respects false_alarm and violation precedence", async () => {
  const hook = renderHook(() => useStickyTrackHighlights());
  const behaviorFrame = (behaviors: LiveFrameMetadata["behaviors"], session = "session-a"): LiveFrameMetadata =>
    ({ camera_session_id: session, behaviors }) as LiveFrameMetadata;

  await act(async () => {
    hook.result.current.observeFrame(
      "camera-a",
      behaviorFrame([
        {
          occurrence_id: "occ-empty",
          kind: "gathering",
          people_count: 1,
          person_track_ids: ["wrong-session:99"],
          vehicle_track_id: null,
          bbox: { x1: 0, y1: 0, x2: 10, y2: 10 },
          observed_duration_ms: 1000,
        },
        {
          occurrence_id: "occ-live",
          kind: "person_near_moto",
          people_count: 1,
          person_track_ids: ["session-a:1"],
          vehicle_track_id: "session-a:50",
          bbox: { x1: 0, y1: 0, x2: 20, y2: 20 },
          observed_duration_ms: 3000,
        },
      ]),
    );
  });

  // Optimistic latch sticks warning on session-a:1 immediately (never vehicle session-a:50)
  expect(hook.result.current.getCamera("camera-a")?.trackLevels.get("session-a:1")).toBe("warning");
  expect(hook.result.current.getCamera("camera-a")?.trackLevels.has("session-a:50")).toBe(false);

  // When REST reconcile runs before DB has occ-live, optimistic latch is NOT pruned!
  await act(async () => {
    await vi.advanceTimersByTimeAsync(attentionConfig.reconcileMs);
  });
  expect(hook.result.current.getCamera("camera-a")?.trackLevels.get("session-a:1")).toBe("warning");

  // Re-observing identical behaviors is a no-op; adding another member to the same occurrence updates levels
  await act(async () => {
    hook.result.current.observeFrame(
      "camera-a",
      behaviorFrame([
        {
          occurrence_id: "occ-live",
          kind: "person_near_moto",
          people_count: 1,
          person_track_ids: ["session-a:1"],
          vehicle_track_id: "session-a:50",
          bbox: { x1: 0, y1: 0, x2: 20, y2: 20 },
          observed_duration_ms: 3500,
        },
      ]),
    );
    hook.result.current.observeFrame(
      "camera-a",
      behaviorFrame([
        {
          occurrence_id: "occ-live",
          kind: "gathering",
          people_count: 2,
          person_track_ids: ["session-a:1", "session-a:2"],
          vehicle_track_id: null,
          bbox: { x1: 0, y1: 0, x2: 20, y2: 20 },
          observed_duration_ms: 4000,
        },
      ]),
    );
  });
  expect(hook.result.current.getCamera("camera-a")?.trackLevels.get("session-a:2")).toBe("warning");

  // Behavior later disappears from live frame -> both people stay yellow!
  await act(async () => {
    hook.result.current.observeFrame("camera-a", behaviorFrame([]));
  });
  expect(hook.result.current.getCamera("camera-a")?.trackLevels.get("session-a:1")).toBe("warning");
  expect(hook.result.current.getCamera("camera-a")?.trackLevels.get("session-a:2")).toBe("warning");

  // Once session-a:1 escalates to violation, a new optimistic behavior on session-a:1 keeps trackLevels unchanged
  await act(async () => {
    listeners[0].onEvent(securityEvent({ event_id: "ev-red", canonical_track_id: "session-a:1" }));
    hook.result.current.observeFrame(
      "camera-a",
      behaviorFrame([
        {
          occurrence_id: "occ-extra",
          kind: "long_presence",
          people_count: 1,
          person_track_ids: ["session-a:1"],
          vehicle_track_id: null,
          bbox: { x1: 0, y1: 0, x2: 20, y2: 20 },
          observed_duration_ms: 5000,
        },
      ]),
    );
  });
  expect(hook.result.current.getCamera("camera-a")?.trackLevels.get("session-a:1")).toBe("violation");

  // Marking occ-live as false_alarm via SSE prevents subsequent live frames with occ-live from re-latching!
  await act(async () => {
    listeners[0].onBehavior?.(
      behaviorEvent({
        occurrence_id: "occ-live",
        kind: "gathering",
        person_track_ids: ["session-a:1", "session-a:2"],
        handling_status: "false_alarm",
      }),
    );
    hook.result.current.observeFrame(
      "camera-a",
      behaviorFrame([
        {
          occurrence_id: "occ-live",
          kind: "gathering",
          people_count: 2,
          person_track_ids: ["session-a:1", "session-a:2"],
          vehicle_track_id: null,
          bbox: { x1: 0, y1: 0, x2: 20, y2: 20 },
          observed_duration_ms: 6000,
        },
      ]),
    );
  });
  expect(hook.result.current.getCamera("camera-a")?.trackLevels.get("session-a:1")).toBe("violation");
  expect(hook.result.current.getCamera("camera-a")?.trackLevels.has("session-a:2")).toBe(false);

  // Switching session clears optimistic behavior latches cleanly
  await act(async () => {
    hook.result.current.observeFrame("camera-a", behaviorFrame([], "session-b"));
  });
  expect(hook.result.current.getCamera("camera-a")?.trackLevels.size).toBe(0);
});
