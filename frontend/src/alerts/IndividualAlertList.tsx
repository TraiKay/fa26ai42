import { useId, useLayoutEffect, useRef, type KeyboardEvent } from "react";
import { eventTime, objectLabel, recordName, trackId } from "../pages/displayIdentity";
import { alertEventLabels, alertMessages, alertRiskLabels } from "../i18n/alertMessages";
import { eventHandlingLabels } from "../i18n/eventMessages";
import { behaviorNames } from "../behaviors/types";
import type { Locale } from "../i18n/messages";
import type { AlertChip, GroupAction } from "./types";
import { alertKey, type AlertItem } from "./individualTypes";
import type { useAlerts } from "./useAlerts";
import { GroupThumbnail } from "./GroupThumbnail";
import "./individualAlerts.css";

export { alertKey as individualAlertKey } from "./individualTypes";
export function individualAlertHref(item: Pick<AlertItem,"subject_type"|"subject_id">) {
  return item.subject_type === "security_event" ? `/events?event=${encodeURIComponent(item.subject_id)}`
    : `/events?view=behaviors&occurrence=${encodeURIComponent(item.subject_id)}`;
}
export function individualKindLabel(item: Pick<AlertItem,"kind">,locale:Locale="vi") {
  return item.kind === "intrusion" || item.kind === "restricted" || item.kind === "loitering"
    ? alertEventLabels[locale][item.kind] : behaviorNames[locale][item.kind];
}
export function itemObjectLabel(item: Pick<AlertItem,"subject_type"|"object_class"|"canonical_track_id"|"person_track_ids"|"vehicle_track_id"|"kind">,locale:Locale="vi") {
  if(item.subject_type === "security_event") return objectLabel(item.object_class ?? "",item.canonical_track_id ?? "",locale);
  const members=item.person_track_ids.map(id=>`ID ${trackId(id)}`).join(", ");
  const people=locale === "vi" ? "Người" : "People";
  return `${item.kind === "gathering" ? `${item.person_track_ids.length} ${locale === "vi" ? "người" : "people"}` : people} · ${members}${item.vehicle_track_id ? ` · ${objectLabel("moto",item.vehicle_track_id,locale)}` : ""}`;
}

function useContinuity(items:AlertItem[]|undefined,scope:string) {
  const ref=useRef<HTMLUListElement>(null);
  const previousScope=useRef(scope);
  const anchor=useRef<{positions:{key:string;offset:number}[];focused:boolean}>({positions:[],focused:false});
  const capture=()=>{
    const root=ref.current!;
    const bounds=root.getBoundingClientRect();
    const positions=Array.from(root.querySelectorAll<HTMLElement>("[data-alert-key]")).flatMap(row=>{
      const rect=row.getBoundingClientRect();
      return rect.bottom>bounds.top&&rect.top<bounds.bottom ? [{key:row.dataset.alertKey!,offset:rect.top-bounds.top}] : [];
    });
    const focused=document.activeElement?.closest<HTMLElement>("[data-alert-key]")?.dataset.alertKey;
    const index=positions.findIndex(value=>value.key===focused);
    if(index>0) positions.unshift(positions.splice(index,1)[0]);
    anchor.current={positions,focused:root.contains(document.activeElement)};
  };
  useLayoutEffect(()=>{
    const root=ref.current!;
    if(previousScope.current!==scope) root.scrollTop=0;
    else for(const position of anchor.current.positions) {
      const row=Array.from(root.querySelectorAll<HTMLElement>("[data-alert-key]")).find(item=>item.dataset.alertKey===position.key);
      if(row){root.scrollTop=Math.max(0,root.scrollTop+row.getBoundingClientRect().top-root.getBoundingClientRect().top-position.offset);break;}
    }
    if(anchor.current.focused&&document.activeElement===document.body) root.focus({preventScroll:true});
    previousScope.current=scope;capture();
  },[items,scope]);
  return {ref,capture};
}

