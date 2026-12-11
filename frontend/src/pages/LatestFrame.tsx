import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";

import { apiClient, type LiveFrameMetadata, type ManagedRoi } from "../api/client";
import {
  EMPTY_HIGHLIGHTS,
  type StickyCameraState,
} from "../alerts/useStickyTrackHighlights";
import { behaviorLabel, enableBehaviors } from "../behaviors/types";
import type { LiveDisplayPrefs } from "../detection/types";
import { countLabel, liveMessages } from "../i18n/liveMessages";
import { useLocale } from "../i18n/LocaleContext";
import { ClockIcon, UserIcon, ZoneIcon } from "../components/Icons";
import { LiveOverlay } from "./LiveOverlay";
import { eventClock, eventTime } from "./displayIdentity";

export function resolveLivePollMs(value: string | undefined): number {
  const milliseconds = Number(value);
  return Number.isFinite(milliseconds) && milliseconds >= 50 ? Math.min(milliseconds, 2147483647) : 50;
}

const pollMs = resolveLivePollMs(import.meta.env.VITE_LIVE_FRAME_POLL_MS);
type FrameState =
  | { status: "loading" | "empty" | "error" }
  | { status: "ready"; url: string; metadata: LiveFrameMetadata };

export type LiveSnapshot = { url: string | null; metadata: LiveFrameMetadata | null; rois: ManagedRoi[] };

export type LatestFrameProps = {
  cameraId: string;
  sessions: Map<string, string>;
  highlights?: StickyCameraState;
  onObserveFrame: (cameraId: string, metadata: LiveFrameMetadata) => void;
  displayPrefs?: LiveDisplayPrefs;
  roiRefreshTick?: number;
  onSnapshot?: (snapshot: LiveSnapshot) => void;
  minimal?: boolean;
};

