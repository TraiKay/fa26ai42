import { useEffect, useRef, useState } from "react";
import { ApiError, apiClient, type ManagedRoi, type SecurityEvent } from "../api/client";
import { DownloadIcon } from "../components/Icons";
import { alertMessages } from "../i18n/alertMessages";
import { eventMessages } from "../i18n/eventMessages";
import type { Locale } from "../i18n/messages";
import { objectLabel } from "../pages/displayIdentity";
import {
  ALERT_KIND_HIGHLIGHT_LEVEL,
  ROI_RULE_COLORS,
  TRACK_HIGHLIGHT_COLORS,
  type TrackHighlightLevel,
} from "../theme/detectionColors";
import type { CaptureEvidence } from "./types";

export function VideoRoiPlayer({
  src,
  ariaLabel,
  rois = [],
  highlightRoiId,
  locale = "vi",
  onError,
}: {
  src: string;
  ariaLabel: string;
  rois?: ManagedRoi[];
  highlightRoiId?: string | null;
  locale?: Locale;
  onError: () => void;
}) {
  const [showRois, setShowRois] = useState(true);
  const [dims, setDims] = useState<{ w: number; h: number }>({ w: 640, h: 360 });
  const activeRois = rois.filter(
    (roi) => roi.enabled && Array.isArray(roi.polygon) && roi.polygon.length >= 3,
  );
  const overlayLabel = locale === "vi" ? "Hiện khung ROI" : "Show ROI overlay";

  return (
    <div className="alert-clip-player">
      {activeRois.length > 0 && (
        <label className="alert-clip-roi-toggle">
          <input
            type="checkbox"
            checked={showRois}
            onChange={(event) => setShowRois(event.target.checked)}
          />
          <span>{overlayLabel}</span>
        </label>
      )}
      <div className="alert-clip-stage">
        <video
          controls
          preload="metadata"
          src={src}
          aria-label={ariaLabel}
          onLoadedMetadata={(event) => {
            const { videoWidth, videoHeight } = event.currentTarget;
            if (videoWidth > 0 && videoHeight > 0) {
              setDims({ w: videoWidth, h: videoHeight });
            }
          }}
          onError={onError}
        />
        {showRois && activeRois.length > 0 && (
          <svg
            className="alert-clip-roi-svg"
            viewBox={`0 0 ${dims.w} ${dims.h}`}
            preserveAspectRatio="xMidYMid meet"
            aria-label={locale === "vi" ? "Khung ROI trên video" : "ROI overlay on video"}
          >
            {activeRois.map((roi) => {
              const { mode, width, height } = roi.coordinate_space;
              const sx = mode === "normalized" ? dims.w : dims.w / width;
              const sy = mode === "normalized" ? dims.h : dims.h / height;
              const points = roi.polygon
                .map(([x, y]) => `${(x * sx).toFixed(1)},${(y * sy).toFixed(1)}`)
                .join(" ");
              const color = ROI_RULE_COLORS[roi.rule_type] ?? TRACK_HIGHLIGHT_COLORS.warning;
              const highlighted = roi.public_id === highlightRoiId;
              return (
                <polygon
                  key={roi.public_id}
                  points={points}
                  fill={color}
                  fillOpacity={highlighted ? 0.18 : 0.08}
                  stroke={color}
                  strokeWidth={highlighted ? 2.5 : 1.75}
                  vectorEffect="non-scaling-stroke"
                />
              );
            })}
          </svg>
        )}
      </div>
    </div>
  );
}

export function RoiClipExportButton({
  subjectType,
  subjectId,
  downloadName,
  locale = "vi",
}: {
  subjectType: "security_event" | "behavior_occurrence";
  subjectId: string;
  downloadName: string;
  locale?: Locale;
}) {
  const text = eventMessages[locale];
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(false);
  const controllerRef = useRef<AbortController | null>(null);

  useEffect(() => () => controllerRef.current?.abort(), []);

  function handleExport() {
    const controller = new AbortController();
    controllerRef.current = controller;
    setBusy(true);
    setError(false);
    const request =
      subjectType === "security_event"
        ? apiClient.getEventClip(subjectId, controller.signal, "roi")
        : apiClient.getBehaviorMedia(subjectId, "clip", controller.signal, "roi");
    void request
      .then((blob) => {
        if (!controller.signal.aborted) {
          const objectUrl = URL.createObjectURL(blob);
          const link = document.createElement("a");
          link.href = objectUrl;
          link.download = downloadName;
          document.body.appendChild(link);
          link.click();
          link.remove();
          window.setTimeout(() => URL.revokeObjectURL(objectUrl), 1000);
        }
      })
      .catch(() => {
        if (!controller.signal.aborted) setError(true);
      })
      .finally(() => {
        if (!controller.signal.aborted) setBusy(false);
      });
  }

  return (
    <span className="alert-clip-roi-export">
      <button
        type="button"
        className="secondary-button icon-label-button"
        disabled={busy}
        onClick={() => void handleExport()}
      >
        <DownloadIcon size={14} />
        <span>{busy ? text.clipExportingRoi : text.clipDownloadRoi}</span>
      </button>
      {error && (
        <span role="alert" className="alert-clip-export-error">
          {text.clipExportFailed}
        </span>
      )}
    </span>
  );
}

