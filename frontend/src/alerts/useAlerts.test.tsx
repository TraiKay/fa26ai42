import { act, cleanup, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { apiClient, type SecurityEvent } from "../api/client";
import type { BehaviorOccurrence } from "../behaviors/types";
import { alertCounts, alertFixture, alertPage } from "../test/individualAlertFixtures";
import { groupFixture } from "../test/alertFixtures";
import { attentionConfig } from "./attentionConfig";
import { listenForEvents } from "./eventBus";
import type { AlertFilters } from "./individualTypes";
import { useAlerts } from "./useAlerts";

vi.mock("./eventBus", () => ({ listenForEvents: vi.fn() }));
let listeners: Parameters<typeof listenForEvents>[0][];
const close = vi.fn();
beforeEach(() => {
  vi.useFakeTimers(); listeners = [];
  vi.mocked(listenForEvents).mockImplementation(listener => { listeners.push(listener); return close; });
  vi.spyOn(apiClient, "listAlerts").mockResolvedValue(alertPage([alertFixture()]));
  vi.spyOn(apiClient, "getAlertCounts").mockResolvedValue(alertCounts());
});
afterEach(() => { cleanup(); vi.restoreAllMocks(); vi.clearAllMocks(); vi.useRealTimers(); });
async function start(filters: AlertFilters = {}, allPages = false) {
  const hook = renderHook(({ filters }) => useAlerts(filters, allPages), { initialProps: { filters } });
  await act(async () => {});
  return hook;
}
const security = (changes: Partial<SecurityEvent> = {}): SecurityEvent => ({
  ...groupFixture().representative_event, camera_id: "camera-a", roi_id: "roi-a", canonical_track_id: "session-a:8", ...changes,
});
const behavior = (changes: Partial<BehaviorOccurrence> = {}): BehaviorOccurrence => ({
  occurrence_id: "event-a", camera_id: "camera-a", camera_name: "CAM 01", roi_id: "roi-a", roi_name: "Vùng cổng",
  camera_session_id: "session-a", kind: "long_presence", status: "active", started_at: "2026-11-29T00:00:00Z",
  last_observed_at: "2026-11-29T00:00:01Z", ended_at: null, observed_duration_ms: 5000, risk_level: "HIGH",
  handling_status: "new", person_track_ids: ["session-a:8"], vehicle_track_id: null, has_snapshot: true, has_clip: false, ...changes,
});

it("deduplicates pages by typed UUID, keeps latest revision and takes counts from server", async () => {
  vi.mocked(apiClient.listAlerts).mockResolvedValueOnce(alertPage([alertFixture({ revision: 3 })], "next"))
    .mockResolvedValueOnce(alertPage([alertFixture({ revision: 1 }), alertFixture({ subject_type: "behavior_occurrence", revision: null }),
      alertFixture({ subject_type: "behavior_occurrence", revision: null, handling_status: "acknowledged" })]));
  const hook = await start({}, true);
  expect(hook.result.current.items).toHaveLength(2);
  expect(hook.result.current.items?.[0].revision).toBe(3);
  expect(hook.result.current.counts?.pending).toBe(1);
  expect(hook.result.current.ongoing?.subject_id).toBe("event-a");
  expect(hook.result.current.more).toBe(false);
  expect(hook.result.current.loading).toBe(false);
  expect(apiClient.listAlerts).toHaveBeenNthCalledWith(2, {}, "next", expect.any(AbortSignal));
});
it("reloads all loaded pages from page one and resets pagination when filters change", async () => {
  vi.mocked(apiClient.listAlerts).mockResolvedValue(alertPage([alertFixture()], "next"));
  const hook = await start();
  expect(hook.result.current.more).toBe(true);
  vi.mocked(apiClient.listAlerts).mockResolvedValueOnce(alertPage([alertFixture({ revision: 2 })], "next"))
    .mockResolvedValueOnce(alertPage([alertFixture({ subject_id: "event-b", event_id: "event-b" })]));
  await act(async () => { hook.result.current.loadMore(); });
  expect(hook.result.current.items).toHaveLength(2);
  expect(hook.result.current.version).toBe(2);
  await act(async () => { hook.rerender({ filters: { camera_id: "camera-b" } }); });
  expect(apiClient.listAlerts).toHaveBeenLastCalledWith({ camera_id: "camera-b" }, null, expect.any(AbortSignal));
  expect(hook.result.current.more).toBe(true);
});
it("coalesces invalidations, queues during loading, and reconciles after network recovery", async () => {
  const hook = await start();
  vi.mocked(apiClient.listAlerts).mockRejectedValueOnce(new Error("offline"));
  await act(async () => { hook.result.current.refresh(); hook.result.current.refresh(); listeners[0].onOpen(); await vi.advanceTimersByTimeAsync(attentionConfig.refreshDebounceMs); });
  expect(apiClient.listAlerts).toHaveBeenCalledTimes(2);
  expect(hook.result.current.failed).toBe(true);
  expect(hook.result.current.items).toHaveLength(1);
  let finish!: (value: ReturnType<typeof alertPage>) => void;
  vi.mocked(apiClient.listAlerts).mockReturnValueOnce(new Promise(resolve => { finish = resolve; }));
  await act(async () => { await vi.advanceTimersByTimeAsync(attentionConfig.reconcileMs); });
  await act(async () => { hook.result.current.refresh(); finish(alertPage([])); });
  expect(hook.result.current.failed).toBe(false);
  await act(async () => { await vi.advanceTimersByTimeAsync(attentionConfig.refreshDebounceMs); });
  expect(apiClient.listAlerts).toHaveBeenCalledTimes(4);
});
it("filters security stream hints by source, camera, ROI, kind and session", async () => {
  await start({ source: "security_event", camera_id: "camera-a", roi_id: "roi-a", kind: "intrusion", camera_session_id: "session-a" });
  await act(async () => {
    const listener = listeners[0];
    listener.onEvent(security({ camera_id: "camera-b" })); listener.onEvent(security({ roi_id: "roi-b" }));
    listener.onEvent(security({ event_type: "loitering" })); listener.onEvent(security({ canonical_track_id: "old:8" }));
    listener.onBehavior?.(behavior()); await vi.advanceTimersByTimeAsync(attentionConfig.refreshDebounceMs);
  });
  expect(apiClient.listAlerts).toHaveBeenCalledOnce();
  await act(async () => { listeners[0].onEvent(security()); await vi.advanceTimersByTimeAsync(attentionConfig.refreshDebounceMs); });
  expect(apiClient.listAlerts).toHaveBeenCalledTimes(2);
});
it("filters behavior hints independently while preserving a single stream subscription", async () => {
  const hook = await start({ source: "behavior_occurrence", camera_session_id: "session-a", kind: "long_presence" });
  await act(async () => {
    listeners[0].onStatus("reconnecting"); listeners[0].onEvent(security());
    listeners[0].onBehavior?.(behavior({ camera_session_id: "old" })); listeners[0].onBehavior?.(behavior({ kind: "gathering" }));
    await vi.advanceTimersByTimeAsync(attentionConfig.refreshDebounceMs);
  });
  expect(hook.result.current.stream).toBe("reconnecting");
  expect(apiClient.listAlerts).toHaveBeenCalledOnce();
  await act(async () => { listeners[0].onBehavior?.(behavior()); await vi.advanceTimersByTimeAsync(attentionConfig.refreshDebounceMs); });
  expect(apiClient.listAlerts).toHaveBeenCalledTimes(2);
  expect(listenForEvents).toHaveBeenCalledOnce();
});
it("accepts either source for an unfiltered feed and has no ongoing item for zero current presence", async () => {
  vi.mocked(apiClient.getAlertCounts).mockResolvedValue(alertCounts({ ongoing: 0, top_ongoing_alert: null }));
  const hook = await start();
  expect(hook.result.current.ongoing).toBeUndefined();
  await act(async () => { listeners[0].onBehavior?.(behavior()); await vi.advanceTimersByTimeAsync(attentionConfig.refreshDebounceMs); });
  await act(async () => { listeners[0].onEvent(security()); await vi.advanceTimersByTimeAsync(attentionConfig.refreshDebounceMs); });
  expect(apiClient.listAlerts).toHaveBeenCalledTimes(3);
});
it("rejects repeated cursors rather than spinning forever", async () => {
  vi.mocked(apiClient.listAlerts).mockResolvedValue(alertPage([alertFixture()], "same-cursor"));
  const hook = await start({}, true);
  expect(apiClient.listAlerts).toHaveBeenCalledTimes(2);
  expect(hook.result.current.failed).toBe(true);
  expect(hook.result.current.items).toBeUndefined();
});
it("aborts late responses, suppresses late stream hints and stops timers on unmount", async () => {
  let finish!: (value: ReturnType<typeof alertPage>) => void;
  vi.mocked(apiClient.listAlerts).mockReturnValueOnce(new Promise(resolve => { finish = resolve; }));
  const hook = await start(); const signal = vi.mocked(apiClient.listAlerts).mock.calls[0][2];
  hook.unmount(); expect(signal.aborted).toBe(true); expect(close).toHaveBeenCalledOnce();
  await act(async () => { finish(alertPage([alertFixture()])); listeners[0].onOpen(); await vi.advanceTimersByTimeAsync(attentionConfig.reconcileMs * 2); });
  expect(apiClient.listAlerts).toHaveBeenCalledOnce();
});
it("ignores rejected counts after unmount and an already queued timer callback", async () => {
  let reject!: (error: Error) => void;
  vi.mocked(apiClient.getAlertCounts).mockReturnValueOnce(new Promise((_, fail) => { reject = fail; }));
  const hook = await start();
  hook.unmount();
  await act(async () => { reject(new Error("connection closed")); });
  expect(apiClient.getAlertCounts).toHaveBeenCalledOnce();
  const timer = vi.spyOn(window, "setTimeout");
  const active = await start();
  const callback = [...timer.mock.calls].reverse().find(([, delay]) => delay === attentionConfig.reconcileMs)?.[0] as () => void;
  expect(callback).toBeTypeOf("function");
  active.unmount();
  await act(async () => { callback(); });
  expect(apiClient.listAlerts).toHaveBeenCalledTimes(2);
});
