import {useEffect, useState} from "react";

import {apiClient, type ManagedCamera} from "../api/client";
import {useLocale} from "../i18n/LocaleContext";
import {systemFullFrameZoneLabel} from "../pages/displayIdentity";
import {behaviorNames, elapsedLabel, visibleBehaviorKinds, type BehaviorHandling, type BehaviorOccurrence} from "./types";

const statuses = {
  vi:{new:"Chưa xử lý",acknowledged:"Đã xác nhận",resolved:"Đã xử lý",dismissed:"Bỏ qua",false_alarm:"Báo nhầm"},
  en:{new:"New",acknowledged:"Acknowledged",resolved:"Resolved",dismissed:"Dismissed",false_alarm:"False alarm"},
};
const levels = {
  vi:{LOW:"Thấp",MEDIUM:"Trung bình",HIGH:"Cao",CRITICAL:"Nghiêm trọng"},
  en:{LOW:"Low",MEDIUM:"Medium",HIGH:"High",CRITICAL:"Critical"},
};

function Evidence({item, kind, translate}:{item:BehaviorOccurrence;kind:"snapshot"|"clip";translate:(vi:string,en:string)=>string}) {
  const [requested,setRequested] = useState(false);
  const [url,setUrl] = useState<string>();
  const [failed,setFailed] = useState(false);
  useEffect(()=>{
    if (!requested) return;
    const abort=new AbortController();
    let generated:string|undefined;
    void apiClient.getBehaviorMedia(item.occurrence_id,kind,abort.signal).then(blob=>{
      if (!abort.signal.aborted) {generated=URL.createObjectURL(blob);setUrl(generated);}
    }).catch(()=>{if(!abort.signal.aborted){setFailed(true);setRequested(false);}});
    return ()=>{abort.abort(); if(generated) URL.revokeObjectURL(generated);};
  },[item.occurrence_id,kind,requested]);
  if (url) return kind === "snapshot" ? <img className="behavior-evidence" src={url} alt={translate("Ảnh bằng chứng","Evidence image")}/>
    : <video className="behavior-evidence" controls src={url}/>;
  return <div>{failed && <p role="alert">{translate("Không tải được bằng chứng.","Could not load evidence.")}</p>}
    <button type="button" disabled={requested} onClick={()=>{setFailed(false);setRequested(true);}}>{requested ? translate("Đang tải…","Loading…")
      : kind === "snapshot" ? translate("Xem ảnh","View snapshot") : translate("Xem clip","View clip")}</button></div>;
}

