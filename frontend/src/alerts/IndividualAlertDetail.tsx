import { useCallback, useEffect, useState } from "react";
import { ApiError, apiClient, type SecurityEvent } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import { elapsedLabel, type BehaviorOccurrence } from "../behaviors/types";
import { eventHandlingLabels, eventMessages } from "../i18n/eventMessages";
import { alertRiskLabels } from "../i18n/alertMessages";
import type { Locale } from "../i18n/messages";
import { eventCode, eventTime, recordName, trackSession } from "../pages/displayIdentity";
import { EventEvidence, EvidenceClip } from "./Evidence";
import { IndividualDeleteConfirmation, useIndividualHandling } from "./IndividualAlertActions";
import { individualKindLabel, itemObjectLabel } from "./IndividualAlertList";
import { alertKey, type AlertItem, type HandlingTransition } from "./individualTypes";
import type { EventDelivery } from "./types";

type Subject = Pick<AlertItem,"subject_type"|"subject_id">;
type BehaviorDetail = BehaviorOccurrence & {camera_session_id?:string;roi_id?:string|null;group_id?:string|null;present_since?:string;handled_at?:string|null};

async function securityItem(event:SecurityEvent,signal:AbortSignal):Promise<AlertItem> {
  const [camera,rois]=await Promise.allSettled([apiClient.getCamera(event.camera_id,signal),apiClient.listCameraRois(event.camera_id,signal)]);
  const session=trackSession(event.canonical_track_id);
  return {subject_type:"security_event",subject_id:event.event_id,event_id:event.event_id,occurrence_id:null,
    camera_id:event.camera_id,camera_name:camera.status==="fulfilled"?camera.value.name:"",
    roi_id:event.roi_id,roi_name:rois.status==="fulfilled"?rois.value.find(roi=>roi.public_id===event.roi_id)?.name??null:null,
    camera_session_id:/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(session)?session:null,canonical_track_id:event.canonical_track_id,
    kind:event.event_type,object_class:event.metadata?.attributes?.semantic_class??event.object_class,
    person_track_ids:[],vehicle_track_id:null,group_id:null,started_at:event.started_at,last_observed_at:event.last_observed_at??event.started_at,
    ended_at:event.ended_at??null,present_since:null,observed_duration_ms:null,status:event.status,handling_status:event.handling_status,handled_at:null,
    risk_level:event.risk_level,has_snapshot:Boolean(event.snapshot_path),has_clip:Boolean(event.clip_path),revision:event.revision??null,hidden:event.hidden??false};
}
function behaviorItem(value:BehaviorDetail):AlertItem {
  return {subject_type:"behavior_occurrence",subject_id:value.occurrence_id,event_id:null,occurrence_id:value.occurrence_id,
    camera_id:value.camera_id,camera_name:value.camera_name,roi_id:value.roi_id??null,roi_name:value.roi_name,
    camera_session_id:value.camera_session_id??null,canonical_track_id:null,kind:value.kind,object_class:null,
    person_track_ids:value.person_track_ids,vehicle_track_id:value.vehicle_track_id,group_id:value.group_id??null,
    started_at:value.started_at,last_observed_at:value.last_observed_at,ended_at:value.ended_at,present_since:value.present_since??null,
    observed_duration_ms:value.observed_duration_ms,status:value.status,handling_status:value.handling_status,handled_at:value.handled_at??null,
    risk_level:value.risk_level,has_snapshot:value.has_snapshot,has_clip:value.has_clip,revision:null,hidden:false};
}

function BehaviorEvidence({id,kind,locale}: {id:string;kind:"snapshot"|"clip";locale:Locale}) {
  const [url,setUrl]=useState<string>(),[failed,setFailed]=useState(false),[attempt,setAttempt]=useState(0);
  const t=(vi:string,en:string)=>locale==="vi"?vi:en;
  useEffect(()=>{
    const abort=new AbortController();let generated:string|undefined;setUrl(undefined);setFailed(false);
    void apiClient.getBehaviorMedia(id,kind,abort.signal).then(blob=>{if(!abort.signal.aborted){generated=URL.createObjectURL(blob);setUrl(generated);}})
      .catch(()=>{if(!abort.signal.aborted)setFailed(true);});
    return ()=>{abort.abort();if(generated)URL.revokeObjectURL(generated);};
  },[id,kind,attempt]);
  return <section aria-label={kind==="snapshot"?t("Ảnh bằng chứng","Evidence image"):t("Clip bằng chứng","Evidence clip")}>
    {url?(kind==="snapshot"?<img className="behavior-evidence" src={url} alt={t("Ảnh bằng chứng hành vi","Behavior evidence image")} onError={()=>setFailed(true)}/>:<video className="behavior-evidence" src={url} controls preload="metadata" onError={()=>setFailed(true)}/>)
      :<p role="status">{failed?t("Không tải được bằng chứng.","Could not load evidence."):t("Đang tải bằng chứng…","Loading evidence…")}</p>}
    {failed&&<button type="button" onClick={()=>setAttempt(value=>value+1)}>{t("Thử lại bằng chứng","Retry evidence")}</button>}
  </section>;
}