export function EvidenceImage({eventId,evidence,cropPath,thumbnail=false,label,highlightLevel="violation",locale="vi"}: {
  eventId:string;evidence?:CaptureEvidence|null;cropPath?:string|null;thumbnail?:boolean;label?:string;
  highlightLevel?:TrackHighlightLevel;locale?:Locale;
}) {
  const text = alertMessages[locale];
  const evidenceText = eventMessages[locale];
  const [result,setResult]=useState<{id:string;url:string}>();
  const [failed,setFailed]=useState(false);
  const [attempt,setAttempt]=useState(0);
  const full=Boolean(evidence);
  const path=evidence?.full_snapshot_path || cropPath;
  useEffect(()=>{
    if (!path) return;
    const controller=new AbortController();let url:string|undefined;
    setFailed(false);setResult(undefined);
    void (full ? apiClient.getEventFullSnapshot(eventId,controller.signal) : apiClient.getEventSnapshot(eventId,controller.signal))
      .then(blob=>{if (!controller.signal.aborted) {url=URL.createObjectURL(blob);setResult({id:eventId,url});}})
      .catch(()=>{if (!controller.signal.aborted) setFailed(true);});
    return ()=>{controller.abort();if(url) URL.revokeObjectURL(url);};
  },[eventId,path,full,attempt]);
  const bbox=evidence?.bbox_at_capture;
  return <div className={`alert-evidence ${thumbnail ? "is-thumbnail" : ""}`}
    style={!thumbnail && evidence ? {aspectRatio:`${evidence.source_width}/${evidence.source_height}`} : undefined}>
    {result?.id === eventId && !failed ? <>
      <img src={result.url} alt={thumbnail ? "" : full ? evidenceText.fullFrame : evidenceText.crop} onError={()=>setFailed(true)}/>
      {evidence && bbox && <svg viewBox={`0 0 ${evidence.source_width} ${evidence.source_height}`} preserveAspectRatio="xMidYMid meet" aria-label={evidenceText.captureBox}>
        <rect x={bbox.x1} y={bbox.y1} width={bbox.x2-bbox.x1} height={bbox.y2-bbox.y1} fill="none" stroke={TRACK_HIGHLIGHT_COLORS[highlightLevel]} strokeWidth="2" vectorEffect="non-scaling-stroke"/>
      </svg>}
      {!thumbnail && label && <span className="alert-evidence-label">{label}</span>}
    </> : <span className="alert-evidence-empty" role={thumbnail ? undefined : "status"}>
      {!path ? text.imageMissing : failed ? text.imageFailed : text.imageLoading}
      {!thumbnail && failed && <button type="button" onClick={()=>setAttempt(value=>value+1)}>{evidenceText.retryImage}</button>}
    </span>}
    {!thumbnail && path && !full && <span className="alert-evidence-caption">{evidenceText.cropCaption}</span>}
  </div>;
}

export function EventEvidence({event,locale="vi"}: {event:SecurityEvent;locale?:Locale}) {
  return <EvidenceImage eventId={event.event_id} evidence={event.metadata?.attributes?.evidence} cropPath={event.snapshot_path}
    highlightLevel={ALERT_KIND_HIGHLIGHT_LEVEL[event.event_type]}
    label={objectLabel(event.metadata?.attributes?.semantic_class || event.object_class,event.canonical_track_id,locale)} locale={locale}/>;
}

export function EvidenceClip({event,rois=[],locale="vi"}: {event:SecurityEvent;rois?:ManagedRoi[];locale?:Locale}) {
  const text = eventMessages[locale];
  const [url,setUrl]=useState<string>();
  const [status,setStatus]=useState<"clipLoading"|"clipWaiting"|"clipError">("clipLoading");
  const [attempt,setAttempt]=useState(0);
  const [decodeFailed,setDecodeFailed]=useState(false);
  useEffect(()=>{
    const controller=new AbortController();let objectUrl:string|undefined;let timer:number;let retries=0;
    setUrl(undefined);setDecodeFailed(false);setStatus("clipLoading");
    async function load() {
      try {
        const blob=await apiClient.getEventClip(event.event_id,controller.signal);
        if (!controller.signal.aborted) {objectUrl=URL.createObjectURL(blob);setUrl(objectUrl);}
      } catch(error) {
        if (controller.signal.aborted) return;
        const waiting=error instanceof ApiError && error.status === 404;
        setStatus(waiting ? "clipWaiting" : "clipError");
        timer=window.setTimeout(load,Math.min(3000*2**retries++,30000));
      }
    }
    void load();
    return ()=>{controller.abort();window.clearTimeout(timer);if(objectUrl) URL.revokeObjectURL(objectUrl);};
  },[event.event_id,event.clip_path,attempt]);
  return <section className="alert-clip" aria-label={text.clip}>
    <h3>{text.clip}</h3>
    {url && <VideoRoiPlayer src={url} ariaLabel={text.clipVideo} rois={rois} highlightRoiId={event.roi_id} locale={locale} onError={()=>setDecodeFailed(true)} />}
    <p role="status" aria-live="polite">{decodeFailed ? text.clipDecode : !url && text[status]}</p>
    {url && <div className="alert-clip-downloads">
      <a className="secondary-button icon-label-button" href={url} download={`event-${event.event_id}.mp4`}><DownloadIcon size={14} /><span>{text.clipDownload}</span></a>
      <RoiClipExportButton subjectType="security_event" subjectId={event.event_id} downloadName={`event-${event.event_id}-roi.mp4`} locale={locale} />
    </div>}
    {!url && <button type="button" className="secondary-button" onClick={()=>setAttempt(value=>value+1)}>{text.clipRetry}</button>}
    <p className="muted">{text.clipHelp}</p>
  </section>;
}
