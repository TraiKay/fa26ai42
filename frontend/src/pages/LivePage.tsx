import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";

import { apiClient, type ManagedCamera } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import { cameraMessages } from "../i18n/cameraMessages";
import { countLabel, liveMessages } from "../i18n/liveMessages";
import { streamMessages } from "../i18n/streamMessages";
import { useLocale } from "../i18n/LocaleContext";
import { CameraDetectionDialog } from "../detection/CameraDetectionDialog";
import { readDisplayPrefs, writeDisplayPrefs } from "../detection/displayPrefs";
import type { LiveDisplayPrefs } from "../detection/types";
import { CameraManagementDialog, type CameraPanel } from "./CameraManagementDialog";
import { LatestFrame, resolveLivePollMs, type LiveSnapshot } from "./LatestFrame";
import { StreamCameraPicker } from "./StreamCameraPicker";
import { buildStreamUrl, STREAM_WINDOW_NAME } from "./streamParams";
import { CameraActivity } from "./CameraActivity";
import { recordName } from "./displayIdentity";
import { useIndividualAttention } from "../alerts/useIndividualAttention";
import { IndividualAttentionControls } from "../alerts/IndividualAttentionControls";
import {
  CameraIcon,
  EightSlotsIcon,
  FourSlotsIcon,
  LayoutGridIcon,
  OneSlotIcon,
  PlusIcon,
  RefreshIcon,
  SlidersIcon,
  StreamIcon
} from "../components/Icons";

const VIEW_ICONS = {
  full: <LayoutGridIcon size={14} />,
  1: <OneSlotIcon size={14} />,
  4: <FourSlotsIcon size={14} />,
  8: <EightSlotsIcon size={14} />
} as const;
import { attentionConfig } from "../alerts/attentionConfig";
import { useStickyTrackHighlights } from "../alerts/useStickyTrackHighlights";

export { resolveLivePollMs };

const cameraLimit = 8;

