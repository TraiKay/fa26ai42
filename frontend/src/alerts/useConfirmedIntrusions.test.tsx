import { act, cleanup, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { apiClient, type LiveFrameMetadata, type SecurityEvent } from "../api/client";
import { groupFixture } from "../test/alertFixtures";
import { alertFixture, alertPage as page } from "../test/individualAlertFixtures";
import { attentionConfig } from "./attentionConfig";
import { listenForEvents } from "./eventBus";
import { useConfirmedIntrusions } from "./useConfirmedIntrusions";

vi.mock("./eventBus", () => ({ listenForEvents: vi.fn() }));
type Listener = Parameters<typeof listenForEvents>[0];
let listeners: Listener[];
const close = vi.fn();
const frame = (session = "session-a") => ({ camera_session_id: session } as LiveFrameMetadata);
const event = (changes: Partial<SecurityEvent> = {}): SecurityEvent => ({
  ...groupFixture().representative_event, event_id:"event-a",event_type:"intrusion",camera_id:"camera-a",
  canonical_track_id:"session-a:8",...changes,
});
const item = (changes: Partial<SecurityEvent> = {}) => {
  const value=event(changes);
  return alertFixture({subject_id:value.event_id,event_id:value.event_id,kind:value.event_type,
    camera_id:value.camera_id,canonical_track_id:value.canonical_track_id,status:value.status,handling_status:value.handling_status});
};

beforeEach(()=>{
  vi.useFakeTimers();listeners=[];
  vi.mocked(listenForEvents).mockImplementation(listener=>{listeners.push(listener);return close;});
  vi.spyOn(apiClient,"listAlerts").mockResolvedValue(page());
});
afterEach(()=>{cleanup();vi.restoreAllMocks();vi.clearAllMocks();vi.useRealTimers();});
async function start(camera:string|undefined="camera-a",session="session-a") {
  const hook=renderHook(({camera})=>useConfirmedIntrusions(camera),{initialProps:{camera:camera as string|undefined}});
  await act(async()=>{hook.result.current.observeFrame(frame(session));});
  return hook;
}

it("does no work outside the selected camera or before the first live session",async()=>{
  const hook=renderHook(({camera}:{camera:string|undefined})=>useConfirmedIntrusions(camera),{initialProps:{camera:undefined as string|undefined}});
  await act(async()=>{hook.result.current.observeFrame(frame());});
  expect(hook.result.current.sessionId).toBeUndefined();
  expect(hook.result.current.confirmedTrackIds.size).toBe(0);
  expect(listenForEvents).not.toHaveBeenCalled();expect(apiClient.listAlerts).not.toHaveBeenCalled();
  hook.rerender({camera:"camera-a"});expect(hook.result.current.sessionId).toBeUndefined();expect(listenForEvents).not.toHaveBeenCalled();
});
it("restores all individual pages including hidden ended handled intrusions after 200 records",async()=>{
  for(let index=0;index<4;index++) vi.mocked(apiClient.listAlerts).mockResolvedValueOnce(page(
    Array.from({length:50},(_,value)=>item({event_id:`old-${index}-${value}`,canonical_track_id:`old-session:${value}`})),`next-${index}`));
  vi.mocked(apiClient.listAlerts).mockResolvedValueOnce(page([
    {...item({status:"ended",handling_status:"resolved"}),hidden:true},
    item({event_type:"restricted",canonical_track_id:"session-a:9"}),
    {...item({canonical_track_id:"session-a:10"}),camera_session_id:"session-other"},
    {...item(),canonical_track_id:null},
    {...item(),subject_type:"behavior_occurrence"},
  ]));
  const hook=await start();expect([...hook.result.current.confirmedTrackIds]).toEqual(["session-a:8"]);
  expect(apiClient.listAlerts).toHaveBeenNthCalledWith(1,{source:"security_event",camera_id:"camera-a",camera_session_id:"session-a",kind:"intrusion",chip:"all",include_hidden:true},null,expect.any(AbortSignal));
  expect(apiClient.listAlerts).toHaveBeenCalledTimes(5);
  expect(apiClient.listAlerts).toHaveBeenNthCalledWith(5,expect.any(Object),"next-3",expect.any(AbortSignal));
});
it("marks exact session tracks idempotently and ignores unrelated events",async()=>{
  const hook=await start();const listener=listeners[0];
  await act(async()=>{
    listener.onStatus("reconnecting");listener.onEvent(event({event_type:"restricted"}));listener.onEvent(event({camera_id:"camera-b"}));
    listener.onEvent(event({canonical_track_id:"old-session:8"}));listener.onEvent(event({canonical_track_id:"session-a-other:8"}));listener.onEvent(event({canonical_track_id:"session-a:"}));
  });
  expect(hook.result.current.confirmedTrackIds.size).toBe(0);
  await act(async()=>{listener.onEvent(event());});const confirmed=hook.result.current.confirmedTrackIds;
  await act(async()=>{listener.onEvent(event());listener.onEvent(event({status:"ended",handling_status:"false_alarm"}));hook.result.current.observeFrame(frame());});
  expect(hook.result.current.confirmedTrackIds).toBe(confirmed);
  await act(async()=>{listener.onEvent(event({canonical_track_id:"session-a:9"}));});expect([...hook.result.current.confirmedTrackIds]).toEqual(["session-a:8","session-a:9"]);
});
it("keeps IDs during failure and retries individual history",async()=>{
  vi.mocked(apiClient.listAlerts).mockRejectedValueOnce(new Error("offline"));const hook=await start();
  await act(async()=>{listeners[0].onEvent(event());});
  vi.mocked(apiClient.listAlerts).mockResolvedValue(page([item({canonical_track_id:"session-a:9"})]));
  await act(async()=>{await vi.advanceTimersByTimeAsync(attentionConfig.reconcileMs);});
  expect([...hook.result.current.confirmedTrackIds]).toEqual(["session-a:8","session-a:9"]);
});
it("reconciles every interval and after reconnect",async()=>{
  const hook=await start();vi.mocked(apiClient.listAlerts).mockResolvedValue(page([item()]));
  await act(async()=>{await vi.advanceTimersByTimeAsync(attentionConfig.reconcileMs);});expect(apiClient.listAlerts).toHaveBeenCalledTimes(2);
  await act(async()=>{listeners[0].onOpen();});expect(apiClient.listAlerts).toHaveBeenCalledTimes(3);expect([...hook.result.current.confirmedTrackIds]).toEqual(["session-a:8"]);
});
it("retries incomplete pagination and keeps already confirmed tracks",async()=>{
  vi.mocked(apiClient.listAlerts).mockResolvedValueOnce(page([item()],"next")).mockRejectedValueOnce(new Error("offline"))
    .mockResolvedValue(page([item({canonical_track_id:"session-a:9"})]));const hook=await start();
  expect([...hook.result.current.confirmedTrackIds]).toEqual(["session-a:8"]);
  await act(async()=>{await vi.advanceTimersByTimeAsync(attentionConfig.reconcileMs);});expect([...hook.result.current.confirmedTrackIds]).toEqual(["session-a:8","session-a:9"]);
});
it("stops repeated cursors and retries a corrected feed",async()=>{
  vi.mocked(apiClient.listAlerts).mockResolvedValue(page([item()],"repeat"));const hook=await start();expect(apiClient.listAlerts).toHaveBeenCalledTimes(2);
  vi.mocked(apiClient.listAlerts).mockResolvedValue(page([item({canonical_track_id:"session-a:9"})]));
  await act(async()=>{await vi.advanceTimersByTimeAsync(attentionConfig.reconcileMs);});expect([...hook.result.current.confirmedTrackIds]).toEqual(["session-a:8","session-a:9"]);
});
it("resets session and rejects late old-session history and SSE",async()=>{
  let finish!:(value:ReturnType<typeof page>)=>void;
  vi.mocked(apiClient.listAlerts).mockReturnValueOnce(new Promise(resolve=>{finish=resolve;}));const hook=await start();const old=listeners[0];
  await act(async()=>{old.onEvent(event());});expect(hook.result.current.confirmedTrackIds.size).toBe(1);
  await act(async()=>{hook.result.current.observeFrame(frame("session-b"));});expect(hook.result.current.sessionId).toBe("session-b");expect(hook.result.current.confirmedTrackIds.size).toBe(0);
  await act(async()=>{finish(page([item()]));old.onEvent(event({canonical_track_id:"session-b:8"}));old.onOpen();listeners[1].onEvent(event());});
  expect(hook.result.current.confirmedTrackIds.size).toBe(0);
  await act(async()=>{listeners[1].onEvent(event({canonical_track_id:"session-b:8"}));});expect([...hook.result.current.confirmedTrackIds]).toEqual(["session-b:8"]);
});
it("aborts late individual pages on unmount and closes timers and stream",async()=>{
  let finish!:(value:ReturnType<typeof page>)=>void;
  vi.mocked(apiClient.listAlerts).mockReturnValueOnce(new Promise(resolve=>{finish=resolve;}));const hook=await start();
  const signal=vi.mocked(apiClient.listAlerts).mock.calls[0][2];hook.unmount();expect(signal.aborted).toBe(true);expect(close).toHaveBeenCalledOnce();
  await act(async()=>{finish(page([item()]));await vi.advanceTimersByTimeAsync(attentionConfig.reconcileMs*2);});expect(apiClient.listAlerts).toHaveBeenCalledOnce();
});
it("queues reconnect reconciliation while a page is loading",async()=>{
  let finish!:(value:ReturnType<typeof page>)=>void;vi.mocked(apiClient.listAlerts).mockReturnValueOnce(new Promise(resolve=>{finish=resolve;}));
  await start();await act(async()=>{listeners[0].onOpen();finish(page());});expect(apiClient.listAlerts).toHaveBeenCalledOnce();
  await act(async()=>{await vi.advanceTimersByTimeAsync(attentionConfig.refreshDebounceMs);});expect(apiClient.listAlerts).toHaveBeenCalledTimes(2);
});
it("does not expose confirmation state from another camera",async()=>{
  const hook=await start();await act(async()=>{listeners[0].onEvent(event());});hook.rerender({camera:undefined});
  expect(hook.result.current.sessionId).toBeUndefined();expect(hook.result.current.confirmedTrackIds.size).toBe(0);
  await act(async()=>{hook.result.current.observeFrame(frame());});expect(listenForEvents).toHaveBeenCalledOnce();
});
