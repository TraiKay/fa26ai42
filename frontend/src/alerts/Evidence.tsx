import { useEffect, useState } from "react";
import { ApiError, apiClient, type SecurityEvent } from "../api/client";
import { alertMessages } from "../i18n/alertMessages";
import { eventMessages } from "../i18n/eventMessages";
import type { Locale } from "../i18n/messages";
import { objectLabel } from "../pages/displayIdentity";
import type { CaptureEvidence } from "./types";

export function EvidenceImage({eventId,evidence,cropPath,thumbnail=false,label,locale="vi"}: {
  eventId:string;evidence?:CaptureEvidence|null;cropPath?:string|null;thumbnail?:boolean;label?:string;locale?:Locale;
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
        <rect x={bbox.x1} y={bbox.y1} width={bbox.x2-bbox.x1} height={bbox.y2-bbox.y1} fill="none" stroke="#E24B4A" strokeWidth="2" vectorEffect="non-scaling-stroke"/>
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
    label={objectLabel(event.metadata?.attributes?.semantic_class || event.object_class,event.canonical_track_id,locale)} locale={locale}/>;
}

export function EvidenceClip({event,locale="vi"}: {event:SecurityEvent;locale?:Locale}) {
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
    {url && <video controls preload="metadata" src={url} aria-label={text.clipVideo} onError={()=>setDecodeFailed(true)}/>}
    <p role="status" aria-live="polite">{decodeFailed ? text.clipDecode : !url && text[status]}</p>
    {url && <a href={url} download={`event-${event.event_id}.mp4`}>{text.clipDownload}</a>}
    {!url && <button type="button" className="secondary-button" onClick={()=>setAttempt(value=>value+1)}>{text.clipRetry}</button>}
    <p className="muted">{text.clipHelp}</p>
  </section>;
}