function SubjectHistory({subject,version,locale}: {subject:Subject;version:number;locale:Locale}) {
  const [audit,setAudit]=useState<HandlingTransition[]>(),[auditFailed,setAuditFailed]=useState(false);
  const [deliveries,setDeliveries]=useState<EventDelivery[]>([]),[cursor,setCursor]=useState<string|null>(null),[next,setNext]=useState<string|null>(null);
  const [deliveryState,setDeliveryState]=useState("loading"),[attempt,setAttempt]=useState(0);
  const t=(vi:string,en:string)=>locale==="vi"?vi:en;
  useEffect(()=>{
    const abort=new AbortController();setAuditFailed(false);
    void (subject.subject_type==="security_event"?apiClient.listEventHandlingTransitions(subject.subject_id,abort.signal):apiClient.listBehaviorHandlingTransitions(subject.subject_id,abort.signal))
      .then(rows=>{if(!abort.signal.aborted)setAudit(rows);}).catch(()=>{if(!abort.signal.aborted)setAuditFailed(true);});
    return ()=>abort.abort();
  },[subject.subject_type,subject.subject_id,version,attempt]);
  useEffect(()=>{
    const abort=new AbortController();setDeliveryState("loading");
    void (subject.subject_type==="security_event"?apiClient.listEventDeliveries(subject.subject_id,cursor,abort.signal):apiClient.listBehaviorDeliveries(subject.subject_id,cursor,abort.signal))
      .then(page=>{if(!abort.signal.aborted){setDeliveries(previous=>cursor?[...new Map([...previous,...page.items].map(row=>[row.delivery_ref,row])).values()]:page.items);setNext(page.next_cursor);setDeliveryState("ready");}})
      .catch(()=>{if(!abort.signal.aborted)setDeliveryState("failed");});
    return ()=>abort.abort();
  },[subject.subject_type,subject.subject_id,cursor,version,attempt]);
  const deliveryNames:Record<string,string>=locale==="vi"?{pending:"Chờ gửi",sending:"Đang gửi",sent:"Đã gửi",failed:"Thất bại",rate_limited:"Chờ giới hạn tốc độ",uncertain:"Chưa xác minh kết quả"}
    :{pending:"Pending",sending:"Sending",sent:"Sent",failed:"Failed",rate_limited:"Rate limited",uncertain:"Outcome uncertain"};
  return <>
    <div className="alert-subheading"><h3>{t("Lịch sử gửi thông báo","Notification history")}</h3><button type="button" onClick={()=>{setCursor(null);setAttempt(value=>value+1);}}>{t("Tải lịch sử mới nhất","Refresh history")}</button></div>
    {deliveryState==="loading"&&<p role="status">{t("Đang tải lịch sử gửi…","Loading deliveries…")}</p>}
    {deliveryState==="failed"&&<p role="alert">{t("Không tải được lịch sử gửi. Chưa thể xác nhận đã gửi.","Delivery history unavailable. Sending is not verified.")}</p>}
    {deliveryState==="ready"&&!deliveries.length&&<p>{t("Chưa có bản ghi gửi thông báo cho cảnh báo này.","No delivery records for this alert.")}</p>}
    <ul className="individual-history">{deliveries.map(row=><li key={row.delivery_ref}><strong>{row.channel_name}</strong> · {deliveryNames[row.status]??row.status} · {row.attempt_count} {t("lần thử","attempts")}<br/>
      <time dateTime={row.created_at}>{eventTime(row.created_at,locale)}</time>{row.last_error_code&&<code> · {row.last_error_code}</code>}{row.next_attempt_at&&<span> · {t("Thử lại lúc","Retry at")} {eventTime(row.next_attempt_at,locale)}</span>}</li>)}</ul>
    {next&&<button type="button" disabled={deliveryState==="loading"} onClick={()=>setCursor(next)}>{t("Tải thêm lịch sử gửi","More deliveries")}</button>}
    <h3>{t("Lịch sử xử lý","Handling history")}</h3>
    {auditFailed?<p role="alert">{t("Không tải được lịch sử xử lý.","Could not load handling history.")}</p>:!audit?<p role="status">{t("Đang tải…","Loading…")}</p>:!audit.length?<p>{t("Chưa có thao tác xử lý.","No handling actions yet.")}</p>
      :<ol className="individual-history">{audit.map((row,index)=><li key={`${row.occurred_at}:${index}`}>{eventHandlingLabels[locale][row.from_status]} → {eventHandlingLabels[locale][row.to_status]} · <time dateTime={row.occurred_at}>{eventTime(row.occurred_at,locale)}</time>{row.note&&<p>{row.note}</p>}</li>)}</ol>}
  </>;
}

