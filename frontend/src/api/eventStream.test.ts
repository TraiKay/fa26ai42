import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError, apiClient } from "./client";
import { subscribeEventStream } from "./eventStream";

const headers = { "Content-Type": "text/event-stream" };
const frame = (text: string) => new TextEncoder().encode(text);

function subscribe() {
  const callbacks = { onOpen: vi.fn(), onEvent: vi.fn(), onStatus: vi.fn() };
  return { ...callbacks, stop: subscribeEventStream(callbacks) };
}

it("routes behavior messages separately while advancing the shared reconnect cursor", async () => {
  vi.useFakeTimers();
  const open = vi.spyOn(apiClient, "openEventStream").mockResolvedValueOnce(new Response(new ReadableStream({ start(stream) {
    stream.enqueue(frame('id: 1-0\nevent: security-event\ndata: {"event_id":"same"}\n\nid: 2-0\nevent: behavior-occurrence\ndata: {"occurrence_id":"same"}\n\n'));
    stream.close();
  } }), { headers })).mockImplementation(() => new Promise(() => {}));
  const callbacks = { onOpen: vi.fn(), onEvent: vi.fn(), onBehavior: vi.fn(), onStatus: vi.fn() };
  const stop = subscribeEventStream(callbacks);
  await vi.advanceTimersByTimeAsync(0);
  expect(callbacks.onEvent).toHaveBeenCalledExactlyOnceWith({ event_id: "same" });
  expect(callbacks.onBehavior).toHaveBeenCalledExactlyOnceWith({ occurrence_id: "same" });
  await vi.advanceTimersByTimeAsync(1000);
  expect(open).toHaveBeenLastCalledWith("2-0", expect.any(AbortSignal));
  stop();
});

it("advances the behavior cursor for subscribers without a behavior callback", async () => {
  vi.useFakeTimers();
  const open = vi.spyOn(apiClient, "openEventStream").mockResolvedValueOnce(new Response(new ReadableStream({ start(stream) {
    stream.enqueue(frame('id: 9-0\nevent: behavior-occurrence\ndata: {"occurrence_id":"behavior"}\n\n'));
    stream.close();
  } }), { headers })).mockImplementation(() => new Promise(() => {}));
  const client = subscribe();
  await vi.advanceTimersByTimeAsync(1000);
  expect(client.onEvent).not.toHaveBeenCalled();
  expect(open).toHaveBeenLastCalledWith("9-0", expect.any(AbortSignal));
  client.stop();
});

it.each(['{}', '{"occurrence_id":""}'])("rejects malformed behavior SSE %s without advancing the cursor", async payload => {
  vi.useFakeTimers();
  const open = vi.spyOn(apiClient, "openEventStream").mockResolvedValueOnce(new Response(new ReadableStream({ start(stream) {
    stream.enqueue(frame(`id: 10-0\nevent: behavior-occurrence\ndata: ${payload}\n\n`));
  } }), { headers })).mockImplementation(() => new Promise(() => {}));
  const client = subscribe();
  await vi.advanceTimersByTimeAsync(1000);
  expect(open).toHaveBeenLastCalledWith("", expect.any(AbortSignal));
  client.stop();
});

afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
});

