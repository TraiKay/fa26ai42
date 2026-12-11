import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";

import { apiClient, type ManagedCamera } from "../api/client";
import { useStickyTrackHighlights } from "../alerts/useStickyTrackHighlights";
import { useAuth } from "../auth/AuthContext";
import { readDisplayPrefs } from "../detection/displayPrefs";
import {
  ArrowLeftIcon,
  ChecklistIcon,
  ChevronLeftIcon,
  ChevronRightIcon,
  MaximizeIcon,
  MinimizeIcon
} from "../components/Icons";
import { LanguageSwitch } from "../i18n/LanguageSwitch";
import { useLocale } from "../i18n/LocaleContext";
import { streamMessages } from "../i18n/streamMessages";
import { recordName } from "./displayIdentity";
import { LatestFrame } from "./LatestFrame";
import { StreamCameraPicker } from "./StreamCameraPicker";
import {
  parseStreamCameraIds,
  parseStreamSlots,
  resolveStreamSlots,
  stepStreamCameraId,
  type StreamSlots,
} from "./streamParams";

const TOOLBAR_IDLE_MS = 3000;

export function StreamWallPage() {
  const { user } = useAuth();
  const { locale } = useLocale();
  const text = streamMessages[locale];
  const [searchParams, setSearchParams] = useSearchParams();
  const navigate = useNavigate();
  const wallRef = useRef<HTMLDivElement>(null);
  const pickerButtonRef = useRef<HTMLButtonElement>(null);
  const sessions = useRef(new Map<string, string>());
  const trackHighlights = useStickyTrackHighlights();

  const [cameras, setCameras] = useState<ManagedCamera[] | null>(null);
  const [loadError, setLoadError] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [idle, setIdle] = useState(false);
  const [pickerOpen, setPickerOpen] = useState(false);
  const [fullscreen, setFullscreen] = useState(() => Boolean(document.fullscreenElement));

  const slots = parseStreamSlots(searchParams.get("slots"));
  const rawCamerasParam = searchParams.get("cameras");
  const explicitIds = rawCamerasParam !== null ? parseStreamCameraIds(rawCamerasParam, slots) : null;

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    void apiClient.listCameras(signal).then((list) => {
      if (signal.aborted) return;
      const active = list
        .filter((camera) => camera.enabled)
        .slice(0, 8)
        .map((camera) => ({
          ...camera,
          name: recordName(camera.name, camera.public_id, "Camera"),
        }));
      setCameras(active);
      setLoadError(false);
    }).catch(() => {
      if (!signal.aborted) setLoadError(true);
    });
    return () => controller.abort();
  }, [attempt]);

  const armIdleTimer = useCallback(() => {
    setIdle(false);
  }, []);

  useEffect(() => {
    let timer = window.setTimeout(() => setIdle(true), TOOLBAR_IDLE_MS);
    function handleActivity() {
      armIdleTimer();
      window.clearTimeout(timer);
      timer = window.setTimeout(() => setIdle(true), TOOLBAR_IDLE_MS);
    }
    window.addEventListener("mousemove", handleActivity);
    window.addEventListener("pointerdown", handleActivity);
    window.addEventListener("keydown", handleActivity);
    return () => {
      window.clearTimeout(timer);
      window.removeEventListener("mousemove", handleActivity);
      window.removeEventListener("pointerdown", handleActivity);
      window.removeEventListener("keydown", handleActivity);
    };
  }, [armIdleTimer]);

  useEffect(() => {
    function handleFullscreenChange() {
      setFullscreen(Boolean(document.fullscreenElement));
    }
    document.addEventListener("fullscreenchange", handleFullscreenChange);
    return () => document.removeEventListener("fullscreenchange", handleFullscreenChange);
  }, []);

  const enabledCameras = cameras ?? [];
  const slotItems = resolveStreamSlots(enabledCameras, slots, explicitIds);
  const selectedIds = slotItems
    .filter((camera): camera is ManagedCamera => camera !== null)
    .map((camera) => camera.public_id);
  const activeSingleCameraId = slots === 1 ? slotItems[0]?.public_id ?? null : null;
  const prevCameraId = slots === 1 ? stepStreamCameraId(enabledCameras, activeSingleCameraId, -1) : null;
  const nextCameraId = slots === 1 ? stepStreamCameraId(enabledCameras, activeSingleCameraId, 1) : null;

  useEffect(() => {
    if (!prevCameraId || !nextCameraId) return undefined;
    const prevId = prevCameraId;
    const nextId = nextCameraId;
    function handleKeyDown(event: KeyboardEvent) {
      if ([event.altKey, event.ctrlKey, event.metaKey, event.shiftKey].some(Boolean)) return;
      if (/^(INPUT|SELECT|TEXTAREA)$/.test(String((event.target as { tagName?: string }).tagName))) return;
      if (event.key === "ArrowLeft") {
        event.preventDefault();
        setSearchParams({ slots: "1", cameras: prevId }, { replace: true });
      } else if (event.key === "ArrowRight") {
        event.preventDefault();
        setSearchParams({ slots: "1", cameras: nextId }, { replace: true });
      }
    }
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [prevCameraId, nextCameraId, setSearchParams]);

  function openCameraEvents(targetCameraId: string) {
    navigate(`/live?${new URLSearchParams({ camera: targetCameraId }).toString()}`);
  }

  function changeSlots(nextSlots: StreamSlots) {
    setPickerOpen(false);
    const next = new URLSearchParams();
    next.set("slots", String(nextSlots));
    if (nextSlots < slots && rawCamerasParam !== null && selectedIds.length > 0) {
      next.set("cameras", selectedIds.slice(0, nextSlots).join(","));
    }
    setSearchParams(next, { replace: true });
  }

  async function toggleFullscreen() {
    try {
      if (document.fullscreenElement) {
        await document.exitFullscreen();
      } else {
        await wallRef.current?.requestFullscreen?.();
      }
    } catch {
      // Browsers may reject fullscreen requests without crashing the stream wall.
    }
  }

  return (
    <main className="stream-wall-page" ref={wallRef}>
      <div className="stream-toolbar" role="toolbar" aria-label={text.toolbarLabel} data-idle={idle ? "true" : "false"}>
        <div className="stream-slot-group" role="group" aria-label={text.slotsLabel}>
          {([1, 4, 8] as const).map((size) => {
            const slotLabel = size === 1 ? text.slot1 : size === 4 ? text.slot4 : text.slot8;
            return (
              <button
                key={size}
                type="button"
                aria-pressed={slots === size}
                aria-label={slotLabel}
                data-tooltip={slotLabel}
                data-tooltip-align={size === 1 ? "start" : undefined}
                onClick={() => changeSlots(size)}
              >
                {size}
              </button>
            );
          })}
        </div>
        {slots === 1 && (
          <div className="stream-nav-group" role="group" aria-label={text.cameraSwitchLabel}>
            <button
              type="button"
              className="icon-only-button"
              aria-label={text.prevCamera}
              data-tooltip={text.prevCamera}
              data-tooltip-align="end"
              disabled={!prevCameraId}
              onClick={() => setSearchParams({ slots: "1", cameras: prevCameraId! }, { replace: true })}
            >
              <ChevronLeftIcon />
            </button>
            <button
              type="button"
              className="icon-only-button"
              aria-label={text.nextCamera}
              data-tooltip={text.nextCamera}
              data-tooltip-align="end"
              disabled={!nextCameraId}
              onClick={() => setSearchParams({ slots: "1", cameras: nextCameraId! }, { replace: true })}
            >
              <ChevronRightIcon />
            </button>
          </div>
        )}
        {slots !== 1 && enabledCameras.length > 0 && (
          <button
            ref={pickerButtonRef}
            type="button"
            className="icon-only-button"
            aria-label={text.selectCameras}
            data-tooltip={text.selectCameras}
            data-tooltip-align="end"
            onClick={() => setPickerOpen(true)}
          >
            <ChecklistIcon />
          </button>
        )}
        <button
          type="button"
          className="icon-only-button"
          aria-label={fullscreen ? text.exitFullscreen : text.enterFullscreen}
          data-tooltip={fullscreen ? text.exitFullscreen : text.enterFullscreen}
          data-tooltip-align="end"
          onClick={() => void toggleFullscreen()}
        >
          {fullscreen ? <MinimizeIcon /> : <MaximizeIcon />}
        </button>
        <LanguageSwitch />
        <button
          type="button"
          className="icon-only-button"
          aria-label={text.closeToLive}
          data-tooltip={text.closeToLive}
          data-tooltip-align="end"
          onClick={() => navigate("/live")}
        >
          <ArrowLeftIcon />
        </button>
      </div>

      {loadError && cameras === null && (
        <div className="stream-status-banner" role="alert">
          <p>{text.loadFailed}</p>
          <button
            type="button"
            className="secondary-button"
            onClick={() => {
              setLoadError(false);
              setAttempt((value) => value + 1);
            }}
          >
            {text.retry}
          </button>
        </div>
      )}

      {!loadError && cameras === null && (
        <div className="stream-status-banner" role="status">
          <p>{text.loading}</p>
        </div>
      )}

      {cameras !== null && (
        <div className="stream-wall-grid" data-slots={slots}>
          {slotItems.map((camera, index) => (
            camera ? (
              <section className="stream-tile" key={`${camera.public_id}-${index}`} aria-label={camera.name}>
                {slots === 1 ? (
                  <button
                    type="button"
                    className="stream-camera-label stream-camera-label-button"
                    aria-label={`${text.openCameraEvents} ${camera.name}`}
                    onClick={() => openCameraEvents(camera.public_id)}
                  >
                    <span className="stream-camera-name">{camera.name}</span>
                    <span aria-hidden="true">↗</span>
                  </button>
                ) : (
                  <>
                    <span className="stream-camera-label">
                      <span className="stream-camera-name">{camera.name}</span>
                      <span aria-hidden="true">↗</span>
                    </span>
                    <button
                      type="button"
                      className="camera-hit-area"
                      aria-label={`${text.openCameraEvents} ${camera.name}`}
                      onClick={() => openCameraEvents(camera.public_id)}
                    />
                  </>
                )}
                <LatestFrame
                  key={camera.public_id}
                  minimal
                  cameraId={camera.public_id}
                  sessions={sessions.current}
                  displayPrefs={readDisplayPrefs(user?.public_id, camera.public_id)}
                  highlights={trackHighlights.getCamera(camera.public_id)}
                  onObserveFrame={trackHighlights.observeFrame}
                />
              </section>
            ) : (
              <div className="stream-tile stream-tile-empty" key={`empty-${index}`} role="img" aria-label={text.emptySlotLabel}>
                <span className="stream-empty-mark" aria-hidden="true">X</span>
              </div>
            )
          ))}
        </div>
      )}

      {pickerOpen && slots !== 1 && (
        <StreamCameraPicker
          cameras={enabledCameras}
          initialSelectedIds={selectedIds}
          maxSelections={slots}
          confirmLabel={text.applySelection}
          onConfirm={(chosenIds) => {
            setPickerOpen(false);
            pickerButtonRef.current?.focus();
            setSearchParams({ slots: String(slots), cameras: chosenIds.join(",") }, { replace: true });
          }}
          onCancel={() => {
            setPickerOpen(false);
            pickerButtonRef.current?.focus();
          }}
        />
      )}
    </main>
  );
}

