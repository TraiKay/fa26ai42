import { useCallback, useEffect, useRef, useState } from "react";

import { apiClient, type LiveFrameMetadata, type SecurityEvent } from "../api/client";
import type { BehaviorOccurrence } from "../behaviors/types";
import {
  ALERT_KIND_HIGHLIGHT_LEVEL,
  TRACK_HIGHLIGHT_RANK,
  type TrackHighlightLevel,
} from "../theme/detectionColors";
import { attentionConfig } from "./attentionConfig";
import { listenForEvents } from "./eventBus";
import type { AlertItem, AlertKind } from "./individualTypes";

export interface StickyCameraState {
  sessionId: string;
  trackLevels: ReadonlyMap<string, TrackHighlightLevel>;
}

interface HighlightRecord {
  level: TrackHighlightLevel;
  trackIds: string[];
  falseAlarm: boolean;
  optimistic?: boolean;
  seq: number;
}

interface CameraEntry {
  sessionId: string;
  seq: number;
  records: Map<string, HighlightRecord>;
  trackLevels: ReadonlyMap<string, TrackHighlightLevel>;
}

export const EMPTY_HIGHLIGHTS: ReadonlyMap<string, TrackHighlightLevel> = new Map();

function filterSessionTracks(trackIds: readonly string[], sessionId: string): string[] {
  const prefix = `${sessionId}:`;
  return trackIds.filter((id) => id.startsWith(prefix) && id.length > prefix.length);
}

function computeTrackLevels(
  records: Iterable<HighlightRecord>,
  sessionId: string,
): ReadonlyMap<string, TrackHighlightLevel> {
  const levels = new Map<string, TrackHighlightLevel>();
  for (const record of records) {
    if (record.falseAlarm) continue;
    for (const trackId of filterSessionTracks(record.trackIds, sessionId)) {
      const existing = levels.get(trackId);
      if (!existing || TRACK_HIGHLIGHT_RANK[record.level] > TRACK_HIGHLIGHT_RANK[existing]) {
        levels.set(trackId, record.level);
      }
    }
  }
  return levels.size === 0 ? EMPTY_HIGHLIGHTS : levels;
}

function sameHighlightMaps(
  left: ReadonlyMap<string, TrackHighlightLevel>,
  right: ReadonlyMap<string, TrackHighlightLevel>,
): boolean {
  if (left.size !== right.size) return false;
  for (const [key, value] of left) {
    if (right.get(key) !== value) return false;
  }
  return true;
}

