import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { ApiError, apiClient, type CameraSummary } from "../api/client";
import { IndividualAlertDetail } from "../alerts/IndividualAlertDetail";
import { IndividualAlertList, individualAlertHref } from "../alerts/IndividualAlertList";
import { useIndividualHandling } from "../alerts/IndividualAlertActions";
import { IndividualAttentionControls } from "../alerts/IndividualAttentionControls";
import { useIndividualAttention } from "../alerts/useIndividualAttention";
import { alertKey, type AlertItem, type AlertFilters } from "../alerts/individualTypes";
import type { AlertChip } from "../alerts/types";
import { useAlerts } from "../alerts/useAlerts";
import { useAuth } from "../auth/AuthContext";
import { behaviorNames, enableBehaviors, visibleBehaviorKinds } from "../behaviors/types";
import { TrashIcon } from "../components/Icons";
import { alertEventLabels } from "../i18n/alertMessages";
import { eventMessages } from "../i18n/eventMessages";
import { liveMessages } from "../i18n/liveMessages";
import { formatStorageBytes, storageMessages } from "../i18n/storageMessages";
import { useLocale } from "../i18n/LocaleContext";

const STREAM_PILL_LABELS = {
  connected: { vi: "Live", en: "Live" },
  connecting: { vi: "Đang nối", en: "Sync" },
  reconnecting: { vi: "Thử lại", en: "Retry" },
  stopped: { vi: "Tạm dừng", en: "Paused" }
} as const;
import { recordName } from "./displayIdentity";

type Subject = Pick<AlertItem, "subject_type" | "subject_id">;

function LegacyGroupLink({id, onSelect}: {id: string; onSelect: (subject: Subject) => void}) {
  const {locale} = useLocale();
  const [items, setItems] = useState<Array<{event_id: string; started_at: string}>>([]);
  const [failed, setFailed] = useState(false);
  const [cursor, setCursor] = useState<string|null>(null);
  const [after, setAfter] = useState<string|null>(null);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const controller = new AbortController(); setFailed(false);
    void apiClient.listEventGroupOccurrences(id, after, controller.signal).then(page => {
      if (!controller.signal.aborted) {
        setItems(previous => after ? [...new Map([...previous, ...page.items].map(item => [item.event_id, item])).values()] : page.items);
        setCursor(page.next_cursor);
      }
    }).catch(() => { if (!controller.signal.aborted) setFailed(true); });
    return () => controller.abort();
  }, [id, after, attempt]);
  return <aside className="legacy-alert-link">
    <p>{locale === "vi" ? "Đây là liên kết nhóm cũ. Chọn đúng sự kiện để xem; hệ thống hiện xử lý từng sự kiện riêng." : "This is a legacy group link. Select an individual event to view or handle."}</p>
    {failed ? <p role="alert">{locale === "vi" ? "Không tải được liên kết cũ hoặc lịch sử đã được dọn." : "The legacy link is unavailable or its history was cleared."}
      <button type="button" onClick={() => setAttempt(value => value + 1)}>{locale === "vi" ? "Thử lại" : "Retry"}</button></p>
      : <ul>{items.map(item => <li key={item.event_id}><button type="button"
        onClick={() => onSelect({subject_type: "security_event", subject_id: item.event_id})}>
        SK-{item.event_id.slice(0, 8)} · {new Date(item.started_at).toLocaleString(locale, {timeZone: "Asia/Saigon"})}
      </button></li>)}</ul>}
    {cursor && <button type="button" onClick={() => setAfter(cursor)}>{locale === "vi" ? "Xem thêm" : "More"}</button>}
  </aside>;
}

