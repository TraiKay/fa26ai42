import { useEffect, useId, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { ApiError, apiClient, type HandlingAction } from "../api/client";
import type { Locale } from "../i18n/messages";
import { eventHandlingLabels } from "../i18n/eventMessages";
import { alertKey, type AlertItem } from "./individualTypes";
import { individualKindLabel, itemObjectLabel } from "./IndividualAlertList";
import "./individualAlerts.css";

function ConfirmationFrame({title,busy,onClose,children}: {title:string;busy:boolean;onClose:()=>void;children:ReactNode}) {
  const label=useId(),ref=useRef<HTMLDivElement>(null);
  useEffect(()=>{
    const previous=document.activeElement as HTMLElement,overflow=document.body.style.overflow;
    document.body.style.overflow="hidden";
    ref.current?.querySelector<HTMLButtonElement>("button[data-cancel]")?.focus();
    return ()=>{document.body.style.overflow=overflow;if(previous.isConnected)previous.focus({preventScroll:true});};
  },[]);
  return createPortal(<div className="alert-modal-shade"><div className="alert-confirmation" role="dialog" aria-modal="true" aria-labelledby={label} ref={ref} tabIndex={-1}
    onKeyDown={event=>{
      if(event.key==="Escape"&&!busy)onClose();
      if(event.key!=="Tab")return;
      const targets=Array.from(ref.current!.querySelectorAll<HTMLElement>("button:not(:disabled),textarea:not(:disabled)"));
      if(!targets.length){event.preventDefault();ref.current?.focus();return;}
      const first=targets[0],last=targets[targets.length-1];
      if(event.shiftKey&&document.activeElement===first){event.preventDefault();last.focus();}
      if(!event.shiftKey&&document.activeElement===last){event.preventDefault();first.focus();}
    }}><h2 id={label}>{title}</h2>{children}</div></div>,document.body);
}

function HandlingConfirmation({item,action,draft,onDraft,onClose,onDone,locale}: {
  item:AlertItem;action:HandlingAction;draft:string;onDraft:(value:string)=>void;onClose:()=>void;onDone:()=>void;locale:Locale;
}) {
  const t=(vi:string,en:string)=>locale==="vi"?vi:en;
  const [busy,setBusy]=useState(false),[mode,setMode]=useState<"ready"|"uncertain"|"blocked">("ready"),[message,setMessage]=useState("");
  const frozen=useRef<string|undefined>(undefined),pending=useRef(false),controller=useRef<AbortController|undefined>(undefined);
  useEffect(()=>()=>controller.current?.abort(),[]);
  async function perform(check:boolean) {
    if(pending.current)return;
    const abort=new AbortController();controller.current=abort;pending.current=true;setBusy(true);setMessage("");
    try {
      if(check) {
        const latest=await (item.subject_type==="security_event"?apiClient.getEvent(item.subject_id,abort.signal):apiClient.getBehavior(item.subject_id,abort.signal));
        if(abort.signal.aborted)return;
        if(latest.handling_status===action){onDraft("");onDone();}
        else if(latest.handling_status!=="new"&&latest.handling_status!=="acknowledged"){
          setMode("blocked");setMessage(t("Sự kiện đã được xử lý khác. Đóng và tải lại chi tiết.","This alert has a different final status. Close and reload its detail."));
        } else {setMode("ready");setMessage(t("Chưa ghi nhận thao tác này. Kiểm tra rồi xác nhận lại nếu muốn.","This action is not recorded. Review and confirm again if needed."));}
      } else {
        frozen.current??=draft.trim();
        await (item.subject_type==="security_event"?apiClient.updateEventHandling(item.subject_id,action,frozen.current||null,abort.signal):apiClient.handleBehavior(item.subject_id,action,abort.signal));
        if(!abort.signal.aborted){onDraft("");onDone();}
      }
    } catch(error) {
      if(abort.signal.aborted)return;
      if(error instanceof ApiError&&error.status<500){setMode("blocked");setMessage(t("Không thể áp dụng. Đóng và tải lại chi tiết để kiểm tra quyền hoặc trạng thái mới.","Action unavailable. Close and reload to check permissions or the latest status."));}
      else {setMode("uncertain");setMessage(t("Chưa xác nhận được kết quả. Kiểm tra trạng thái trước khi gửi lại.","The result is uncertain. Check the status before sending again."));}
    } finally {if(!abort.signal.aborted){pending.current=false;setBusy(false);}}
  }
  return <ConfirmationFrame title={eventHandlingLabels[locale][action]} busy={busy} onClose={onClose}>
    <p><strong>{individualKindLabel(item,locale)}</strong> · {item.camera_name}<br/>{itemObjectLabel(item,locale)}</p>
    <p>{t("Chỉ thay đổi trạng thái của cảnh báo đang chọn.","Only the selected alert will be updated.")}</p>
    {item.subject_type==="security_event"&&<label>{t("Ghi chú xử lý","Handling note")}<textarea rows={3} maxLength={2000} value={draft} disabled={busy||frozen.current!==undefined} onChange={event=>onDraft(event.target.value)}/></label>}
    <p className="alert-confirm-status" role={message?"alert":"status"} aria-live="polite">{message||(busy?t("Đang lưu…","Saving…"):"")}</p>
    <div className="alert-confirm-actions"><button data-cancel type="button" disabled={busy} className="secondary-button" onClick={onClose}>{t("Hủy","Cancel")}</button>
      {mode==="uncertain"?<button type="button" disabled={busy} onClick={()=>void perform(true)}>{t("Kiểm tra trạng thái","Check status")}</button>
        :<button type="button" disabled={busy||mode==="blocked"} className="primary-button" onClick={()=>void perform(false)}>{t("Xác nhận","Confirm")}</button>}</div>
  </ConfirmationFrame>;
}

export function useIndividualHandling(onRefresh:()=>void,locale:Locale="vi") {
  const [operation,setOperation]=useState<{item:AlertItem;action:HandlingAction}>();
  const [drafts,setDrafts]=useState<Record<string,string>>({});
  const close=()=>{setOperation(undefined);onRefresh();};
  return {handle:(item:AlertItem,action:HandlingAction)=>{
    if(item.handling_status==="new"||item.handling_status==="acknowledged")setOperation({item,action});
  },confirmation:operation&&<HandlingConfirmation key={alertKey(operation.item)} item={operation.item} action={operation.action} locale={locale}
    draft={drafts[alertKey(operation.item)]??""} onDraft={value=>setDrafts(previous=>({...previous,[alertKey(operation.item)]:value}))} onClose={close} onDone={close}/>};
}

export function IndividualDeleteConfirmation({id,revision,onClose,onDone,locale="vi"}: {id:string;revision:number;onClose:()=>void;onDone:()=>void;locale?:Locale}) {
  const t=(vi:string,en:string)=>locale==="vi"?vi:en;
  const [busy,setBusy]=useState(false),[mode,setMode]=useState<"ready"|"uncertain"|"blocked">("ready"),[message,setMessage]=useState("");
  const pending=useRef(false),controller=useRef<AbortController|undefined>(undefined);
  useEffect(()=>()=>controller.current?.abort(),[]);
  async function perform(check:boolean) {
    if(pending.current)return;
    const abort=new AbortController();controller.current=abort;pending.current=true;setBusy(true);setMessage("");
    try {
      if(check){
        const latest=await apiClient.getEvent(id,abort.signal);
        if(abort.signal.aborted)return;
        if(latest.hidden)onDone();
        else if(latest.revision!==revision){setMode("blocked");setMessage(t("Sự kiện đã thay đổi. Đóng và tải lại trước khi xóa.","The alert changed. Close and reload before deleting."));}
        else{setMode("ready");setMessage(t("Sự kiện vẫn hiển thị. Kiểm tra rồi xác nhận lại nếu muốn.","The alert is still visible. Review and confirm again if needed."));}
      } else {await apiClient.deleteEvent(id,revision,abort.signal);if(!abort.signal.aborted)onDone();}
    } catch(error){
      if(abort.signal.aborted)return;
      if(check&&error instanceof ApiError&&error.status===404)onDone();
      else if(error instanceof ApiError&&error.status<500){setMode("blocked");setMessage(t("Không thể xóa. Đóng và tải lại để kiểm tra trạng thái và quyền.","Cannot delete. Close and reload to check status and permissions."));}
      else{setMode("uncertain");setMessage(t("Chưa xác nhận kết quả xóa. Kiểm tra trạng thái trước khi gửi lại.","Deletion result is uncertain. Check the status before sending again."));}
    } finally{if(!abort.signal.aborted){pending.current=false;setBusy(false);}}
  }
  return <ConfirmationFrame title={t("Xóa cảnh báo này?","Delete this alert?")} busy={busy} onClose={onClose}>
    <p>{t("Chỉ cảnh báo đang chọn bị ẩn. Lịch sử xử lý, ảnh và clip được giữ lại.","Only the selected alert will be hidden. Its audit, images and clips are retained.")}</p>
    <p className="alert-confirm-status" role={message?"alert":"status"} aria-live="polite">{message||(busy?t("Đang xử lý…","Working…"):t("Chỉ xóa cảnh báo đã xử lý, không còn hiện diện mới.","Deletion requires a handled alert without recent active presence."))}</p>
    <div className="alert-confirm-actions"><button data-cancel type="button" disabled={busy} className="secondary-button" onClick={onClose}>{t("Hủy","Cancel")}</button>
      {mode==="uncertain"?<button type="button" disabled={busy} onClick={()=>void perform(true)}>{t("Kiểm tra trạng thái","Check status")}</button>
        :<button type="button" className="danger-button" disabled={busy||mode==="blocked"} onClick={()=>void perform(false)}>{t("Xác nhận xóa","Confirm deletion")}</button>}</div>
  </ConfirmationFrame>;
}
