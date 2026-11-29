import { useCallback, useEffect, useState } from "react";

import { apiClient, type LiveFrameMetadata, type SecurityEvent } from "../api/client";
import { attentionConfig } from "./attentionConfig";
import { listenForEvents } from "./eventBus";
import type { AlertItem } from "./individualTypes";

interface ConfirmationState {
  cameraId: string;
  sessionId: string;
  trackIds: ReadonlySet<string>;
}

const emptyTracks: ReadonlySet<string> = new Set();

/** Confirmations belong to one camera session and survive tile remounts. */
export function useConfirmedIntrusions(cameraId: string | undefined) {
  const [state, setState] = useState<ConfirmationState>();
  const current = state?.cameraId === cameraId ? state : undefined;
  const sessionId = current?.sessionId;

  const observeFrame = useCallback((metadata: LiveFrameMetadata) => {
    if (!cameraId) return;
    setState(previous => {
      if (previous?.cameraId === cameraId && previous.sessionId === metadata.camera_session_id) {
        return previous;
      }
      return { cameraId, sessionId: metadata.camera_session_id, trackIds: emptyTracks };
    });
  }, [cameraId]);

  useEffect(() => {
    if (!cameraId || !sessionId) return;
    const controller = new AbortController();
    const { signal } = controller;
    const prefix = sessionId + ":";
    let timer: number | undefined;
    let running = false;
    let pending = false;

    function accept(event: SecurityEvent) {
      if (signal.aborted || event.event_type !== "intrusion" || event.camera_id !== cameraId
        || !event.canonical_track_id.startsWith(prefix) || event.canonical_track_id.length === prefix.length) {
        return;
      }
      setState(previous => {
        if (previous?.cameraId !== cameraId || previous.sessionId !== sessionId
          || previous.trackIds.has(event.canonical_track_id)) return previous;
        return { ...previous, trackIds: new Set([...previous.trackIds, event.canonical_track_id]) };
      });
    }

    function acceptItem(item: AlertItem) {
      if (item.subject_type !== "security_event" || item.camera_session_id !== sessionId
        || item.kind !== "intrusion" || !item.canonical_track_id) return;
      accept({ event_type: item.kind, camera_id: item.camera_id, canonical_track_id: item.canonical_track_id } as SecurityEvent);
    }

    async function load() {
      if (signal.aborted) return;
      if (running) { pending = true; return; }
      running = true;
      pending = false;
      window.clearTimeout(timer);
      try {
        let cursor: string | null = null;
        const cursors = new Set<string>();
        do {
          const events = await apiClient.listAlerts(
            { source: "security_event", camera_id: cameraId, camera_session_id: sessionId,
              kind: "intrusion", chip: "all", include_hidden: true }, cursor, signal
          );
          if (signal.aborted) return;
          for (const event of events.items) acceptItem(event);
          cursor = events.next_cursor;
          if (cursor && cursors.has(cursor)) throw new Error("Repeated intrusion cursor");
          if (cursor) cursors.add(cursor);
        } while (cursor);
      } catch {
        // Retain confirmed IDs while the next reconciliation retries missing history.
      } finally {
        running = false;
        if (!signal.aborted) {
          timer = window.setTimeout(() => void load(), pending ? attentionConfig.refreshDebounceMs : attentionConfig.reconcileMs);
        }
      }
    }

    const close = listenForEvents({
      onEvent: accept,
      onOpen: () => {
        void load();
      },
      onStatus: () => {},
    });
    void load();
    return () => { controller.abort(); window.clearTimeout(timer); close(); };
  }, [cameraId, sessionId]);

  return {
    observeFrame,
    sessionId,
    confirmedTrackIds: current?.trackIds ?? emptyTracks,
  };
}