export function LivePage() {
  const { user } = useAuth();
  const { locale, text: shellText } = useLocale();
  const text = liveMessages[locale];
  const streamText = streamMessages[locale];
  const trackHighlights = useStickyTrackHighlights();
  const cameraText = cameraMessages[locale];
  const isAdmin = user?.role === "admin";
  const [searchParams, setSearchParams] = useSearchParams();
  const navigate = useNavigate();
  const requestedCamera = searchParams.get("camera");
  const openedFromLink = searchParams.get("manage") === "cameras";
  const sessions = useRef(new Map<string, string>());
  const manageButton = useRef<HTMLButtonElement>(null);
  const addButton = useRef<HTMLButtonElement>(null);
  const streamButton = useRef<HTMLButtonElement>(null);
  const [available, setAvailable] = useState<ManagedCamera[] | null>(null);
  const [loadState, setLoadState] = useState<"loading" | "ready" | "error">("loading");
  const [refreshRequired, setRefreshRequired] = useState(false);
  const [cameraSaved, setCameraSaved] = useState(false);
  const [openPanel, setOpenPanel] = useState<CameraPanel | null>(null);
  const [detectionOpen, setDetectionOpen] = useState(false);
  const [streamPickerOpen, setStreamPickerOpen] = useState(false);
  const [roiRefreshTick, setRoiRefreshTick] = useState(0);
  const [prefsByCamera, setPrefsByCamera] = useState<Record<string, LiveDisplayPrefs>>({});
  const detectionButton = useRef<HTMLButtonElement>(null);
  const liveSnapshots = useRef(new Map<string, LiveSnapshot>());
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
    if (requested) setRoiRefreshTick((value) => value + 1);
  }, [requestedCamera]);

  const displayPrefsFor = (id: string) => prefsByCamera[id] ?? readDisplayPrefs(user?.public_id, id);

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

  function handleOpenStream() {
    if (layout === 1) {
      window.open(buildStreamUrl(1, [cameraId]), STREAM_WINDOW_NAME);
      return;
    }
    if (layout === 4) {
      setStreamPickerOpen(true);
      return;
    }
    window.open(buildStreamUrl(8), STREAM_WINDOW_NAME);
  }

  return (
    <section className={`page-section live-page ${layout === "full" ? "wall-mode" : ""}`}>
      <div className="live-page-heading">
        <h1>{shellText.live}</h1>
        {isAdmin && <div className="event-actions">
          <button
            ref={manageButton}
            type="button"
            className="secondary-button icon-label-button"
            aria-label={cameraText.manage}
            data-tooltip={cameraText.manage}
            data-tooltip-align="end"
            onClick={() => setOpenPanel("manage")}
          >
            <CameraIcon />
            <span>{locale === "vi" ? "Quản lý" : "Manage"}</span>
          </button>
          <button
            ref={addButton}
            type="button"
            className="primary-button icon-label-button"
            aria-label={`+ ${cameraText.add}`}
            data-tooltip={cameraText.add}
            data-tooltip-align="end"
            disabled={loadState !== "ready" || refreshRequired}
            onClick={() => setOpenPanel("create")}
          >
            <PlusIcon />
            <span>Camera</span>
          </button>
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
      {available !== null && (
        <div className="live-camera-controls">
          {cameras.length > 0 && (
            <>
              <div className="view-switch" role="group" aria-label={text.layout}>
                {(["full", 1, 4, 8] as const).map((size) => {
                  const fullLabel = size === "full" ? text.all : countLabel(size, "camera", locale);
                  const shortLabel = size === "full" ? (locale === "vi" ? "Toàn bộ" : "Full") : String(size);
                  return (
                    <button
                      type="button"
                      key={size}
                      className="icon-label-button"
                      aria-pressed={layout === size}
                      aria-label={fullLabel}
                      data-tooltip={fullLabel}
                      data-tooltip-align={size === "full" ? "start" : undefined}
                      onClick={() => { setLayout(size); setGroup(0); setStreamPickerOpen(false); }}
                    >
                      {VIEW_ICONS[size]}
                      <span>{shortLabel}</span>
                    </button>
                  );
                })}
              </div>
              {layout === 1 && (
                <>
                  <label>
                    {text.camera}
                    <select value={cameraId} onChange={(event) => { setCameraId(event.target.value); setDetectionOpen(false); }}>
                      {cameras.map((camera) => (
                        <option key={camera.public_id} value={camera.public_id}>{camera.name}</option>
                      ))}
                    </select>
                  </label>
                  <button
                    ref={detectionButton}
                    type="button"
                    className="secondary-button icon-only-button"
                    aria-label={text.cameraConfig}
                    data-tooltip={text.cameraConfig}
                    disabled={!cameraId}
                    onClick={() => setDetectionOpen(true)}
                  >
                    <SlidersIcon />
                  </button>
                </>
              )}
              {layout === 4 && cameras.length > 4 && (
                <label>{text.cameraGroup}
                  <select value={group} onChange={(event) => setGroup(Number(event.target.value))}>
                    <option value={0}>{text.camera} 1–4</option>
                    <option value={1}>{text.camera} 5–{cameras.length}</option>
                  </select>
                </label>
              )}
            </>
          )}
          <button
            ref={streamButton}
            type="button"
            className="secondary-button stream-launch-button icon-label-button"
            aria-label={streamText.streamButton}
            data-tooltip={locale === "vi" ? "Mở tường giám sát toàn màn hình" : "Open fullscreen Stream wall"}
            disabled={cameras.length === 0}
            onClick={handleOpenStream}
          >
            <StreamIcon />
            <span>{streamText.streamButton}</span>
          </button>
          {cameras.length > 0 && (
            <>
              <button
                type="button"
                className="secondary-button icon-only-button"
                aria-label={text.refreshFrame}
                data-tooltip={text.refreshFrame}
                onClick={() => setRevision((value) => value + 1)}
              >
                <RefreshIcon />
              </button>
              <IndividualAttentionControls attention={{ ...attention, notice: visibleNotice }} locale={locale}
                onOpen={signal=>{setCameraId(signal.item.camera_id);setLayout(1);}}/>
            </>
          )}
        </div>
      )}
      {cameras.length > 0 && (
        <>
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
                  displayPrefs={displayPrefsFor(camera.public_id)}
                  roiRefreshTick={roiRefreshTick}
                  onSnapshot={(snap) => liveSnapshots.current.set(camera.public_id, snap)}
                  highlights={trackHighlights.getCamera(camera.public_id)}
                  onObserveFrame={trackHighlights.observeFrame} />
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
      {(() => {
        const activeCamera = cameras.find((camera) => camera.public_id === cameraId);
        return activeCamera && (
          <CameraDetectionDialog
            open={detectionOpen && layout === 1}
            cameraId={cameraId}
            cameraName={activeCamera.name}
          userRole={isAdmin ? "admin" : "user"}
          liveFrame={liveSnapshots.current.get(cameraId)}
          displayPrefs={displayPrefsFor(cameraId)}
          triggerElement={detectionButton.current}
          onDisplayPrefsCommit={(next) => {
            const stored = writeDisplayPrefs(user?.public_id, cameraId, next);
            setPrefsByCamera((prev) => ({ ...prev, [cameraId]: stored }));
          }}
          onSaved={() => setRoiRefreshTick((value) => value + 1)}
          onNavigateToRois={(targetUrl) => {
            setDetectionOpen(false);
            navigate(targetUrl);
          }}
          onClose={() => setDetectionOpen(false)}
          />
        );
      })()}
      {streamPickerOpen && (
        <StreamCameraPicker
          cameras={cameras}
          initialSelectedIds={cameras.slice(group * 4, (group + 1) * 4).map((camera) => camera.public_id)}
          maxSelections={4}
          confirmLabel={streamText.openStream}
          onConfirm={(chosenIds) => {
            setStreamPickerOpen(false);
            streamButton.current?.focus();
            window.open(buildStreamUrl(4, chosenIds), STREAM_WINDOW_NAME);
          }}
          onCancel={() => {
            setStreamPickerOpen(false);
            streamButton.current?.focus();
          }}
        />
      )}
    </section>
  );
}
