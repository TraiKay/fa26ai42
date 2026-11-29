import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";

import { apiClient, type ManagedRoi, type ManagedCamera, type LiveFrameMetadata } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import { cameraMessages } from "../i18n/cameraMessages";
import { countLabel, liveMessages } from "../i18n/liveMessages";
import { useLocale } from "../i18n/LocaleContext";
import { CameraManagementDialog, type CameraPanel } from "./CameraManagementDialog";
import { LiveOverlay } from "./LiveOverlay";
import { CameraActivity } from "./CameraActivity";
import { eventTime, recordName } from "./displayIdentity";
import { useIndividualAttention } from "../alerts/useIndividualAttention";
import { IndividualAttentionControls } from "../alerts/IndividualAttentionControls";
import { attentionConfig } from "../alerts/attentionConfig";
import { behaviorLabel, enableBehaviors } from "../behaviors/types";
import { useConfirmedIntrusions } from "../alerts/useConfirmedIntrusions";
import { intrusionTrialCameraId } from "../alerts/intrusionTrial";

export function resolveLivePollMs(value: string | undefined): number {
  const milliseconds = Number(value);
  return Number.isFinite(milliseconds) && milliseconds >= 50 ? Math.min(milliseconds, 2147483647) : 50;
}

const pollMs = resolveLivePollMs(import.meta.env.VITE_LIVE_FRAME_POLL_MS);
const cameraLimit = 8;
const emptyIntrusions: ReadonlySet<string> = new Set();

type FrameState =
  | { status: "loading" | "empty" | "error" }
  | { status: "ready"; url: string; metadata: LiveFrameMetadata };

type IntrusionState = ReturnType<typeof useConfirmedIntrusions>;
function LatestFrame({ cameraId, sessions, intrusions }: {
  cameraId: string; sessions: Map<string, string>; intrusions?: IntrusionState;
}) {
  const { locale } = useLocale();
  const text = liveMessages[locale];
  const [frame, setFrame] = useState<FrameState>({ status: "loading" });
  const [stale, setStale] = useState(false);
  const [rois, setRois] = useState<ManagedRoi[]>([]);
  const [roiFailed, setRoiFailed] = useState(false);
  const [newSession, setNewSession] = useState(false);
  const observeFrame = intrusions?.observeFrame;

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
  }, [cameraId]);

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
        observeFrame?.(metadata);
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
  }, [cameraId, sessions, observeFrame]);

  const message = stale ? text.stale : text[frame.status];
  const objects = frame.status === "ready" ? frame.metadata.objects.length : null;
  const zones = rois.filter((roi) => roi.enabled).length;

  return (
    <>
      <div className="camera-video-viewport">
        <div className="live-camera-stage">
          {frame.status === "ready" && <>
            <img className="latest-camera-frame" src={frame.url} alt={text.frameAlt}
              width={frame.metadata.source.width} height={frame.metadata.source.height} />
            <LiveOverlay metadata={frame.metadata} rois={rois} locale={locale}
              confirmedIntrusions={intrusions
                ? intrusions.sessionId === frame.metadata.camera_session_id ? intrusions.confirmedTrackIds : emptyIntrusions
                : undefined} />
          </>}
        </div>
        {!stale && frame.status === "ready" && Boolean(frame.metadata.behaviors?.length) && <div className="live-behavior-links">
          {frame.metadata.behaviors?.map(item => <Link key={item.occurrence_id}
            to={`/events?view=behaviors&occurrence=${item.occurrence_id}`}>{behaviorLabel(item,locale)}</Link>)}
        </div>}
        <div className="camera-status-overlay" aria-live="polite" aria-atomic="true">
          {message && <p role={frame.status === "error" ? "alert" : "status"} aria-live="polite">{message}</p>}
          {roiFailed && <p role="status">{text.roiError}</p>}
          {newSession && <p role="status">{text.newSession}</p>}
        </div>
      </div>
      <div className="camera-frame-info">
        <p className="frame-time">{text.frameTime} {frame.status === "ready" ?
          <time dateTime={frame.metadata.captured_at}>
            {eventTime(frame.metadata.captured_at, locale)}
          </time> : "—"}</p>
        <p className="frame-time">{countLabel(objects, "object", locale)} · {countLabel(zones, "zone", locale)}</p>
      </div>
    </>
  );
}

