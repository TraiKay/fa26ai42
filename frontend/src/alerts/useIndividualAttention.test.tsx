import { act, cleanup, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { apiClient, type SecurityEvent } from "../api/client";
import { alertCounts, alertFixture, alertPage } from "../test/individualAlertFixtures";
import { groupFixture } from "../test/alertFixtures";
import { readSoundPreference, saveSoundPreference } from "./alertSound";
import { attentionConfig } from "./attentionConfig";
import { listenForEvents } from "./eventBus";
import { alertKey, type AlertItem } from "./individualTypes";
import { IndividualAttentionTracker, useIndividualAttention } from "./useIndividualAttention";

const audio = vi.hoisted(() => ({enable:vi.fn<() => Promise<boolean>>(),play:vi.fn<(id:string) => boolean>(),close:vi.fn()}));
vi.mock("./eventBus", () => ({ listenForEvents: vi.fn() }));
vi.mock("./alertSound", () => ({
  readSoundPreference: vi.fn(() => false), saveSoundPreference: vi.fn(),
  AlertSound: class { enable = audio.enable; play = audio.play; close = audio.close; },
}));
let listeners: Parameters<typeof listenForEvents>[0][];
let items: AlertItem[];
const security = (id: string): SecurityEvent => ({ ...groupFixture().representative_event, event_id: id, camera_id: "camera-a" });
beforeEach(() => {
  vi.useFakeTimers(); listeners = []; items = [];
  audio.enable.mockReset().mockResolvedValue(true); audio.play.mockReset().mockReturnValue(true); audio.close.mockReset();
  vi.mocked(listenForEvents).mockImplementation(listener => { listeners.push(listener); return vi.fn(); });
  vi.spyOn(apiClient, "listAlerts").mockImplementation(async () => alertPage(items));
  vi.spyOn(apiClient, "getAlertCounts").mockImplementation(async () => alertCounts({ all: items.length, pending: items.length }));
});
afterEach(() => { cleanup(); vi.restoreAllMocks(); vi.clearAllMocks(); vi.useRealTimers(); });
async function start(cameraIds?: string[]) {
  const hook = renderHook(() => useIndividualAttention(cameraIds));
  await act(async () => {});
  return hook;
}
async function reconcile() {
  await act(async () => { listeners[0].onOpen(); await vi.advanceTimersByTimeAsync(attentionConfig.refreshDebounceMs); });
}

it("hydrates silently and recognises late-ingested subjects with older start timestamps exactly once", () => {
  const tracker = new IndividualAttentionTracker();
  expect(tracker.reconcile([alertFixture()], "2026-11-29T12:00:00Z")).toEqual([]);
  const late = alertFixture({ subject_id: "late", event_id: "late", started_at: "2026-11-29T00:00:00Z" });
  expect(tracker.reconcile([late, alertFixture()], "2026-11-29T12:00:01Z")).toEqual([late]);
  expect(tracker.reconcile([{ ...late, status: "ended", revision: 2 }], "2026-11-29T12:00:02Z")).toEqual([]);
  const otherSource = { ...late, subject_type: "behavior_occurrence" as const, occurrence_id: late.subject_id, event_id: null };
  expect(tracker.reconcile([otherSource], "2026-11-29T12:00:03Z")).toEqual([otherSource]);
});
it("does not signal hidden, closed or low/medium rows and accepts acknowledged high rows", () => {
  const tracker = new IndividualAttentionTracker(); tracker.reconcile([], "now");
  const rows = [alertFixture({ subject_id: "hidden", hidden: true }), alertFixture({ subject_id: "closed", handling_status: "resolved" }),
    alertFixture({ subject_id: "low", risk_level: "LOW" }), alertFixture({ subject_id: "medium", risk_level: "MEDIUM" }),
    alertFixture({ subject_id: "ack", handling_status: "acknowledged" })];
  expect(tracker.reconcile(rows, "later")).toEqual([rows[4]]);
});
it("uses SSE only as an invalidation hint, then pulses from persisted API rows and keeps typed UUIDs distinct", async () => {
  const hook = await start();
  await act(async () => { listeners[0].onEvent(security("same")); });
  expect(hook.result.current.pulses).toEqual({});
  items = [alertFixture({ subject_id: "same", risk_level: "CRITICAL" })];
  await act(async () => { await vi.advanceTimersByTimeAsync(attentionConfig.refreshDebounceMs); });
  expect(hook.result.current.notice?.item.subject_id).toBe("same");
  expect(hook.result.current.pulses["camera-a"].item.subject_type).toBe("security_event");
  await act(async () => { await vi.advanceTimersByTimeAsync(attentionConfig.flashMs / 2); });
  items = [{ ...items[0], subject_type: "behavior_occurrence", occurrence_id: "same", event_id: null }, ...items];
  await reconcile();
  expect(hook.result.current.pulses["camera-a"].item.subject_type).toBe("behavior_occurrence");
  await act(async () => { await vi.advanceTimersByTimeAsync(attentionConfig.flashMs / 2); });
  expect(hook.result.current.pulses["camera-a"].item.subject_type).toBe("behavior_occurrence");
  await act(async () => { await vi.advanceTimersByTimeAsync(attentionConfig.flashMs); });
  expect(hook.result.current.pulses).toEqual({});
  await act(async () => { hook.result.current.clearNotice(); }); expect(hook.result.current.notice).toBeUndefined();
});
it("filters camera hints, clears a handled notice through reconcile, and does not sound on first load", async () => {
  items = [alertFixture({ risk_level: "CRITICAL" })];
  const play = audio.play;
  const hook = await start(["camera-a"]);
  expect(hook.result.current.notice).toBeUndefined();
  expect(play).not.toHaveBeenCalled();
  items = [alertFixture({ subject_id: "other", camera_id: "camera-b", risk_level: "CRITICAL" })];
  await reconcile(); expect(hook.result.current.notice).toBeUndefined();
  items = [alertFixture({ subject_id: "new", risk_level: "CRITICAL" })];
  await reconcile(); expect(hook.result.current.notice?.item.subject_id).toBe("new");
  items = []; await reconcile(); expect(hook.result.current.notice).toBeUndefined();
});
it("enables sound explicitly, preserves the stored preference and disables it after a playback failure", async () => {
  const enable = audio.enable;
  const play = audio.play;
  const hook = await start();
  expect(hook.result.current.soundEnabled).toBe(false);
  await act(async () => { await hook.result.current.toggleSound(); });
  expect(enable).toHaveBeenCalledOnce(); expect(saveSoundPreference).toHaveBeenLastCalledWith(true);
  items = [alertFixture({ subject_id: "sound-one" })]; await reconcile();
  expect(play).toHaveBeenCalledWith(alertKey(items[0]));
  play.mockReturnValueOnce(false);
  items = [alertFixture({ subject_id: "sound-two" }), ...items]; await reconcile();
  expect(hook.result.current.soundFailed).toBe(true); expect(hook.result.current.soundEnabled).toBe(false);
});
it("shows failed audio unlock and closes sound when toggled off", async () => {
  vi.mocked(readSoundPreference).mockReturnValueOnce(true);
  const enable = audio.enable.mockResolvedValueOnce(false);
  const close = audio.close;
  const hook = await start(); expect(hook.result.current.soundWanted).toBe(true);
  await act(async () => { await hook.result.current.toggleSound(); }); expect(hook.result.current.soundFailed).toBe(true);
  await act(async () => { await hook.result.current.toggleSound(); }); expect(hook.result.current.soundEnabled).toBe(true);
  await act(async () => { await hook.result.current.toggleSound(); }); expect(hook.result.current.soundEnabled).toBe(false);
  expect(close).toHaveBeenCalled(); expect(enable).toHaveBeenCalledTimes(2);
  expect(saveSoundPreference).toHaveBeenLastCalledWith(false);
});
it("ignores late audio enable completion after unmount and closes pending pulses", async () => {
  let finish!: (value: boolean) => void;
  audio.enable.mockReturnValueOnce(new Promise(resolve => { finish = resolve; }));
  const close = audio.close;
  const hook = await start(); let pending!: Promise<void>;
  act(() => { pending = hook.result.current.toggleSound(); });
  items = [alertFixture({ subject_id: "active-pulse" })]; await reconcile();
  hook.unmount(); await act(async () => { finish(true); await pending; await vi.advanceTimersByTimeAsync(attentionConfig.flashMs); });
  expect(close).toHaveBeenCalledOnce();
});
