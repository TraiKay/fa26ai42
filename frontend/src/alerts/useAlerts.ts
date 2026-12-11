import { useCallback, useEffect, useRef, useState } from "react";
import { apiClient } from "../api/client";
import type { EventStreamStatus } from "../api/eventStream";
import { attentionConfig } from "./attentionConfig";
import { listenForEvents } from "./eventBus";
import { alertKey, type AlertCounts, type AlertFilters, type AlertItem } from "./individualTypes";

/** Reconcile each loaded page from the start so live inserts cannot strand rows. */
export function useAlerts(filters: AlertFilters, allPages = false) {
  const key = JSON.stringify(filters);
  const [pages, setPages] = useState({ key, pages: 1 });
  const [data, setData] = useState<{ key: string; items: AlertItem[]; counts: AlertCounts; more: boolean; version: number }>();
  const [loading, setLoading] = useState(true);
  const [failed, setFailed] = useState(false);
  const [stream, setStream] = useState<EventStreamStatus>("connecting");
  const request = useRef<() => void>(undefined!);
  const refresh = useCallback(() => request.current(), []);
  const pageCount = pages.key === key ? pages.pages : 1;

  useEffect(() => {
    const controller = new AbortController();
    const scope: AlertFilters = JSON.parse(key);
    let timer: number | undefined;
    let running = false;
    let pending = false;
    let scheduled = false;
    setLoading(true);
    setFailed(false);

    function invalidate() {
      if (controller.signal.aborted) return;
      if (running) { pending = true; return; }
      if (scheduled) return;
      window.clearTimeout(timer);
      scheduled = true;
      timer = window.setTimeout(() => void load(), attentionConfig.refreshDebounceMs);
    }
    request.current = invalidate;

    async function loadPages() {
      const items = new Map<string, AlertItem>();
      const cursors = new Set<string>();
      let cursor: string | null = null;
      for (let page = 0; allPages || page < pageCount; page++) {
        const result = await apiClient.listAlerts(scope, cursor, controller.signal);
        if (controller.signal.aborted) return { items: [], more: false };
        for (const item of result.items) {
          const id = alertKey(item);
          const previous = items.get(id);
          if (!previous || (item.revision ?? 0) >= (previous.revision ?? 0)) items.set(id, item);
        }
        cursor = result.next_cursor;
        if (!cursor) break;
        if (cursors.has(cursor)) throw new Error("Repeated alert cursor");
        cursors.add(cursor);
      }
      return { items: [...items.values()], more: cursor !== null };
    }

    async function load() {
      if (controller.signal.aborted) return;
      scheduled = false;
      running = true;
      pending = false;
      setLoading(true);
      try {
        const [page, counts] = await Promise.all([loadPages(), apiClient.getAlertCounts(scope, controller.signal)]);
        if (!controller.signal.aborted) {
          setData(previous => ({ key, ...page, counts, version: (previous?.version ?? 0) + 1 }));
          setFailed(false);
        }
      } catch {
        if (!controller.signal.aborted) setFailed(true);
      } finally {
        if (!controller.signal.aborted) {
          setLoading(false);
          running = false;
          if (pending) invalidate();
          else timer = window.setTimeout(() => void load(), attentionConfig.reconcileMs);
        }
      }
    }

    function inScope(camera: string, roi: string | null | undefined, kind: string) {
      return (!scope.camera_id || scope.camera_id === camera) && (!scope.roi_id || scope.roi_id === roi)
        && (!scope.kind || scope.kind === kind);
    }
    const close = listenForEvents({
      onOpen: invalidate,
      onStatus: setStream,
      onEvent: event => {
        if (scope.source === "behavior_occurrence") return;
        if (scope.camera_session_id && !event.canonical_track_id.startsWith(scope.camera_session_id + ":")) return;
        if (inScope(event.camera_id, event.roi_id, event.event_type)) invalidate();
      },
      onBehavior: occurrence => {
        if (scope.source === "security_event") return;
        if (scope.camera_session_id && scope.camera_session_id !== occurrence.camera_session_id) return;
        if (inScope(occurrence.camera_id, occurrence.roi_id, occurrence.kind)) invalidate();
      },
    });
    void load();
    return () => { controller.abort(); close(); window.clearTimeout(timer); };
  }, [key, pageCount, allPages]);

  const current = data?.key === key ? data : undefined;
  return {
    items: current?.items,
    counts: current?.counts,
    ongoing: current?.counts.top_ongoing_alert ?? undefined,
    more: current?.more ?? false,
    version: current?.version ?? 0,
    loading, failed, stream, refresh,
    loadMore: () => setPages({ key, pages: pageCount + 1 }),
  };
}