export function IndividualAlertList({feed,chip,onChip,onOpen,onHandle,selected,scopeLabel,scopeKey,notice,locale="vi",attentionKeys}: {
  feed:ReturnType<typeof useAlerts>;chip:AlertChip;onChip:(value:AlertChip)=>void;
  onOpen?:(item:AlertItem)=>void;onHandle:(item:AlertItem,action:GroupAction)=>void;
  selected?:string;scopeLabel:string;scopeKey?:string;notice?:string;locale?:Locale;attentionKeys?:ReadonlySet<string>;
}) {
  const text=alertMessages[locale],description=useId();
  const continuity=useContinuity(feed.items,`${scopeKey??scopeLabel}:${chip}`);
  const t=(vi:string,en:string)=>locale === "vi" ? vi : en;
  function keyboard(event:KeyboardEvent<HTMLUListElement>) {
    const target=event.target as HTMLElement,key=event.key.toLowerCase(),items=feed.items;
    if(event.defaultPrevented||event.ctrlKey||event.altKey||event.metaKey||event.nativeEvent.isComposing
      ||target.closest("input,textarea,select,[role=textbox],[contenteditable]:not([contenteditable=false])")||!items?.length) return;
    const current=target.closest<HTMLElement>("[data-alert-key]")?.dataset.alertKey??selected;
    const index=items.findIndex(item=>alertKey(item)===current);
    const rows=Array.from(event.currentTarget.querySelectorAll<HTMLElement>("[data-alert-key]"));
    if(key === "j"||key === "k") {
      event.preventDefault();
      const next=index<0?(key === "j"?0:items.length-1):Math.max(0,Math.min(items.length-1,index+(key === "j"?1:-1)));
      const row=rows.find(row=>row.dataset.alertKey===alertKey(items[next]))!;
      row.querySelector<HTMLElement>(".alert-row-open")?.focus({preventScroll:true});
      const rect=row.getBoundingClientRect(),viewport=event.currentTarget.getBoundingClientRect();
      if(rect.top<viewport.top) event.currentTarget.scrollTop-=viewport.top-rect.top;
      else if(rect.bottom>viewport.bottom) event.currentTarget.scrollTop+=rect.bottom-viewport.bottom;
      continuity.capture();return;
    }
    const item=items[Math.max(0,index)];
    if(key === "enter"&&(target === event.currentTarget||target.closest(".alert-row-open"))) {
      event.preventDefault();rows.find(row=>row.dataset.alertKey===alertKey(item))?.querySelector<HTMLElement>(".alert-row-open")?.click();
    } else if((key === "a"||key === "f")&&!event.repeat&&(item.handling_status === "new"||item.handling_status === "acknowledged")) {
      event.preventDefault();onHandle(item,key === "a"?"resolved":"false_alarm");
    }
  }
  const ongoing=feed.counts?.top_ongoing_alert;
  return <section className="alert-panel individual-alert-panel" aria-label={text.alerts}>
    <header className="alert-panel-header">
      <div className="alert-panel-heading"><h2>{text.alerts}</h2><button className="secondary-button" type="button" onClick={feed.refresh} disabled={feed.loading}>{text.refresh}</button></div>
      <p className="alert-panel-scope"><span className="alert-scope-name" title={scopeLabel}>{scopeLabel} · {text.refreshInterval}</span><span className="alert-shortcut-keys" title={text.keys}>J/K · Enter · A/F</span></p>
      <p id={description} className="alert-shortcut-description">{text.keyboardDescription}</p>
      <div className="alert-chips" role="group" aria-label={text.alertFilter}>{(["pending","high","today","closed"] as const).map(value=><button key={value} type="button" aria-pressed={chip===value} onClick={()=>onChip(value)}>{text[value]} <strong>{feed.counts?.[value]??"—"}</strong></button>)}</div>
    </header>
    <div className="alert-panel-status" aria-live="polite">
      {notice&&<p role="status">{notice}</p>}
      {feed.failed?<p role="alert">{text.failed} {feed.items&&text.stale} {text.retrying}</p>
        : !feed.items?<p role="status">{text.loadingList}</p>:<p>{feed.counts?.[chip]??"—"} {t("cảnh báo","alerts")}</p>}
    </div>
    <div className="individual-ongoing" role="status" aria-live="polite">
      {feed.failed?t("Chưa xác minh hiện diện. Kiểm tra kết nối.","Presence not verified. Check the connection.")
        : feed.loading?text.presenceLoading:ongoing?<><strong>{t("Đang diễn ra","Ongoing")}: {individualKindLabel(ongoing,locale)} · {alertRiskLabels[locale][ongoing.risk_level]}</strong> · {recordName(ongoing.camera_name,ongoing.camera_id,"Camera")} · {feed.counts!.ongoing>1&&`+${feed.counts!.ongoing-1} `}
          {onOpen?<button type="button" onClick={()=>onOpen(ongoing)}>{text.viewAlert}</button>:<a href={individualAlertHref(ongoing)}>{text.viewAlert}</a>}</>
        : feed.counts?t("Không có hiện diện mới được xác nhận.","No recent presence confirmed."):text.presenceLoading}
    </div>
    <ul className="alert-group-list individual-alert-list" aria-label={t("Danh sách cảnh báo","Alert list")} ref={continuity.ref} tabIndex={0}
      aria-describedby={description} aria-keyshortcuts="j k Enter a f" onKeyDown={keyboard} onScroll={continuity.capture} onFocusCapture={continuity.capture} onBlurCapture={continuity.capture}>
      {feed.items?.length===0&&<li className="alert-empty">{t("Không có cảnh báo trong bộ lọc này.","No alerts match this filter.")}</li>}
      {feed.items?.map(item=>{
        const key=alertKey(item),closed=item.handling_status!=="new"&&item.handling_status!=="acknowledged";
        const title=individualKindLabel(item,locale),object=itemObjectLabel(item,locale);
        const body=<>{item.subject_type==="security_event"&&item.has_snapshot?<GroupThumbnail eventId={item.subject_id} locale={locale}/>:<span className="alert-row-visual alert-thumb-placeholder" aria-hidden="true">{item.kind==="gathering"?item.person_track_ids.length:"•"}</span>}
          <span className="alert-row-copy"><strong>{title}{item.roi_id?` · ${recordName(item.roi_name??undefined,item.roi_id,t("Vùng","Zone"))}`:""}</strong>
            <span className="alert-row-meta">{recordName(item.camera_name,item.camera_id,"Camera")} · <time dateTime={item.started_at}>{eventTime(item.started_at,locale)}</time></span>
            <span className="alert-row-meta">{object}</span></span><span className="alert-risk-label">{alertRiskLabels[locale][item.risk_level]}</span></>;
        return <li key={key} className={`alert-group-row individual-alert-row ${closed?"is-closed":""} ${attentionKeys?.has(key)?"is-new-alert":""}`} data-risk={item.risk_level} data-alert-key={key} data-selected={selected===key}>
          {onOpen?<button type="button" className="alert-row-open" aria-label={`${title} · ${object} · ${eventTime(item.started_at,locale)}`} aria-pressed={selected===key} onClick={()=>onOpen(item)}>{body}</button>
            :<a className="alert-row-open" href={individualAlertHref(item)}>{body}</a>}
          <div className="alert-row-actions"><span>{eventHandlingLabels[locale][item.handling_status]}</span>
            <button type="button" disabled={closed} onClick={()=>onHandle(item,"resolved")}>{t("Xử lý","Resolve")}</button>
            <button type="button" disabled={closed} onClick={()=>onHandle(item,"false_alarm")}>{text.falseAlarm}</button></div>
        </li>;
      })}
    </ul>
    <footer className="alert-panel-footer"><span>{feed.counts?`${feed.counts[chip]} ${t("cảnh báo","alerts")}`:text.loadingCounts}</span>{feed.more&&<button type="button" onClick={feed.loadMore} disabled={feed.loading}>{feed.loading?text.loading:text.loadMore}</button>}</footer>
  </section>;
}
