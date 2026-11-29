import { useEffect, useRef, useState } from "react";
import { apiClient, type SecurityEvent } from "../api/client";
import { alertMessages } from "../i18n/alertMessages";
import type { Locale } from "../i18n/messages";
import { EvidenceImage } from "./Evidence";

export function GroupThumbnail({eventId,locale="vi"}: {eventId:string;locale?:Locale}) {
  const ref=useRef<HTMLSpanElement>(null);
  const [visible,setVisible]=useState(false);
  const [event,setEvent]=useState<SecurityEvent>();
  useEffect(()=>{
    if(typeof IntersectionObserver === "undefined") {setVisible(true);return;}
    const observer=new IntersectionObserver(entries=>{if(entries.some(entry=>entry.isIntersecting)) {setVisible(true);observer.disconnect();}});
    observer.observe(ref.current!);return ()=>observer.disconnect();
  },[]);
  useEffect(()=>{
    if(!visible) return;
    const controller=new AbortController();
    void apiClient.getEvent(eventId,controller.signal).then(item=>{if(!controller.signal.aborted) setEvent(item);}).catch(()=>{});
    return ()=>controller.abort();
  },[eventId,visible]);
  return <span className="alert-row-visual" ref={ref} aria-hidden="true">
    {event?.event_id === eventId ? <EvidenceImage eventId={eventId} evidence={event.metadata?.attributes?.evidence} cropPath={event.snapshot_path} thumbnail locale={locale}/>
      : <span className="alert-thumb-placeholder">{alertMessages[locale].image}</span>}
  </span>;
}