export function IndividualAlertDetail({subject,version,onRefresh,onRemoved,allowDelete=false,locale="vi",knownIds=[]}: {
  subject:Subject;version:number;onRefresh:()=>void;onRemoved?:(key:string)=>void;allowDelete?:boolean;locale?:Locale;knownIds?:string[];
}) {
  const {user}=useAuth();
  const [loaded,setLoaded]=useState<{key:string;item:AlertItem;event?:SecurityEvent}>(),[error,setError]=useState(false),[attempt,setAttempt]=useState(0);
  const [tab,setTab]=useState<"overview"|"clip"|"history">("overview"),[deleting,setDeleting]=useState(false),[copyState,setCopyState]=useState("");
  const key=alertKey(subject),t=(vi:string,en:string)=>locale==="vi"?vi:en;
  const refresh=useCallback(()=>{setAttempt(value=>value+1);onRefresh();},[onRefresh]);
  const handling=useIndividualHandling(refresh,locale);
  useEffect(()=>{
    const abort=new AbortController();setError(false);
    async function load(){
      try {
        if(subject.subject_type==="security_event"){
          const event=await apiClient.getEvent(subject.subject_id,abort.signal),item=await securityItem(event,abort.signal);
          if(!abort.signal.aborted)setLoaded({key,item,event});
        } else {
          const value=await apiClient.getBehavior(subject.subject_id,abort.signal);
          if(!abort.signal.aborted)setLoaded({key,item:behaviorItem(value)});
        }
      } catch(error){if(!abort.signal.aborted){setError(true);if(error instanceof ApiError&&error.status===404)onRemoved?.(key);}}
    }
    void load();return ()=>abort.abort();
  },[subject.subject_type,subject.subject_id,key,version,attempt,onRemoved]);
  const current=loaded?.key===key?loaded:undefined,item=current?.item;
  const closed=item&&item.handling_status!=="new"&&item.handling_status!=="acknowledged";
  const code=item?eventCode(item.subject_id,knownIds).replace(/^SK-/,item.subject_type==="security_event"?"SK-":"HV-"):"";
  async function copy(){try{await navigator.clipboard.writeText(JSON.stringify({subject_type:subject.subject_type,event_id:item?.event_id,occurrence_id:item?.occurrence_id,camera_id:item?.camera_id,roi_id:item?.roi_id,camera_session_id:item?.camera_session_id,canonical_track_id:item?.canonical_track_id,person_track_ids:item?.person_track_ids,vehicle_track_id:item?.vehicle_track_id,group_id:item?.group_id},null,2));setCopyState(t("Đã sao chép định danh.","Identifiers copied."));}catch{setCopyState(t("Không sao chép được. Hãy chọn văn bản để sao chép.","Copy failed. Select the text to copy it manually."));}}
  return <section className="alert-detail-panel individual-alert-detail" aria-label={t("Chi tiết cảnh báo","Alert detail")}>
    {error&&<p role="alert">{t("Không tải được chi tiết cảnh báo.","Could not load alert detail.")} <button type="button" onClick={refresh}>{t("Tải lại chi tiết","Reload detail")}</button></p>}
    {!item&&!error&&<p role="status">{t("Đang tải chi tiết…","Loading detail…")}</p>}
    {item&&<>
      <header className="alert-detail-header"><div><p className="eyebrow">{code}</p><h2>{individualKindLabel(item,locale)}</h2><p>{recordName(item.camera_name,item.camera_id,"Camera")}{item.roi_id?` · ${recordName(item.roi_name??undefined,item.roi_id,t("Vùng","Zone"))}`:""}</p></div><span className="alert-risk-label" data-risk={item.risk_level}>{alertRiskLabels[locale][item.risk_level]}</span></header>
      <div className="event-actions">{!closed&&(["acknowledged","resolved","false_alarm","dismissed"] as const).filter(action=>action!==item.handling_status).map(action=><button type="button" key={action} disabled={error} onClick={()=>handling.handle(item,action)}>{eventHandlingLabels[locale][action]}</button>)}
        <a className="secondary-button" href={`/live?camera=${encodeURIComponent(item.camera_id)}`}>{t("Xem camera","View camera")}</a>
        {allowDelete&&user?.role==="admin"&&item.subject_type==="security_event"&&closed&&!item.hidden&&item.revision!==null&&<button type="button" className="danger-button" disabled={error} onClick={()=>setDeleting(true)}>{t("Xóa cảnh báo","Delete alert")}</button>}</div>
      <div className="alert-detail-tabs" role="tablist" aria-label={t("Nội dung cảnh báo","Alert content")}>{(["overview","clip","history"] as const).map(value=><button type="button" role="tab" key={value} id={`individual-${value}`} aria-controls={`individual-content-${value}`} aria-selected={tab===value} onClick={()=>setTab(value)}>{value==="overview"?t("Tổng quan","Overview"):value==="clip"?t("Clip bằng chứng","Evidence clip"):t("Lịch sử","History")}</button>)}</div>
      <div className="alert-detail-body" role="tabpanel" id={`individual-content-${tab}`} aria-labelledby={`individual-${tab}`}>
        {tab==="overview"&&<>
          {current.event?<EventEvidence event={current.event} locale={locale}/>:item.has_snapshot?<BehaviorEvidence key={`${key}:snapshot`} id={item.subject_id} kind="snapshot" locale={locale}/>:<p>{t("Chưa có ảnh bằng chứng.","No evidence image yet.")}</p>}
          <dl className="event-facts"><dt>{t("Mã cảnh báo","Alert code")}</dt><dd>{code}</dd><dt>{t("Bắt đầu","Started")}</dt><dd><time dateTime={item.started_at}>{eventTime(item.started_at,locale)}</time></dd>
            <dt>Camera</dt><dd>{recordName(item.camera_name,item.camera_id,"Camera")}</dd><dt>{t("Vùng giám sát","Monitoring zone")}</dt><dd>{item.roi_id?recordName(item.roi_name??undefined,item.roi_id,t("Vùng","Zone")):item.roi_name??t("Toàn camera","Whole camera")}</dd>
            <dt>{t("Đối tượng","Object")}</dt><dd>{itemObjectLabel(item,locale)}</dd><dt>{t("Mức độ","Severity")}</dt><dd>{alertRiskLabels[locale][item.risk_level]}</dd>
            <dt>{t("Trạng thái AI","AI status")}</dt><dd>{item.status==="active"?t("Đang diễn ra","Active"):t("Đã kết thúc","Ended")}</dd><dt>{t("Trạng thái xử lý","Handling status")}</dt><dd>{eventHandlingLabels[locale][item.handling_status]}</dd>
            {item.observed_duration_ms!==null&&<><dt>{t("Thời gian quan sát","Observed duration")}</dt><dd>{elapsedLabel(item.observed_duration_ms)}</dd></>}
            {current.event?.handling_note&&<><dt>{t("Ghi chú đã lưu","Saved note")}</dt><dd>{current.event.handling_note}</dd></>}
          </dl>
          {item.hidden&&<p role="status">{t("Cảnh báo đã được ẩn khỏi danh sách.","This alert is hidden from the list.")}</p>}
          <details className="event-technical"><summary>{t("Thông tin kỹ thuật","Technical details")}</summary><dl className="event-facts">{Object.entries({subject_type:item.subject_type,event_id:item.event_id,occurrence_id:item.occurrence_id,camera_id:item.camera_id,roi_id:item.roi_id,camera_session_id:item.camera_session_id,canonical_track_id:item.canonical_track_id,group_id:item.group_id,person_track_ids:item.person_track_ids.join(", "),vehicle_track_id:item.vehicle_track_id}).map(([name,value])=><div className="technical-id" key={name}><dt>{name}</dt><dd>{value||"—"}</dd></div>)}</dl><button type="button" onClick={()=>void copy()}>{eventMessages[locale].copyIds}</button>{copyState&&<p role="status">{copyState}</p>}</details>
        </>}
        {tab==="clip"&&(current.event?<EvidenceClip key={key} event={current.event} locale={locale}/>:item.has_clip?<BehaviorEvidence key={`${key}:clip`} id={item.subject_id} kind="clip" locale={locale}/>:<p>{t("Clip chưa sẵn sàng. Tải lại chi tiết để kiểm tra.","The clip is not ready. Reload detail to check again.")}</p>)}
        {tab==="history"&&<SubjectHistory key={key} subject={subject} version={version+attempt} locale={locale}/>}
      </div>
    </>}{handling.confirmation}
    {deleting&&item?.revision!==null&&item?.revision!==undefined&&<IndividualDeleteConfirmation id={item.subject_id} revision={item.revision} locale={locale} onClose={()=>{setDeleting(false);refresh();}} onDone={()=>{setDeleting(false);onRemoved?.(key);refresh();}}/>}
  </section>;
}
