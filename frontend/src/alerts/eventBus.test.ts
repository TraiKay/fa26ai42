import { afterEach, expect, it, vi } from "vitest";
import type { BehaviorOccurrence } from "../behaviors/types";
import type { SecurityEvent } from "../api/client";
import { subscribeEventStream } from "../api/eventStream";
import { listenForEvents } from "./eventBus";

vi.mock("../api/eventStream", () => ({ subscribeEventStream: vi.fn() }));
afterEach(() => vi.clearAllMocks());
it("shares one SSE connection, discriminates payloads and closes only after the last subscriber", () => {
  const close = vi.fn();
  let source!: Parameters<typeof subscribeEventStream>[0];
  vi.mocked(subscribeEventStream).mockImplementation(callbacks => { source = callbacks; return close; });
  const first = { onOpen: vi.fn(), onStatus: vi.fn(), onEvent: vi.fn(), onBehavior: vi.fn() };
  const second = { onOpen: vi.fn(), onStatus: vi.fn(), onEvent: vi.fn() };
  const stopFirst = listenForEvents(first), stopSecond = listenForEvents(second);
  expect(subscribeEventStream).toHaveBeenCalledOnce();
  expect(first.onStatus).toHaveBeenCalledWith("connecting");
  source.onStatus("connected"); source.onOpen();
  const event = { event_id: "same" } as SecurityEvent, behavior = { occurrence_id: "same" } as BehaviorOccurrence;
  source.onEvent(event); source.onBehavior?.(behavior);
  expect(first.onEvent).toHaveBeenCalledExactlyOnceWith(event); expect(second.onEvent).toHaveBeenCalledExactlyOnceWith(event);
  expect(first.onBehavior).toHaveBeenCalledExactlyOnceWith(behavior);
  expect(first.onOpen).toHaveBeenCalledOnce(); expect(second.onOpen).toHaveBeenCalledOnce();
  const third = { onOpen: vi.fn(), onStatus: vi.fn(), onEvent: vi.fn() };
  const stopThird = listenForEvents(third); expect(third.onStatus).toHaveBeenCalledExactlyOnceWith("connected");
  stopFirst(); stopSecond(); expect(close).not.toHaveBeenCalled(); stopThird(); expect(close).toHaveBeenCalledOnce();
  const next = listenForEvents(first); expect(subscribeEventStream).toHaveBeenCalledTimes(2);
  expect(first.onStatus).toHaveBeenLastCalledWith("connecting"); next(); expect(close).toHaveBeenCalledTimes(2);
});
