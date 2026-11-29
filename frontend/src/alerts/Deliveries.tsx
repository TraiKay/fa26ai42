import { useEffect, useState } from "react";
import { apiClient } from "../api/client";
import { deliveryLabels, eventMessages } from "../i18n/eventMessages";
import { countLabel } from "../i18n/liveMessages";
import type { Locale } from "../i18n/messages";
import { eventTime } from "../pages/displayIdentity";
import type { EventDelivery } from "./types";

export function Deliveries({eventId,locale="vi"}: {eventId:string;locale?:Locale}) {
  const text = eventMessages[locale];
  const [rows,setRows]=useState<EventDelivery[]>([]);
  const [cursor,setCursor]=useState<string|null>(null);
  const [next,setNext]=useState<string|null>(null);
  const [attempt,setAttempt]=useState(0);
  const [state,setState]=useState("loading");
  useEffect(()=>{
    const controller=new AbortController();setState("loading");
    void apiClient.listEventDeliveries(eventId,cursor,controller.signal).then(result=>{
      if(controller.signal.aborted) return;
      setRows(previous=>cursor ? [...new Map([...previous,...result.items].map(row=>[row.delivery_ref,row])).values()] : result.items);
      setNext(result.next_cursor);setState("ready");
    }).catch(()=>{if(!controller.signal.aborted) setState("error");});
    return ()=>controller.abort();
  },[eventId,cursor,attempt]);
  return <section className="alert-deliveries" aria-label={text.deliveries}>
    <div className="alert-subheading"><h3>{text.deliveryHistory}</h3><button type="button" className="secondary-button" onClick={()=>{setCursor(null);setAttempt(value=>value+1);}}>{text.latestDeliveries}</button></div>
    {state === "loading" && <p role="status">{text.deliveryLoading}</p>}
    {state === "error" && <p role="alert">{text.deliveryError}</p>}
    {state === "ready" && rows.length === 0 && <p>{text.deliveryEmpty}</p>}
    <ul>{rows.map(row=><li key={row.delivery_ref}><strong>{row.channel_name}</strong>
      <span>{deliveryLabels[locale][row.status]} · {countLabel(row.attempt_count,"attempt",locale)}</span>
      <time dateTime={row.created_at}>{eventTime(row.created_at,locale)}</time>{row.last_error_code && <code>{row.last_error_code}</code>}</li>)}</ul>
    {next && <button type="button" disabled={state === "loading"} onClick={()=>setCursor(next)}>{text.moreDeliveries}</button>}
  </section>;
}
