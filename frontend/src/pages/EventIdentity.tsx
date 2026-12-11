import { createContext, useContext, useEffect, useState, useSyncExternalStore, type ReactNode } from "react";
import { apiClient, type SecurityEvent } from "../api/client";
import { eventMessages } from "../i18n/eventMessages";
import { liveMessages } from "../i18n/liveMessages";
import type { Locale } from "../i18n/messages";
import { eventCode, objectLabel, recordName, trackSession, zoneDisplayName } from "./displayIdentity";

const IdentityContext = createContext({ names: new Map<string, string>(), eventIds: [] as string[] });
let knownEventIds: string[] = [];
const codeListeners = new Set<() => void>();
function subscribeCodes(listener: () => void) {
  codeListeners.add(listener);
  return () => { codeListeners.delete(listener); };
}
function eventIdsSnapshot() { return knownEventIds; }

export function EventIdentityProvider({ events, children }: { events: SecurityEvent[]; children: ReactNode }) {
  const [names, setNames] = useState(new Map<string, string>());
  const knownIds = useSyncExternalStore(subscribeCodes, eventIdsSnapshot);
  const eventKey = events.map((item) => item.event_id).sort().join(",");
  useEffect(() => {
    const ids = new Set(knownEventIds);
    for (const id of eventKey.split(",").filter(Boolean)) ids.add(id);
    if (ids.size !== knownEventIds.length) {
      knownEventIds = [...ids];
      for (const listener of codeListeners) listener();
    }
  }, [eventKey]);
  const cameraKey = [...new Set(events.map((item) => item.camera_id))].sort().join(",");
  useEffect(() => {
    if (!cameraKey) return;
    const controller = new AbortController();
    for (const cameraId of cameraKey.split(",")) {
      void apiClient.getCamera(cameraId, controller.signal).then((camera) => {
        if (!controller.signal.aborted) setNames((previous) => new Map(previous).set("camera:" + cameraId, camera.name));
      }).catch(() => {});
      void apiClient.listCameraRois(cameraId, controller.signal).then((rois) => {
        if (!controller.signal.aborted) setNames((previous) => {
          const next = new Map(previous);
          for (const roi of rois) next.set("roi:" + roi.public_id, roi.name);
          return next;
        });
      }).catch(() => {});
    }
    return () => controller.abort();
  }, [cameraKey]);
  return <IdentityContext.Provider value={{names, eventIds: [...knownIds, ...events.map((item) => item.event_id)]}}>
    {children}
  </IdentityContext.Provider>;
}

export function useEventIdentity(event: SecurityEvent, locale: Locale) {
  const { names, eventIds } = useContext(IdentityContext);
  const text = liveMessages[locale];
  return {
    code: eventCode(event.event_id, eventIds),
    camera: recordName(names.get("camera:" + event.camera_id), event.camera_id, text.camera),
    roi: zoneDisplayName(names.get("roi:" + event.roi_id) || event.metadata?.attributes?.roi_name || event.metadata?.roi_name, event.roi_id, locale),
    object: objectLabel(event.metadata?.attributes?.semantic_class || event.metadata?.semantic_class || event.object_class, event.canonical_track_id, locale)
  };
}

export function EventIdentitySummary({ event, locale = "vi" }: { event: SecurityEvent; locale?: Locale }) {
  const identity = useEventIdentity(event, locale);
  return <span className="event-identity-summary">
    <span>{identity.code} · {identity.camera}</span>
    <span>{identity.roi} · {identity.object}</span>
  </span>;
}

export function EventIdentifiers({ event, locale = "vi" }: { event: SecurityEvent; locale?: Locale }) {
  const text = eventMessages[locale];
  const [status, setStatus] = useState<"copied"|"copyFailed">();
  const ids = {
    event_id: event.event_id, camera_id: event.camera_id, roi_id: event.roi_id,
    canonical_track_id: event.canonical_track_id, camera_session_id: trackSession(event.canonical_track_id)
  };
  async function copy() {
    try {
      await navigator.clipboard.writeText(JSON.stringify(ids, null, 2));
      setStatus("copied");
    } catch {
      setStatus("copyFailed");
    }
  }
  return <details className="event-technical">
    <summary>{text.technical}</summary>
    <dl className="event-facts">{Object.entries(ids).map(([key, value]) =>
      <div className="technical-id" key={key}><dt>{key}</dt><dd>{value === eventMessages.vi.idMissing ? text.idMissing : value}</dd></div>)}
      <div><dt>{text.scoreCompatibility}</dt><dd>{event.risk_score}/100</dd></div></dl>
    <button type="button" className="secondary-button" onClick={() => void copy()}>{text.copyIds}</button>
    {status && <p role="status">{text[status]}</p>}
  </details>;
}
