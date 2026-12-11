import { subscribeEventStream, type EventStreamStatus } from "../api/eventStream";

type Listener = Parameters<typeof subscribeEventStream>[0];
const listeners = new Set<Listener>();
let close: (()=>void) | undefined;
let status: EventStreamStatus = "connecting";

/** One authenticated stream for the mounted Live/Events consumers, closed on exit. */
export function listenForEvents(listener: Listener) {
  listeners.add(listener);
  listener.onStatus(status);
  if (!close) close = subscribeEventStream({
    onOpen: ()=>{for (const item of listeners) item.onOpen();},
    onStatus: value=>{status=value;for (const item of listeners) item.onStatus(value);},
    onEvent: event=>{for (const item of listeners) item.onEvent(event);},
    onBehavior: occurrence=>{for (const item of listeners) item.onBehavior?.(occurrence);}
  });
  return ()=>{
    listeners.delete(listener);
    if (!listeners.size) {close!();close=undefined;status="connecting";}
  };
}