describe("Kết nối SSE", () => {
  it("cancels an active stream reader when leaving the page",async()=>{
    const cancel=vi.fn();vi.spyOn(apiClient,"openEventStream").mockResolvedValue(new Response(new ReadableStream({cancel}),{headers}));
    const client=subscribe();await vi.waitFor(()=>expect(client.onOpen).toHaveBeenCalled());client.stop();expect(cancel).toHaveBeenCalledOnce();
  });
  it("ignores heartbeat/other events and reconnects closed stream using the last cursor",async()=>{
    vi.useFakeTimers();
    const open=vi.spyOn(apiClient,"openEventStream").mockResolvedValueOnce(new Response(new ReadableStream({start(stream){
      stream.enqueue(frame(': heartbeat\n\nevent: other\ndata: {}\n\nid: 7-0\nevent: security-event\ndata: {"event_id":"event-a"}\n\n'));stream.close();
    }}),{headers})).mockImplementation(()=>new Promise(()=>{}));
    const client=subscribe();await vi.advanceTimersByTimeAsync(0);expect(client.onEvent).toHaveBeenCalledOnce();
    await vi.advanceTimersByTimeAsync(1000);expect(open).toHaveBeenLastCalledWith("7-0",expect.any(AbortSignal));client.stop();
  });
  it.each([
    "event: service-error\ndata: {}\n\n",
    'id: 2-0\nevent: security-event\ndata: {}\n\n',
    'id: 2-0\nevent: security-event\ndata: {\n\n'
  ])("nối lại khi server báo lỗi hoặc payload không hợp lệ", async (message) => {
    vi.useFakeTimers();
    const open = vi.spyOn(apiClient, "openEventStream").mockResolvedValueOnce(
      new Response(new ReadableStream({ start: (stream) => stream.enqueue(frame(message)) }), { headers })
    ).mockImplementation(() => new Promise(() => {}));
    const client = subscribe();
    await vi.advanceTimersByTimeAsync(0);
    expect(client.onStatus).toHaveBeenLastCalledWith("reconnecting");
    expect(client.onEvent).not.toHaveBeenCalled();
    await vi.advanceTimersByTimeAsync(1000);
    expect(open).toHaveBeenLastCalledWith("", expect.any(AbortSignal));
    client.stop();
  });

  it.each([new Response(null, { status: 204 }), new Response("not SSE")])(
    "thử lại khi proxy trả về phản hồi không phải SSE", async (response) => {
      vi.useFakeTimers();
      const open = vi.spyOn(apiClient, "openEventStream").mockResolvedValue(response);
      const client = subscribe();
      await vi.advanceTimersByTimeAsync(0);
      expect(client.onStatus).toHaveBeenLastCalledWith("reconnecting");
      expect(client.onOpen).not.toHaveBeenCalled();
      client.stop();
      await vi.advanceTimersByTimeAsync(3000);
      expect(open).toHaveBeenCalledOnce();
    }
  );

  it.each([401, 403])("dừng khi server từ chối xác thực hoặc quyền (%s)", async (status) => {
    vi.useFakeTimers();
    const open = vi.spyOn(apiClient, "openEventStream").mockRejectedValue(new ApiError(status, "Denied"));
    const client = subscribe();
    await vi.advanceTimersByTimeAsync(3000);
    expect(client.onStatus).toHaveBeenLastCalledWith("stopped");
    expect(open).toHaveBeenCalledOnce();
    client.stop();
  });

  it("hủy body đến muộn và không gọi callback sau khi rời trang", async () => {
    let finish!: (response: Response) => void;
    const cancel = vi.fn();
    vi.spyOn(apiClient, "openEventStream").mockReturnValue(new Promise((resolve) => { finish = resolve; }));
    const client = subscribe();
    client.stop();
    finish(new Response(new ReadableStream({ cancel }), { headers }));
    await vi.waitFor(() => expect(cancel).toHaveBeenCalledOnce());
    expect(client.onStatus).not.toHaveBeenCalled();
  });

  it("bỏ lỗi xác thực đến muộn sau khi rời trang", async () => {
    let finish!: (error: Error) => void;
    vi.spyOn(apiClient, "openEventStream").mockReturnValue(new Promise((_, reject) => { finish = reject; }));
    const client = subscribe();
    client.stop();
    finish(new ApiError(401, "Expired"));
    await Promise.resolve();
    expect(client.onStatus).not.toHaveBeenCalled();
  });

  it("nối lại khi reader lỗi và giải mã JSON nhiều dòng cùng Unicode", async () => {
    vi.useFakeTimers();
    let stream!: ReadableStreamDefaultController<Uint8Array>;
    vi.spyOn(apiClient, "openEventStream").mockResolvedValueOnce(
      new Response(new ReadableStream({ start: (controller) => { stream = controller; } }), { headers })
    );
    const client = subscribe();
    const message = frame('id: 3-0\nevent: security-event\ndata: {"event_id": "a",\ndata: "handling_note": "cổng"}\n\n');
    const split = message.indexOf(0xe1) + 1;
    stream.enqueue(message.slice(0, split));
    stream.enqueue(message.slice(split));
    await vi.advanceTimersByTimeAsync(0);
    expect(client.onEvent).toHaveBeenCalledWith({ event_id: "a", handling_note: "cổng" });
    stream.error(new Error("Connection lost"));
    await vi.advanceTimersByTimeAsync(0);
    expect(client.onStatus).toHaveBeenLastCalledWith("reconnecting");
    client.stop();
  });
});
