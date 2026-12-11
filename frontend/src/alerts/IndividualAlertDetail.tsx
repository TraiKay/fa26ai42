import { useCallback, useEffect, useState } from "react";
import { ApiError, apiClient, type ManagedRoi, type SecurityEvent } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import { elapsedLabel, type BehaviorOccurrence } from "../behaviors/types";
import { eventHandlingLabels, eventMessages } from "../i18n/eventMessages";
import { alertRiskLabels } from "../i18n/alertMessages";
import type { Locale } from "../i18n/messages";
import { eventCode, eventTime, recordName, trackSession, zoneDisplayName } from "../pages/displayIdentity";
import { EventEvidence, EvidenceClip, RoiClipExportButton, VideoRoiPlayer } from "./Evidence";
import { IndividualDeleteConfirmation, useIndividualHandling } from "./IndividualAlertActions";
import { BanIcon, CameraIcon, CheckIcon, DoubleCheckIcon, DownloadIcon, FlagIcon, HardDriveIcon, TrashIcon } from "../components/Icons";
import { individualKindLabel, itemObjectLabel } from "./IndividualAlertList";
import { alertKey, type AlertItem, type HandlingTransition } from "./individualTypes";
import type { EventDelivery } from "./types";

type Subject = Pick<AlertItem,"subject_type"|"subject_id">;
const ACTION_ICONS = {
  acknowledged: <CheckIcon size={14} />,
  resolved: <DoubleCheckIcon size={14} />,
  false_alarm: <FlagIcon size={14} />,
  dismissed: <BanIcon size={14} />
} as const;
type BehaviorDetail = BehaviorOccurrence & {camera_session_id?:string;roi_id?:string|null;group_id?:string|null;present_since?:string;handled_at?:string|null};