/** Maintains session-scoped monotonic track highlights (violation > warning > normal) across all cameras. */
export function useStickyTrackHighlights() {
  const entriesRef = useRef<Map<string, CameraEntry>>(new Map());
  const reconcileRef = useRef<(() => void) | null>(null);
  const [snapshots, setSnapshots] = useState<Readonly<Record<string, StickyCameraState>>>({});
  const [hasSessions, setHasSessions] = useState(false);

  const publish = useCallback(() => {
    const next: Record<string, StickyCameraState> = {};
    for (const [cameraId, entry] of entriesRef.current) {
      next[cameraId] = { sessionId: entry.sessionId, trackLevels: entry.trackLevels };
    }
    setSnapshots(next);
  }, []);

  const observeFrame = useCallback((cameraId: string, metadata: LiveFrameMetadata) => {
    let entry = entriesRef.current.get(cameraId);
    const sessionChanged = !entry || entry.sessionId !== metadata.camera_session_id;
    if (sessionChanged) {
      entry = {
        sessionId: metadata.camera_session_id,
        seq: 0,
        records: new Map(),
        trackLevels: EMPTY_HIGHLIGHTS,
      };
      entriesRef.current.set(cameraId, entry);
    }

    let latchChanged = false;
    for (const behavior of metadata.behaviors ?? []) {
      const key = `behavior_occurrence:${behavior.occurrence_id}`;
      const existingRecord = entry!.records.get(key);
      if (existingRecord?.falseAlarm) continue;
      const trackIds = filterSessionTracks(behavior.person_track_ids, entry!.sessionId);
      if (trackIds.length === 0) continue;
      if (
        existingRecord &&
        existingRecord.trackIds.length === trackIds.length &&
        existingRecord.trackIds.every((id, index) => id === trackIds[index])
      ) {
        continue;
      }
      entry!.seq += 1;
      entry!.records.set(key, {
        level: ALERT_KIND_HIGHLIGHT_LEVEL[behavior.kind],
        trackIds,
        falseAlarm: false,
        optimistic: true,
        seq: entry!.seq,
      });
      latchChanged = true;
    }

    if (latchChanged) {
      const nextLevels = computeTrackLevels(entry!.records.values(), entry!.sessionId);
      if (!sameHighlightMaps(entry!.trackLevels, nextLevels)) {
        entry!.trackLevels = nextLevels;
      } else {
        latchChanged = false;
      }
    }

    if (sessionChanged || latchChanged) {
      publish();
    }
    if (sessionChanged) {
      setHasSessions(true);
      reconcileRef.current?.();
    }
  }, [publish]);

  useEffect(() => {
    if (!hasSessions) return;
    const controller = new AbortController();
    const { signal } = controller;
    let timer: number | undefined;
    let running = false;
    let pending = false;

    function upsert(
      cameraId: string,
      sessionId: string | null | undefined,
      subjectKey: string,
      kind: AlertKind,
      rawTrackIds: readonly string[],
      falseAlarm: boolean,
    ) {
      if (signal.aborted) return;
      const entry = entriesRef.current.get(cameraId);
      if (!entry || (sessionId && sessionId !== entry.sessionId)) return;
      const trackIds = filterSessionTracks(rawTrackIds, entry.sessionId);
      if (trackIds.length === 0) return;

      entry.seq += 1;
      entry.records.set(subjectKey, {
        level: ALERT_KIND_HIGHLIGHT_LEVEL[kind],
        trackIds,
        falseAlarm,
        seq: entry.seq,
      });
      const nextLevels = computeTrackLevels(entry.records.values(), entry.sessionId);
      if (!sameHighlightMaps(entry.trackLevels, nextLevels)) {
        entry.trackLevels = nextLevels;
        publish();
      }
    }

    function acceptSecurityEvent(event: SecurityEvent) {
      upsert(
        event.camera_id,
        null,
        `security_event:${event.event_id}`,
        event.event_type,
        [event.canonical_track_id],
        event.handling_status === "false_alarm",
      );
    }

    function acceptBehaviorOccurrence(occurrence: BehaviorOccurrence) {
      // Only stick warning highlights on people tracks, never permanently marking stationary vehicles.
      upsert(
        occurrence.camera_id,
        occurrence.camera_session_id,
        `behavior_occurrence:${occurrence.occurrence_id}`,
        occurrence.kind,
        occurrence.person_track_ids,
        occurrence.handling_status === "false_alarm",
      );
    }

    function itemTrackIds(item: AlertItem): readonly string[] {
      if (item.subject_type === "security_event") {
        return item.canonical_track_id ? [item.canonical_track_id] : [];
      }
      return item.person_track_ids;
    }

    async function reconcileCamera(cameraId: string, sessionId: string, startSeq: number) {
      const seenKeys = new Set<string>();
      try {
        let cursor: string | null = null;
        const cursors = new Set<string>();
        let latestEntry = entriesRef.current.get(cameraId);
        do {
          const page = await apiClient.listAlerts(
            {
              source: "all",
              camera_id: cameraId,
              camera_session_id: sessionId,
              chip: "all",
              include_hidden: true,
            },
            cursor,
            signal,
          );
          if (signal.aborted) return;
          latestEntry = entriesRef.current.get(cameraId);
          if (!latestEntry || latestEntry.sessionId !== sessionId) return;

          for (const item of page.items) {
            if (item.camera_session_id !== sessionId) continue;
            const key = `${item.subject_type}:${item.subject_id}`;
            seenKeys.add(key);
            upsert(
              cameraId,
              item.camera_session_id,
              key,
              item.kind,
              itemTrackIds(item),
              item.handling_status === "false_alarm",
            );
          }

          cursor = page.next_cursor;
          if (cursor && cursors.has(cursor)) {
            throw new Error("Repeated highlight cursor");
          }
          if (cursor) cursors.add(cursor);
        } while (cursor);

        let pruned = false;
        for (const [key, record] of [...latestEntry!.records.entries()]) {
          if (!record.optimistic && !seenKeys.has(key) && record.seq <= startSeq) {
            latestEntry!.records.delete(key);
            pruned = true;
          }
        }
        if (pruned) {
          const nextLevels = computeTrackLevels(latestEntry!.records.values(), sessionId);
          if (!sameHighlightMaps(latestEntry!.trackLevels, nextLevels)) {
            latestEntry!.trackLevels = nextLevels;
            publish();
          }
        }
      } catch {
        // Keep known sticky highlights while the next reconcile retries missing history.
      }
    }

    async function reconcileAll() {
      if (signal.aborted) return;
      if (running) {
        pending = true;
        return;
      }
      running = true;
      pending = false;
      window.clearTimeout(timer);
      try {
        const targets = [...entriesRef.current.entries()].map(
          ([cameraId, entry]) => [cameraId, entry.sessionId, entry.seq] as const,
        );
        await Promise.all(
          targets.map(([cameraId, sessionId, startSeq]) => reconcileCamera(cameraId, sessionId, startSeq)),
        );
      } finally {
        running = false;
        if (!signal.aborted) {
          const delay = pending ? attentionConfig.refreshDebounceMs : attentionConfig.reconcileMs;
          timer = window.setTimeout(() => void reconcileAll(), delay);
        }
      }
    }

    reconcileRef.current = () => void reconcileAll();
    const close = listenForEvents({
      onEvent: acceptSecurityEvent,
      onBehavior: acceptBehaviorOccurrence,
      onOpen: () => void reconcileAll(),
      onStatus: () => {},
    });
    void reconcileAll();

    return () => {
      reconcileRef.current = null;
      controller.abort();
      window.clearTimeout(timer);
      close();
    };
  }, [hasSessions, publish]);

  const getCamera = useCallback(
    (cameraId: string): StickyCameraState | undefined => snapshots[cameraId],
    [snapshots],
  );

  return {
    observeFrame,
    getCamera,
  };
}
