import { ApiError, apiClient, type SecurityEvent } from "./client";
import type { BehaviorOccurrence } from "../behaviors/types";

export type EventStreamStatus = "connecting" | "connected" | "reconnecting" | "stopped";

const reconnectDelayMs = 1000;
const frameSeparator = /\r?\n\r?\n/;
const ignoreClosedReader = () => {};

function readMessage(frame: string) {
  let type = "";
  let cursor = "";
  const data: string[] = [];
  for (const line of frame.split(/\r?\n/)) {
    if (line.startsWith("event:")) type = line.slice(6).trimStart();
    if (line.startsWith("id:")) cursor = line.slice(3).trimStart();
    if (line.startsWith("data:")) data.push(line.slice(5).trimStart());
  }
  if (type === "service-error") throw new Error("SSE upstream unavailable");
  if (type === "security-event") {
    const payload: SecurityEvent = JSON.parse(data.join("\n"));
    if (!cursor || typeof payload?.event_id !== "string" || !payload.event_id) throw new Error("Invalid security event");
    return { cursor, type, payload } as const;
  }
  if (type === "behavior-occurrence") {
    const payload: BehaviorOccurrence = JSON.parse(data.join("\n"));
    if (!cursor || typeof payload?.occurrence_id !== "string" || !payload.occurrence_id) throw new Error("Invalid behavior occurrence");
    return { cursor, type, payload } as const;
  }
}

export function subscribeEventStream({
  onOpen, onEvent, onStatus, onBehavior
}: {
  onOpen: () => void;
  onEvent: (event: SecurityEvent) => void;
  onBehavior?: (occurrence: BehaviorOccurrence) => void;
  onStatus: (status: EventStreamStatus) => void;
}): () => void {
  const controller = new AbortController();
  const { signal } = controller;
  let cursor = "";
  let timer: number | undefined;
  let reader: ReadableStreamDefaultReader<Uint8Array> | undefined;

  async function connect() {
    try {
      const response = await apiClient.openEventStream(cursor, signal);
      if (!response.body || response.headers.get("Content-Type")?.split(";")[0] !== "text/event-stream") {
        throw new Error("Expected an SSE response");
      }
      reader = response.body.getReader();
      if (signal.aborted) return;
      onStatus("connected");
      onOpen();
      const decoder = new TextDecoder();
      let buffer = "";
      while (!signal.aborted) {
        const chunk = await reader.read();
        if (signal.aborted || chunk.done) break;
        buffer += decoder.decode(chunk.value, { stream: true });
        const frames = buffer.split(frameSeparator);
        buffer = frames.pop()!;
        for (const frame of frames) {
          const message = readMessage(frame);
          if (message) {
            if (message.type === "security-event") onEvent(message.payload);
            else onBehavior?.(message.payload);
            cursor = message.cursor;
          }
        }
      }
    } catch (error) {
      if (error instanceof ApiError && (error.status === 401 || error.status === 403)) {
        if (!signal.aborted) onStatus("stopped");
        return;
      }
    } finally {
      void reader?.cancel().catch(ignoreClosedReader);
      reader = undefined;
    }
    if (!signal.aborted) {
      onStatus("reconnecting");
      timer = window.setTimeout(() => void connect(), reconnectDelayMs);
    }
  }

  void connect();
  return () => {
    controller.abort();
    window.clearTimeout(timer);
    void reader?.cancel().catch(ignoreClosedReader);
  };
}