export function IndividualEventsPage() {
  const {locale, text: shell} = useLocale();
  const text = eventMessages[locale], live = liveMessages[locale];
  const {user} = useAuth();
  const params = new URLSearchParams(window.location.search);
  const source = enableBehaviors ? "all" : "security_event";
  const [cameraId, setCameraId] = useState("");
  const [kind, setKind] = useState<AlertFilters["kind"]>();
  const [chip, setChip] = useState<AlertChip>("pending");
  const [cameras, setCameras] = useState<CameraSummary[]>([]);
  const [cameraFailed, setCameraFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [selected, setSelected] = useState<Subject|undefined>(() => {
    const eventId = params.get("event");
    const occurrenceId = enableBehaviors ? params.get("occurrence") : null;
    if (eventId) return {subject_type: "security_event", subject_id: eventId};
    if (occurrenceId) return {subject_type: "behavior_occurrence", subject_id: occurrenceId};
    return undefined;
  });
  const [removed, setRemoved] = useState<Set<string>>(() => new Set());
  const [deleteAllEnabled, setDeleteAllEnabled] = useState(false);
  const [showDeleteAll, setShowDeleteAll] = useState(false);
  const [deleteAllPassword, setDeleteAllPassword] = useState("");
  const [deleteAllBusy, setDeleteAllBusy] = useState(false);
  const [deleteAllError, setDeleteAllError] = useState("");
  const [deleteAllBanner, setDeleteAllBanner] = useState("");
  const deleteAllInputRef = useRef<HTMLInputElement>(null);
  const storageText = storageMessages[locale];
  const feed = useAlerts({source, chip, ...(cameraId ? {camera_id: cameraId} : {}), ...(kind ? {kind} : {})});
  const handling = useIndividualHandling(feed.refresh, locale);
  const attention = useIndividualAttention();
  const items = useMemo(() => feed.items?.filter(item => !removed.has(alertKey(item))), [feed.items, removed]);
  const open = useCallback((item: Subject) => {
    setSelected(item);
    window.history.replaceState(window.history.state, "", individualAlertHref(item));
  }, []);
  useEffect(() => {
    if (user?.role !== "admin") {
      setDeleteAllEnabled(false);
      return;
    }
    const controller = new AbortController();
    void apiClient.getStorageUiFlags(controller.signal)
      .then(flags => { if (!controller.signal.aborted) setDeleteAllEnabled(Boolean(flags.delete_all_enabled)); })
      .catch(() => { if (!controller.signal.aborted) setDeleteAllEnabled(false); });
    return () => controller.abort();
  }, [user?.role]);
  useEffect(() => {
    if (showDeleteAll) {
      deleteAllInputRef.current?.focus();
    }
  }, [showDeleteAll]);
  async function confirmDeleteAll() {
    if (!deleteAllPassword) {
      setDeleteAllError(storageText.deleteAllPasswordRequired);
      return;
    }
    setDeleteAllBusy(true);
    setDeleteAllError("");
    try {
      const result = await apiClient.deleteAllHistory(deleteAllPassword);
      setShowDeleteAll(false);
      setDeleteAllPassword("");
      setSelected(undefined);
      setRemoved(new Set());
      setDeleteAllBanner(storageText.deleteAllDone(result.deleted_events, result.deleted_behavior_occurrences, formatStorageBytes(result.freed_bytes)));
      feed.refresh();
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        setDeleteAllError(storageText.invalidPassword);
      } else if (error instanceof ApiError && error.status === 409) {
        setDeleteAllError(storageText.deleteAllDisabledError);
      } else {
        setDeleteAllError(storageText.cleanupFailed);
      }
    } finally {
      setDeleteAllBusy(false);
    }
  }
  useEffect(() => {
    const controller = new AbortController(); setCameraFailed(false);
    void apiClient.listCameras(controller.signal).then(value => { if (!controller.signal.aborted) setCameras(value); })
      .catch(() => { if (!controller.signal.aborted) setCameraFailed(true); });
    return () => controller.abort();
  }, [attempt]);
  useEffect(() => {
    if (!selected && items?.length && !params.get("group")) setSelected(items[0]);
  }, [selected, items]);
  const changeScope = () => { setSelected(undefined); setRemoved(new Set()); };
  const selectedKey = selected && alertKey(selected);
  const remove = useCallback((key: string) => {
    setRemoved(previous => new Set(previous).add(key));
    setSelected(current => current && alertKey(current) === key ? undefined : current);
    feed.refresh();
  }, [feed.refresh]);
  return <section className="page-section grouped-events-page">
      <h1>{shell.events}</h1>
      <div className="alert-page-filters">
        <label>{live.camera}<select value={cameraId} onChange={event => {changeScope(); setCameraId(event.target.value);}}>
          <option value="">{text.allCameras}</option>{cameras.map(camera => <option key={camera.public_id} value={camera.public_id}>{recordName(camera.name, camera.public_id, live.camera)}</option>)}
        </select></label>
        <label>{text.eventType}<select value={kind ?? ""} onChange={event => {changeScope(); setKind((event.target.value || undefined) as AlertFilters["kind"]);}}>
          <option value="">{text.allTypes}</option>
          {Object.entries(alertEventLabels[locale]).map(([value,label]) => <option key={value} value={value}>{label}</option>)}
          {enableBehaviors && visibleBehaviorKinds.map(value => <option key={value} value={value}>{behaviorNames[locale][value]}</option>)}
        </select></label>
        <span className="status-pill alert-stream-state" role="status" aria-label={text[feed.stream]} data-tooltip={text[feed.stream]} title={text[feed.stream]}><span className="status-pill-dot" aria-hidden="true" /><span>{STREAM_PILL_LABELS[feed.stream][locale]}</span></span>
        <IndividualAttentionControls attention={attention} locale={locale} onOpen={signal => {
          if (source === "all" || signal.item.subject_type === source) open(signal.item);
          else window.location.assign(individualAlertHref(signal.item));
        }}/>
        {user?.role === "admin" && deleteAllEnabled && (
          <button type="button" className="danger-button icon-label-button" onClick={() => {
            setDeleteAllError("");
            setDeleteAllPassword("");
            setShowDeleteAll(true);
          }}>
            <TrashIcon size={14} />
            <span>{storageText.deleteAllButton}</span>
          </button>
        )}
        {cameraFailed && <p role="alert">{text.cameraFilterError} <button type="button" onClick={() => setAttempt(value => value + 1)}>{text.retryCameras}</button></p>}
      </div>
      {deleteAllBanner && <p role="status" className="storage-banner-ok">{deleteAllBanner}</p>}
      {params.get("group") && <LegacyGroupLink id={params.get("group")!} onSelect={open}/>}
      <div className="alert-workspace">
        <IndividualAlertList feed={{...feed, items}} chip={chip} onChip={value => {setChip(value);setSelected(undefined);}}
          onOpen={open} selected={selectedKey} onHandle={handling.handle} locale={locale}
          scopeKey={`${source}:${cameraId}:${kind ?? ""}`} scopeLabel={cameraId ? recordName(cameras.find(camera => camera.public_id === cameraId)?.name, cameraId, live.camera) : text.allCameras}
          attentionKeys={new Set(Object.values(attention.pulses).map(signal => alertKey(signal.item)))}/>
        {selected ? <IndividualAlertDetail key={selectedKey} subject={selected} version={feed.version} onRefresh={feed.refresh}
          locale={locale} allowDelete={user?.role === "admin" && chip === "closed"}
          onRemoved={remove} knownIds={items?.map(item => item.subject_id)}/>
          : <section className="alert-detail-panel alert-detail-empty"><p>{locale === "vi" ? "Chọn một cảnh báo để xem chi tiết." : "Select an alert to view details."}</p></section>}
      </div>
      {handling.confirmation}
      {showDeleteAll && createPortal(
        <div className="alert-modal-shade">
          <div className="alert-confirmation" role="dialog" aria-modal="true" aria-labelledby="delete-all-modal-title"
            onKeyDown={event => { if (event.key === "Escape" && !deleteAllBusy) { setShowDeleteAll(false); setDeleteAllPassword(""); } }}>
            <h2 id="delete-all-modal-title">{storageText.deleteAllDialogTitle}</h2>
            <p>{storageText.deleteAllDialogWarn}</p>
            <form onSubmit={event => { event.preventDefault(); void confirmDeleteAll(); }}>
              <label className="storage-password-field">
                <span>{storageText.adminPasswordLabel}</span>
                <input
                  ref={deleteAllInputRef}
                  type="password"
                  value={deleteAllPassword}
                  placeholder={storageText.adminPasswordPlaceholder}
                  autoComplete="current-password"
                  disabled={deleteAllBusy}
                  onChange={event => setDeleteAllPassword(event.target.value)}
                />
              </label>
              {deleteAllError && <p className="alert-confirm-status" role="alert">{deleteAllError}</p>}
              <div className="alert-confirm-actions">
                <button type="button" className="secondary-button" disabled={deleteAllBusy} onClick={() => { setShowDeleteAll(false); setDeleteAllPassword(""); }}>{storageText.cancel}</button>
                <button type="submit" className="danger-button" disabled={deleteAllBusy}>{deleteAllBusy ? storageText.busy : storageText.deleteAllConfirmButton}</button>
              </div>
            </form>
          </div>
        </div>,
        document.body,
      )}
    </section>;
}