async function securityItem(event:SecurityEvent,signal:AbortSignal):Promise<{item:AlertItem;rois:ManagedRoi[]}> {
  const [camera,rois]=await Promise.allSettled([apiClient.getCamera(event.camera_id,signal),apiClient.listCameraRois(event.camera_id,signal)]);
  const cameraRois=rois.status==="fulfilled"?rois.value:[];
  const session=trackSession(event.canonical_track_id);
  return {
    item: {subject_type:"security_event",subject_id:event.event_id,event_id:event.event_id,occurrence_id:null,
      camera_id:event.camera_id,camera_name:camera.status==="fulfilled"?camera.value.name:"",
      roi_id:event.roi_id,roi_name:cameraRois.find(roi=>roi.public_id===event.roi_id)?.name??event.metadata?.attributes?.roi_name??event.metadata?.roi_name??null,
      camera_session_id:/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(session)?session:null,canonical_track_id:event.canonical_track_id,
      kind:event.event_type,object_class:event.metadata?.attributes?.semantic_class??event.object_class,
      person_track_ids:[],vehicle_track_id:null,group_id:null,started_at:event.started_at,last_observed_at:event.last_observed_at??event.started_at,
      ended_at:event.ended_at??null,present_since:null,observed_duration_ms:null,status:event.status,handling_status:event.handling_status,handled_at:null,
      risk_level:event.risk_level,has_snapshot:Boolean(event.snapshot_path),has_clip:Boolean(event.clip_path),revision:event.revision??null,hidden:event.hidden??false},
    rois: cameraRois,
  };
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

function BehaviorEvidence({id,kind,locale,rois=[],highlightRoiId}: {id:string;kind:"snapshot"|"clip";locale:Locale;rois?:ManagedRoi[];highlightRoiId?:string|null}) {
  const [url,setUrl]=useState<string>(),[failed,setFailed]=useState(false),[attempt,setAttempt]=useState(0);
  const t=(vi:string,en:string)=>locale==="vi"?vi:en;
  useEffect(()=>{
    const abort=new AbortController();let generated:string|undefined;let timer:number|undefined;let retries=0;
    setUrl(undefined);setFailed(false);
    async function load() {
      try {
        const blob=await apiClient.getBehaviorMedia(id,kind,abort.signal);
        if(!abort.signal.aborted){generated=URL.createObjectURL(blob);setUrl(generated);}
      } catch(error) {
        if(abort.signal.aborted) return;
        if(error instanceof ApiError && error.status === 404 && retries < 2) {
          retries += 1;
          timer = window.setTimeout(load, 1500);
          return;
        }
        setFailed(true);
      }
    }
    void load();
    return ()=>{abort.abort();window.clearTimeout(timer);if(generated)URL.revokeObjectURL(generated);};
  },[id,kind,attempt]);
  return <section className="alert-clip" aria-label={kind==="snapshot"?t("Ảnh bằng chứng","Evidence image"):t("Clip bằng chứng","Evidence clip")}>
    {url?(kind==="snapshot"?<img className="behavior-evidence" src={url} alt={t("Ảnh bằng chứng hành vi","Behavior evidence image")} onError={()=>setFailed(true)}/>
      :<VideoRoiPlayer src={url} ariaLabel={t("Video bằng chứng hành vi","Behavior evidence video")} rois={rois} highlightRoiId={highlightRoiId} locale={locale} onError={()=>setFailed(true)} />)
      :<p role="status">{failed?t("Không tải được bằng chứng.","Could not load evidence."):t("Đang tải bằng chứng…","Loading evidence…")}</p>}
    {url && kind==="clip" && <div className="alert-clip-downloads">
      <a className="secondary-button icon-label-button" href={url} download={`behavior-${id}.mp4`}><DownloadIcon size={14} /><span>{eventMessages[locale].clipDownload}</span></a>
      <RoiClipExportButton subjectType="behavior_occurrence" subjectId={id} downloadName={`behavior-${id}-roi.mp4`} locale={locale} />
    </div>}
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
  const [loaded,setLoaded]=useState<{key:string;item:AlertItem;event?:SecurityEvent;rois:ManagedRoi[]}>(),[error,setError]=useState(false),[attempt,setAttempt]=useState(0);
  const [tab,setTab]=useState<"overview"|"clip"|"history">("overview"),[deleting,setDeleting]=useState(false),[copyState,setCopyState]=useState("");
  const [mediaConfirm,setMediaConfirm]=useState(false),[mediaIncludeSnapshots,setMediaIncludeSnapshots]=useState(false);
  const [mediaBusy,setMediaBusy]=useState(false),[mediaError,setMediaError]=useState("");
  const key=alertKey(subject),t=(vi:string,en:string)=>locale==="vi"?vi:en;
  useEffect(()=>{setMediaConfirm(false);setMediaIncludeSnapshots(false);setMediaError("");},[key]);
  async function removeSingleMedia() {
    setMediaBusy(true); setMediaError("");
    try {
      await apiClient.deleteSubjectMedia(item!.subject_type, item!.subject_id, mediaIncludeSnapshots);
      setMediaConfirm(false);
      setMediaIncludeSnapshots(false);
      refresh();
    } catch {
      setMediaError(t("Không xóa được tệp video. Thử lại sau.", "Could not delete media file. Please try again."));
    } finally {
      setMediaBusy(false);
    }
  }
  const refresh=useCallback(()=>{setAttempt(value=>value+1);onRefresh();},[onRefresh]);
  const handling=useIndividualHandling(refresh,locale);
  useEffect(()=>{
    const abort=new AbortController();setError(false);
    async function load(){
      try {
        if(subject.subject_type==="security_event"){
          const event=await apiClient.getEvent(subject.subject_id,abort.signal),{item,rois}=await securityItem(event,abort.signal);
          if(!abort.signal.aborted)setLoaded({key,item,event,rois});
        } else {
          const value=await apiClient.getBehavior(subject.subject_id,abort.signal);
          const rois=await apiClient.listCameraRois(value.camera_id,abort.signal).catch(()=>[]);
          if(!abort.signal.aborted)setLoaded({key,item:behaviorItem(value),rois});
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
      <header className="alert-detail-header"><div><p className="eyebrow">{code}</p><h2>{individualKindLabel(item,locale)}</h2><p>{recordName(item.camera_name,item.camera_id,"Camera")}{item.roi_id?` · ${zoneDisplayName(item.roi_name,item.roi_id,locale)}`:""}</p></div><span className="alert-risk-label" data-risk={item.risk_level}>{alertRiskLabels[locale][item.risk_level]}</span></header>
      <div className="event-actions">{!closed&&(["acknowledged","resolved","false_alarm","dismissed"] as const).filter(action=>action!==item.handling_status).map(action=><button type="button" className="icon-label-button" key={action} disabled={error} onClick={()=>handling.handle(item,action)}>{ACTION_ICONS[action]}<span>{eventHandlingLabels[locale][action]}</span></button>)}
        <a className="secondary-button icon-label-button" href={`/live?camera=${encodeURIComponent(item.camera_id)}`}><CameraIcon size={14} /><span>{t("Xem camera","View camera")}</span></a>
        {allowDelete&&user?.role==="admin"&&item.subject_type==="security_event"&&closed&&!item.hidden&&item.revision!==null&&<button type="button" className="danger-button icon-label-button" disabled={error} onClick={()=>setDeleting(true)}><TrashIcon size={14} /><span>{t("Xóa cảnh báo","Delete alert")}</span></button>}
        {user?.role==="admin"&&item.status==="ended"&&item.has_clip&&<button type="button" className="secondary-button icon-label-button" disabled={error||mediaBusy} onClick={()=>{setMediaError("");setMediaConfirm(v=>!v);}}><TrashIcon size={14} /><span>{t("Xóa video cảnh báo","Delete alert video")}</span></button>}
        {user?.role==="admin"&&<a className="secondary-button icon-label-button" href="/admin/storage"><HardDriveIcon size={14} /><span>{t("Kho lưu video →","Video storage →")}</span></a>}</div>
      {mediaConfirm&&<div className="alert-delete-media-inline" role="region" aria-label={t("Xóa tệp video","Delete video media")}>
        <p>{t("Xóa file clip .mp4 khỏi đĩa và giữ nguyên bản ghi lịch sử.","Remove the .mp4 clip from disk while keeping the history record.")}</p>
        <label className="storage-checkbox"><input type="checkbox" checked={mediaIncludeSnapshots} onChange={e=>setMediaIncludeSnapshots(e.target.checked)} /><span>{t("Xóa thêm ảnh bằng chứng","Also delete snapshot")}</span></label>
        {mediaError&&<p role="alert">{mediaError}</p>}
        <div className="alert-confirm-actions">
          <button type="button" className="secondary-button" disabled={mediaBusy} onClick={()=>setMediaConfirm(false)}>{t("Hủy","Cancel")}</button>
          <button type="button" className="danger-button" disabled={mediaBusy} onClick={()=>void removeSingleMedia()}>{t("Xác nhận xóa video","Confirm video deletion")}</button>
        </div>
      </div>}
      <div className="alert-detail-tabs" role="tablist" aria-label={t("Nội dung cảnh báo","Alert content")}>{(["overview","clip","history"] as const).map(value=><button type="button" role="tab" key={value} id={`individual-${value}`} aria-controls={`individual-content-${value}`} aria-selected={tab===value} onClick={()=>setTab(value)}>{value==="overview"?t("Tổng quan","Overview"):value==="clip"?t("Clip bằng chứng","Evidence clip"):t("Lịch sử","History")}</button>)}</div>
      <div className="alert-detail-body" role="tabpanel" id={`individual-content-${tab}`} aria-labelledby={`individual-${tab}`}>
        {tab==="overview"&&<>
          {current.event?<EventEvidence event={current.event} locale={locale}/>:item.has_snapshot?<BehaviorEvidence key={`${key}:snapshot`} id={item.subject_id} kind="snapshot" locale={locale}/>:<p>{t("Chưa có ảnh bằng chứng.","No evidence image yet.")}</p>}
          <dl className="event-facts"><dt>{t("Mã cảnh báo","Alert code")}</dt><dd>{code}</dd><dt>{t("Bắt đầu","Started")}</dt><dd><time dateTime={item.started_at}>{eventTime(item.started_at,locale)}</time></dd>
            <dt>Camera</dt><dd>{recordName(item.camera_name,item.camera_id,"Camera")}</dd><dt>{t("Vùng giám sát","Monitoring zone")}</dt><dd>{item.roi_id?zoneDisplayName(item.roi_name,item.roi_id,locale):item.roi_name??t("Toàn camera","Whole camera")}</dd>
            <dt>{t("Đối tượng","Object")}</dt><dd>{itemObjectLabel(item,locale)}</dd><dt>{t("Mức độ","Severity")}</dt><dd>{alertRiskLabels[locale][item.risk_level]}</dd>
            <dt>{t("Trạng thái AI","AI status")}</dt><dd>{item.status==="active"?t("Đang diễn ra","Active"):t("Đã kết thúc","Ended")}</dd><dt>{t("Trạng thái xử lý","Handling status")}</dt><dd>{eventHandlingLabels[locale][item.handling_status]}</dd>
            {item.observed_duration_ms!==null&&<><dt>{t("Thời gian quan sát","Observed duration")}</dt><dd>{elapsedLabel(item.observed_duration_ms)}</dd></>}
            {current.event?.handling_note&&<><dt>{t("Ghi chú đã lưu","Saved note")}</dt><dd>{current.event.handling_note}</dd></>}
          </dl>
          {item.hidden&&<p role="status">{t("Cảnh báo đã được ẩn khỏi danh sách.","This alert is hidden from the list.")}</p>}
          <details className="event-technical"><summary>{t("Thông tin kỹ thuật","Technical details")}</summary><dl className="event-facts">{Object.entries({subject_type:item.subject_type,event_id:item.event_id,occurrence_id:item.occurrence_id,camera_id:item.camera_id,roi_id:item.roi_id,camera_session_id:item.camera_session_id,canonical_track_id:item.canonical_track_id,group_id:item.group_id,person_track_ids:item.person_track_ids.join(", "),vehicle_track_id:item.vehicle_track_id}).map(([name,value])=><div className="technical-id" key={name}><dt>{name}</dt><dd>{value||"—"}</dd></div>)}</dl><button type="button" onClick={()=>void copy()}>{eventMessages[locale].copyIds}</button>{copyState&&<p role="status">{copyState}</p>}</details>
        </>}
        {tab==="clip"&&(current.event?<EvidenceClip key={key} event={current.event} rois={current.rois} locale={locale}/>:item.has_clip?<BehaviorEvidence key={`${key}:clip`} id={item.subject_id} kind="clip" rois={current.rois} highlightRoiId={item.roi_id} locale={locale}/>:<p>{t("Clip chưa sẵn sàng. Tải lại chi tiết để kiểm tra.","The clip is not ready. Reload detail to check again.")}</p>)}
        {tab==="history"&&<SubjectHistory key={key} subject={subject} version={version+attempt} locale={locale}/>}
      </div>
    </>}{handling.confirmation}
    {deleting&&item?.revision!==null&&item?.revision!==undefined&&<IndividualDeleteConfirmation id={item.subject_id} revision={item.revision} locale={locale} onClose={()=>{setDeleting(false);refresh();}} onDone={()=>{setDeleting(false);onRemoved?.(key);refresh();}}/>}
  </section>;
}