export function BehaviorHistory() {
  const {locale}=useLocale();
  const t=(vi:string,en:string)=>locale==="vi" ? vi : en;
  const [camera,setCamera]=useState("");
  const [kind,setKind]=useState("");
  const [from,setFrom]=useState("");
  const [to,setTo]=useState("");
  const [cameras,setCameras]=useState<ManagedCamera[]>([]);
  const [items,setItems]=useState<BehaviorOccurrence[]>();
  const [cursor,setCursor]=useState<string|null>(null);
  const [pageAfter,setPageAfter]=useState<string|null>(null);
  const [selected,setSelected]=useState(()=>new URLSearchParams(window.location.search).get("occurrence") ?? "");
  const [item,setItem]=useState<BehaviorOccurrence>();
  const [revision,setRevision]=useState(0);
  const [failed,setFailed]=useState(false);
  const [detailFailed,setDetailFailed]=useState(false);
  const [handling,setHandling]=useState(false);
  const [handleError,setHandleError]=useState(false);
  useEffect(()=>{
    const abort=new AbortController();
    void apiClient.listCameras(abort.signal).then(setCameras).catch(()=>{});
    return ()=>abort.abort();
  },[]);
  useEffect(()=>{
    const abort=new AbortController();
    const query=new URLSearchParams();
    if(camera) query.set("camera_id",camera);
    if(kind) query.set("kind",kind);
    if(from) query.set("from_time",new Date(from).toISOString());
    if(to) query.set("to_time",new Date(to).toISOString());
    if(pageAfter) query.set("cursor",pageAfter);
    setFailed(false);
    void apiClient.listBehaviors(query,abort.signal).then(result=>{
      if (!abort.signal.aborted) {
        setItems(previous=>pageAfter&&previous ? [...previous,...result.items.filter(row=>!previous.some(item=>item.occurrence_id===row.occurrence_id))] : result.items);
        setCursor(result.next_cursor);
      }
    }).catch(()=>{if(!abort.signal.aborted)setFailed(true);});
    return ()=>abort.abort();
  },[camera,kind,from,to,pageAfter,revision]);
  useEffect(()=>{
    setItem(undefined);setDetailFailed(false);setHandleError(false);
    if(!selected) return;
    const abort=new AbortController();
    let timer:number;
    async function load(){
      try {
        const value=await apiClient.getBehavior(selected,abort.signal);
        if(!abort.signal.aborted){setItem(value);setDetailFailed(false);if(value.status==="active")timer=window.setTimeout(load,5000);}
      } catch {if(!abort.signal.aborted)setDetailFailed(true);}
    }
    void load();
    return ()=>{abort.abort();window.clearTimeout(timer);};
  },[selected,revision]);
  function resetPage(){setPageAfter(null);setCursor(null);setItems(undefined);}
  async function handle(id:string,state:BehaviorHandling){
    setHandling(true);setHandleError(false);
    try {const result=await apiClient.handleBehavior(id,state,new AbortController().signal);
      setItem(value=>value?.occurrence_id===result.occurrence_id ? result : value);
      setItems(previous=>previous?.map(value=>value.occurrence_id===result.occurrence_id ? result : value));}
    catch {setHandleError(true);} finally {setHandling(false);}
  }
  return <section className="page-section">
    <h1>{t("Lịch sử hành vi","Behavior history")}</h1>
    <div className="live-camera-controls">
      <label>{t("Camera","Camera")}<select value={camera} onChange={event=>{resetPage();setCamera(event.target.value);}}>
        <option value="">{t("Tất cả camera","All cameras")}</option>{cameras.map(value=><option key={value.public_id} value={value.public_id}>{value.name}</option>)}</select></label>
      <label>{t("Loại hành vi","Behavior")}<select value={kind} onChange={event=>{resetPage();setKind(event.target.value);}}>
        <option value="">{t("Tất cả loại","All behaviors")}</option>{visibleBehaviorKinds.map(key=><option key={key} value={key}>{behaviorNames[locale][key]}</option>)}</select></label>
      <label>{t("Từ lúc","From")}<input type="datetime-local" value={from} onChange={event=>{resetPage();setFrom(event.target.value);}}/></label>
      <label>{t("Đến lúc","To")}<input type="datetime-local" value={to} onChange={event=>{resetPage();setTo(event.target.value);}}/></label>
      <button type="button" onClick={()=>{resetPage();setRevision(value=>value+1);}}>{t("Làm mới","Refresh")}</button>
    </div>
    {failed ? <p role="alert">{t("Không tải được lịch sử. Kiểm tra khoảng thời gian rồi thử lại.","Could not load history. Check the time range and retry.")}</p>
      : !items ? <p role="status">{t("Đang tải…","Loading…")}</p> : items.length===0 && <p>{t("Chưa có lượt hành vi.","No behaviors found.")}</p>}
    <div className="alert-workspace">
      <ul className="behavior-history-list">{items?.map(row=><li key={row.occurrence_id}><button type="button" onClick={()=>setSelected(row.occurrence_id)}>
        <strong>{behaviorNames[locale][row.kind]}</strong><span>{row.camera_name} · {elapsedLabel(row.observed_duration_ms)} · {statuses[locale][row.handling_status]}</span>
      </button></li>)}{cursor && <li><button type="button" onClick={()=>setPageAfter(cursor)}>{t("Xem thêm","More")}</button></li>}</ul>
      <article className="alert-detail-panel">
        {detailFailed ? <p role="alert">{t("Không tải được lượt hành vi.","Could not load this occurrence.")}</p> : item ? <>
          <h2>{behaviorNames[locale][item.kind]}</h2>
          <p>{item.camera_name} · {systemFullFrameZoneLabel(item.roi_name, locale) ?? item.roi_name ?? t("Toàn khung", "Full frame")}</p>
          <p><time dateTime={item.started_at}>{new Date(item.started_at).toLocaleString(locale,{timeZone:"Asia/Saigon"})}</time> · {elapsedLabel(item.observed_duration_ms)}</p>
          <p>{levels[locale][item.risk_level]} · {item.status==="active" ? t("Đang diễn ra","Active") : t("Đã kết thúc","Ended")} · {statuses[locale][item.handling_status]}</p>
          <p>{t("Người", "People")} {item.person_track_ids.map(id=>`ID ${id.split(":").at(-1)}`).join(", ")}
            {item.vehicle_track_id && ` · ${t("Xe", "Motorbike")} ID ${item.vehicle_track_id.split(":").at(-1)}`}</p>
          {item.has_snapshot && <Evidence key={`${item.occurrence_id}:snapshot`} item={item} kind="snapshot" translate={t}/>}
          {item.has_clip && <Evidence key={`${item.occurrence_id}:clip`} item={item} kind="clip" translate={t}/>}
          {!item.has_snapshot&&!item.has_clip && <p>{t("Chưa có bằng chứng.","No evidence available.")}</p>}
          {(item.handling_status==="new"||item.handling_status==="acknowledged") && <div className="live-camera-controls">
            {(["acknowledged","resolved","dismissed","false_alarm"] as const).filter(state=>state!==item.handling_status).map(state=>
              <button type="button" key={state} disabled={handling} onClick={()=>void handle(item.occurrence_id,state)}>{statuses[locale][state]}</button>)}
          </div>}
          {handleError && <p role="alert">{t("Không lưu được trạng thái xử lý.","Could not save handling status.")}</p>}
        </> : <p>{selected ? t("Đang tải lượt…","Loading occurrence…") : t("Chọn một lượt để xem.","Select an occurrence.")}</p>}
      </article>
    </div>
  </section>;
}