export function LatestFrame({
  cameraId,
  sessions,
  highlights,
  onObserveFrame,
  displayPrefs,
  roiRefreshTick = 0,
  onSnapshot,
  minimal = false,
}: LatestFrameProps) {
  const { locale } = useLocale();
  const text = liveMessages[locale];
  const [frame, setFrame] = useState<FrameState>({ status: "loading" });
  const [stale, setStale] = useState(false);
  const [rois, setRois] = useState<ManagedRoi[]>([]);
  const [roiFailed, setRoiFailed] = useState(false);
  const onSnapshotRef = useRef(onSnapshot);
  onSnapshotRef.current = onSnapshot;
  const [newSession, setNewSession] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    let timer: number;
    async function loadRois() {
      try {
        const available = await apiClient.listCameraRois(cameraId, signal);
        if (!signal.aborted) { setRois(available); setRoiFailed(false); }
      } catch {
        if (!signal.aborted) setRoiFailed(true);
      } finally {
        if (!signal.aborted) timer = window.setTimeout(loadRois, 2000);
      }
    }
    void loadRois();
    return () => { controller.abort(); window.clearTimeout(timer); };
  }, [cameraId, roiRefreshTick]);

  useEffect(() => {
    onSnapshotRef.current?.({
      url: frame.status === "ready" ? frame.url : null,
      metadata: frame.status === "ready" ? frame.metadata : null,
      rois,
    });
  }, [frame, rois]);

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    let current: { url: string; metadata: LiveFrameMetadata } | undefined;
    let timer: number | undefined;
    let sessionTimer: number | undefined;
    async function loadFrame() {
      try {
        const metadata = await (enableBehaviors ? apiClient.getBehaviorLiveFrame(cameraId, signal) : apiClient.getLiveFrame(cameraId, signal));
        if (signal.aborted) return;
        if (metadata === null) {
          if (current && enableBehaviors) { setStale(true); return; }
          if (current) URL.revokeObjectURL(current.url);
          current = undefined;
          setStale(false);
          setFrame({ status: "empty" });
          return;
        }
        if (current?.metadata.camera_session_id === metadata.camera_session_id &&
            current?.metadata.frame_sequence === metadata.frame_sequence && current.metadata.schema_version === metadata.schema_version) {
          setStale(false);
          return;
        }
        const image = await (metadata.schema_version === "2.0.0" ? apiClient.getBehaviorLiveImage(cameraId, metadata, signal)
          : apiClient.getLiveImage(cameraId, metadata.frame_sequence, signal));
        if (signal.aborted) return;
        const url = URL.createObjectURL(image);
        const previousSession = sessions.get(cameraId);
        if (previousSession !== undefined && previousSession !== metadata.camera_session_id) {
          setNewSession(true);
          window.clearTimeout(sessionTimer);
          sessionTimer = window.setTimeout(() => setNewSession(false), 4000);
        }
        sessions.set(cameraId, metadata.camera_session_id);
        onObserveFrame(cameraId, metadata);
        if (current) URL.revokeObjectURL(current.url);
        current = { url, metadata };
        setStale(false);
        setFrame({ status: "ready", ...current });
      } catch {
        if (signal.aborted) return;
        if (current) setStale(true);
        else setFrame({ status: "error" });
      } finally {
        if (!signal.aborted) timer = window.setTimeout(loadFrame, pollMs);
      }
    }
    void loadFrame();
    return () => {
      controller.abort();
      window.clearTimeout(timer);
      window.clearTimeout(sessionTimer);
      if (current) URL.revokeObjectURL(current.url);
    };
  }, [cameraId, sessions, onObserveFrame]);

  const message = stale ? text.stale : text[frame.status];
  const objects = frame.status === "ready" ? frame.metadata.objects.length : null;
  const zones = rois.filter((roi) => roi.enabled).length;

  return (
    <>
      <div className={minimal ? "camera-video-viewport stream-video-viewport" : "camera-video-viewport"}>
        <div className="live-camera-stage">
          {frame.status === "ready" && <>
            <img className="latest-camera-frame" src={frame.url} alt={text.frameAlt}
              width={frame.metadata.source.width} height={frame.metadata.source.height} />
            <LiveOverlay metadata={frame.metadata} rois={rois} locale={locale}
              displayPrefs={displayPrefs}
              trackHighlights={
                highlights && highlights.sessionId === frame.metadata.camera_session_id
                  ? highlights.trackLevels
                  : EMPTY_HIGHLIGHTS
              } />
          </>}
        </div>
        {!stale && frame.status === "ready" && Boolean(frame.metadata.behaviors?.length) && <div className="live-behavior-links">
          {frame.metadata.behaviors?.map(item => <Link key={item.occurrence_id}
            to={`/events?view=behaviors&occurrence=${item.occurrence_id}`}>{behaviorLabel(item, locale)}</Link>)}
        </div>}
        <div className="camera-status-overlay" aria-live="polite" aria-atomic="true">
          {message && <p role={frame.status === "error" ? "alert" : "status"} aria-live="polite">{message}</p>}
          {roiFailed && <p role="status">{text.roiError}</p>}
          {newSession && <p role="status">{text.newSession}</p>}
        </div>
      </div>
      {!minimal && (() => {
        const fullTime = frame.status === "ready" ? eventTime(frame.metadata.captured_at, locale) : "—";
        const metaTooltip = `${text.frameTime} ${fullTime} · ${countLabel(objects, "object", locale)} · ${countLabel(zones, "zone", locale)}`;
        return (
          <div className="camera-frame-info">
            <div
              className="camera-frame-meta"
              data-tooltip={metaTooltip}
              data-tooltip-pos="top"
              data-tooltip-align="start"
              title={metaTooltip}
            >
              <span className="camera-frame-stat">
                <ClockIcon size={13} />
                {frame.status === "ready" ? (
                  <time dateTime={frame.metadata.captured_at}>
                    {eventClock(frame.metadata.captured_at, locale)}
                  </time>
                ) : (
                  <span>—</span>
                )}
              </span>
              <span aria-hidden="true">·</span>
              <span className="camera-frame-stat" aria-label={countLabel(objects, "object", locale)}>
                <UserIcon size={13} />
                <span>{objects}</span>
              </span>
              <span aria-hidden="true">·</span>
              <span className="camera-frame-stat" aria-label={countLabel(zones, "zone", locale)}>
                <ZoneIcon size={13} />
                <span>{zones}</span>
              </span>
            </div>
          </div>
        );
      })()}
    </>
  );
}