export function LivePage() {
  const { user } = useAuth();
  const { locale, text: shellText } = useLocale();
  const text = liveMessages[locale];
  const intrusions = useConfirmedIntrusions(intrusionTrialCameraId);
  const cameraText = cameraMessages[locale];
  const isAdmin = user?.role === "admin";
  const [searchParams, setSearchParams] = useSearchParams();
  const requestedCamera = searchParams.get("camera");
  const openedFromLink = searchParams.get("manage") === "cameras";
  const sessions = useRef(new Map<string, string>());
  const manageButton = useRef<HTMLButtonElement>(null);
  const addButton = useRef<HTMLButtonElement>(null);
  const [available, setAvailable] = useState<ManagedCamera[] | null>(null);
  const [loadState, setLoadState] = useState<"loading" | "ready" | "error">("loading");
  const [refreshRequired, setRefreshRequired] = useState(false);
  const [cameraSaved, setCameraSaved] = useState(false);
  const [openPanel, setOpenPanel] = useState<CameraPanel | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [cameraId, setCameraId] = useState("");
  const [chosenLayout, setLayout] = useState<1 | 4 | 8 | "full" | null>(null);
  const [group, setGroup] = useState(0);
  const [revision, setRevision] = useState(0);
  const enabled = available?.filter((camera) => camera.enabled) ?? [];
  const cameras = enabled.slice(0, cameraLimit).map((camera) => ({
    ...camera, name: recordName(camera.name, camera.public_id, "Camera")
  }));
  const waiting = enabled.length - cameras.length;
  const layout = chosenLayout ?? "full";
  const panel = openPanel ?? (openedFromLink ? "manage" : null);
  const cameraIds = cameras.map((camera) => camera.public_id);
  const activeIds = new Set(cameraIds);
  const attention = useIndividualAttention(cameraIds);
  const visibleNotice = attention.notice && activeIds.has(attention.notice.item.camera_id) ? attention.notice : undefined;

  const applyList = useCallback((list: ManagedCamera[]) => {
    const active = list.filter((camera) => camera.enabled).slice(0, cameraLimit);
    const requested = active.find((camera) => camera.public_id === requestedCamera);
    setAvailable(list);
    setCameraId((current) => active.some((camera) => camera.public_id === current)
      ? current : requested?.public_id ?? active[0]?.public_id ?? "");
    if (active.length > 0) setLayout((current) => current ?? (requested || active.length < 4 ? 1 : "full"));
    if (active.length <= 4) setGroup(0);
  }, [requestedCamera]);

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    void apiClient.listCameras(signal).then((list) => {
      if (signal.aborted) return;
      applyList(list);
      setRefreshRequired(false);
      setLoadState("ready");
    }).catch(() => {
      if (!signal.aborted) setLoadState("error");
    });
    return () => controller.abort();
  }, [applyList, attempt]);

  function reload() {
    setLoadState("loading");
    setCameraSaved(false);
    setAttempt((value) => value + 1);
  }

  function closePanel() {
    (openPanel === "create" && !refreshRequired ? addButton : manageButton).current!.focus();
    setOpenPanel(null);
    if (openedFromLink) {
      const next = new URLSearchParams(searchParams);
      next.delete("manage");
      setSearchParams(next, { replace: true });
    }
  }

  function updateCamera(saved: ManagedCamera) {
    const list = available!;
    const exists = list.some((camera) => camera.public_id === saved.public_id);
    applyList(exists ? list.map((camera) => camera.public_id === saved.public_id ? saved : camera) : [...list, saved]);
    setCameraSaved(true);
  }

  return (
    <section className={`page-section live-page ${layout === "full" ? "wall-mode" : ""}`}>
      <p className="eyebrow">{text.dashboard}</p>
      <div className="live-page-heading">
        <h1>{shellText.live}</h1>
        {isAdmin && <div className="event-actions">
          <button ref={manageButton} type="button" className="secondary-button" onClick={() => setOpenPanel("manage")}>{cameraText.manage}</button>
          <button ref={addButton} type="button" className="primary-button" disabled={loadState !== "ready" || refreshRequired}
            onClick={() => setOpenPanel("create")}>+ {cameraText.add}</button>
        </div>}
      </div>
      {cameraSaved && <p role="status">{cameraText.saved}</p>}
      {loadState === "error" && (
        <>
          <p role="alert">{cameraText.loadFailed}</p>
          <button type="button" className="secondary-button" onClick={reload}>{text.retry}</button>
        </>
      )}
      {available === null && loadState === "loading" && <p role="status">{cameraText.loading}</p>}
      {available !== null && cameras.length === 0 && (
        <p role="status">{text.emptyCameras}</p>
      )}
      {cameras.length > 0 && (
        <>
          <div className="live-camera-controls">
            <div className="view-switch" role="group" aria-label={text.layout}>
              {(["full", 1, 4, 8] as const).map((size) => (
                <button type="button" key={size} aria-pressed={layout === size}
                  onClick={() => { setLayout(size); setGroup(0); }}>{size === "full" ? text.all : countLabel(size, "camera", locale)}</button>
              ))}
            </div>
            {layout === 1 && <label>
              {text.camera}
              <select value={cameraId} onChange={(event) => setCameraId(event.target.value)}>
                {cameras.map((camera) => (
                  <option key={camera.public_id} value={camera.public_id}>{camera.name}</option>
                ))}
              </select>
            </label>}
            {layout === 4 && cameras.length > 4 && (
              <label>{text.cameraGroup}
                <select value={group} onChange={(event) => setGroup(Number(event.target.value))}>
                  <option value={0}>{text.camera} 1–4</option>
                  <option value={1}>{text.camera} 5–{cameras.length}</option>
                </select>
              </label>
            )}
            <button type="button" className="secondary-button" onClick={() => setRevision((value) => value + 1)}>
              {text.refreshFrame}
            </button>
            <IndividualAttentionControls attention={{ ...attention, notice: visibleNotice }} locale={locale}
              onOpen={signal=>{setCameraId(signal.item.camera_id);setLayout(1);}}/>
          </div>
          {waiting > 0 && <p role="status">{countLabel(waiting, "camera", locale)} {text.waiting} {countLabel(cameraLimit, "camera", locale)}.</p>}
          <div className={`camera-inspector ${layout === 1 ? "detail-mode" : ""}`}>
          <div className={`camera-wall ${layout === 1 ? "single" : layout === 8 || layout === "full" ? "wide" : ""}`}>
            {(layout === 1 ? cameras.filter((camera) => camera.public_id === cameraId)
              : layout === "full" ? cameras : cameras.slice(group * layout, (group + 1) * layout)).map((camera) => (
              <section className="camera-tile" key={camera.public_id} aria-label={camera.name}>
                {attention.pulses[camera.public_id] && <span className="camera-attention-ring" aria-hidden="true"
                  data-risk={attention.pulses[camera.public_id].item.risk_level}
                  key={attention.pulses[camera.public_id].item.subject_id} style={{animationDuration:`${attentionConfig.flashMs}ms`}}/>}
                <h2><button className="camera-open" type="button" aria-label={`${text.openDetails} ${camera.name}`}
                  onClick={() => { setCameraId(camera.public_id); setLayout(1); }}>{camera.name}<span aria-hidden="true">↗</span></button></h2>
                {layout !== 1 && <button className="camera-hit-area" type="button"
                  aria-label={`${text.viewCamera} ${camera.name}`} onClick={() => { setCameraId(camera.public_id); setLayout(1); }} />}
                <LatestFrame key={revision} cameraId={camera.public_id} sessions={sessions.current}
                  intrusions={camera.public_id === intrusionTrialCameraId ? intrusions : undefined} />
              </section>
            ))}
          </div>
          {layout === 1 && <CameraActivity key={cameraId} cameraId={cameraId}
            cameraName={cameras.find(camera=>camera.public_id === cameraId)?.name} locale={locale} />}
          </div>
        </>
      )}
      {isAdmin && panel && (
        <CameraManagementDialog initialPanel={panel} cameras={available}
          activeIds={activeIds} loadState={loadState} refreshRequired={refreshRequired}
          onReload={reload} onRequireRefresh={() => { setCameraSaved(false); setRefreshRequired(true); }}
          onSaved={updateCamera} onRemoved={(id) => {
            sessions.current.delete(id);
            applyList(available!.filter((camera) => camera.public_id !== id));
            setCameraSaved(true);
          }} onClose={closePanel} />
      )}
    </section>
  );
}
