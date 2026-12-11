import { useCallback,useEffect, useMemo, useRef, useState, type FormEvent,type SetStateAction } from "react";

import {
  apiClient, ApiError, type CameraSummary, type ConfigOverrides, type ConfigRevision, type ConfigScope, type ConfigTarget
} from "../api/client";
import { buildOverrides, configSections, fieldValue } from "./configFields";
import { SeveritySettings } from "../alerts/SeveritySettings";
import { configFieldLabel, configSectionLabel, configValidationText } from "../i18n/configPresentation";
import { eventMessages } from "../i18n/eventMessages";
import { liveMessages } from "../i18n/liveMessages";
import { useLocale } from "../i18n/LocaleContext";
import { settingsMessages } from "../i18n/settingsMessages";

type Field = (typeof configSections)[number]["fields"][number];
type ConfigError =
  | { key: "emptyNumber"; field: Field }
  | { key: "validation"; message: string }
  | { key: "conflictReview" | "conflict" | "saveFailed" };
import { BehaviorSettings } from "../behaviors/BehaviorSettings";
import { enableBehaviors } from "../behaviors/types";

const revisionListLimit = 500;
const loadRevisions = (_key: string, signal: AbortSignal) => apiClient.listConfigRevisions(signal);
const loadCameras = (_key: string, signal: AbortSignal) => apiClient.listCameras(signal);
const loadRois = (key: string, signal: AbortSignal) => apiClient.listCameraRois(key, signal);

function useRows<T>(load: (key: string, signal: AbortSignal) => Promise<T[]>, key = "") {
  const [rows, setRowsState] = useState<T[] | null | false>(null);
  const pending=useRef<AbortController|null>(null);
  const setRows=useCallback((value:SetStateAction<T[]|null|false>)=>{pending.current?.abort();setRowsState(value);},[]);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    pending.current=controller;
    const { signal } = controller;
    void load(key, signal).then((result) => {
      if (!signal.aborted) setRowsState(result);
    }).catch(() => {
      if (!signal.aborted) setRowsState(false);
    });
    return () => controller.abort();
  }, [load, key, attempt]);
  return { rows, setRows, reload: () => {
    setRows(null);
    setAttempt((current) => current + 1);
  } };
}

function TargetSelect({ label, load, parentId, value, disabled, onChange }: {
  label: string;
  load: (key: string, signal: AbortSignal) => Promise<CameraSummary[]>;
  parentId?: string;
  value: string;
  disabled: boolean;
  onChange: (id: string) => void;
}) {
  const { locale } = useLocale();
  const text = settingsMessages[locale].config;
  const name = label.toLowerCase();
  const { rows, reload } = useRows(load, parentId);
  if (rows === null) return <p role="status">{text.targetLoading} {name}…</p>;
  if (rows === false) return <p role="alert">
    {text.targetError} {name}.{" "}
    <button type="button" className="secondary-button" onClick={reload}>{liveMessages[locale].retry}</button>
  </p>;
  if (rows.length === 0) return <p>{text.noTarget} {name}.</p>;
  return <label>{label}
    <select value={value} disabled={disabled} onChange={(event) => onChange(event.target.value)}>
      <option value="">{text.chooseTarget} {name}</option>
      {rows.map((row) => <option key={row.public_id} value={row.public_id}>{row.name}</option>)}
    </select>
  </label>;
}

function matchesTarget(revision: ConfigRevision, target: ConfigTarget) {
  return revision.scope === target.scope && revision.scope_public_id === target.scope_public_id;
}

function ConfigEditor({ target, cameraId, revisions, busy, setBusy, onSaved, onReload }: {
  target: ConfigTarget;
  cameraId: string;
  revisions: ConfigRevision[];
  busy: boolean;
  setBusy: (busy: boolean) => void;
  onSaved: (rows: ConfigRevision[]) => void;
  onReload: () => void;
}) {
  const { locale } = useLocale();
  const text = settingsMessages[locale].config;
  const history = revisions.filter((revision) => matchesTarget(revision, target));
  const active = history.find((revision) => revision.is_active);
  const base = active?.config ?? {};
  const [changes, setChanges] = useState<Record<string, string>>({});
  const [error, setError] = useState<ConfigError>();
  const [stale, setStale] = useState(false);
  const [saved, setSaved] = useState(false);
  const request = useRef<AbortController>(null);
  const [effective, setEffective] = useState<ConfigOverrides | null>(null);
  const [configVersion, setConfigVersion] = useState<"2.0.0"|"3.0.0"|"3.1.0">("2.0.0");
  const [loading, setLoading] = useState(true);
  const [effectiveError, setEffectiveError] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const cameraRevision = revisions.find(revision => revision.is_active && revision.scope === "camera" && revision.scope_public_id === cameraId);
  const incomplete = revisions.length >= revisionListLimit && (active === undefined || (target.scope === "roi" && cameraRevision === undefined));
  const dirty = Object.keys(changes).length !== 0;
  const sections = configSections.map(section => ({...section, fields: section.fields.filter(field =>
    !field.path.startsWith("risk.") && (target.scope !== "roi" || /^(rules|timing|media)\./.test(field.path)))}));
  function initialValue(field: Field) {
    return fieldValue(base, field) || (target.scope === "roi" && cameraRevision ? fieldValue(cameraRevision.config, field) : "")
      || fieldValue(effective!, field);
  }
  const missingValues = effective !== null && sections.some(section => section.fields.some(field => initialValue(field) === ""));

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);setEffectiveError(false);
    void apiClient.getEffectiveConfig(controller.signal).then(result => {
      if (!controller.signal.aborted) {setEffective(result.effective_config);setConfigVersion((result.config_version as string) === "3.1.0" ? "3.1.0" : result.config_version === "3.0.0" ? "3.0.0" : "2.0.0");setLoading(false);}
    }).catch(() => {
      if (!controller.signal.aborted) {setEffectiveError(true);setLoading(false);}
    });
    return () => controller.abort();
  }, [revisions, attempt]);

  useEffect(() => () => request.current?.abort(), []);

  function change(path: string, initial: string, value: string) {
    setChanges((current) => {
      const next = { ...current };
      if (initial === value) delete next[path];
      else next[path] = value;
      return next;
    });
    setSaved(false);
  }

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy || stale || loading || !dirty) return;
    const emptyField = sections.flatMap(section => section.fields).find(field => changes[field.path] === "");
    if (emptyField) {setError({key:"emptyNumber",field:emptyField});return;}
    const result = buildOverrides(base, changes);
    if ("error" in result) {
      setError({key:"validation",message:result.error});
      return;
    }
    const controller = new AbortController();
    request.current = controller;
    const { signal } = controller;
    setBusy(true);
    setError(undefined);
    try {
      const latest = await apiClient.listConfigRevisions(signal);
      if (signal.aborted) return;
      const current = latest.find((item) => item.is_active && matchesTarget(item, target));
      if ((latest.length >= revisionListLimit && current === undefined) ||
          current?.revision !== active?.revision || current?.checksum !== active?.checksum) {
        setError({key:"conflictReview"});
        setStale(true);
        return;
      }
      const submitVersion = active?.config_version === "3.1.0" || configVersion === "3.1.0" ? "3.1.0" : configVersion;
      const created = await apiClient.createConfigRevisionV2(target, result.config, active?.revision ?? 0, signal, submitVersion as "2.0.0"|"3.0.0");
      if (signal.aborted) return;
      onSaved([created, ...latest.map((item) =>
        item.is_active && matchesTarget(item, target) ? { ...item, is_active: false } : item
      )].slice(0, revisionListLimit));
      setChanges({});
      setSaved(true);
    } catch (caught) {
      if (signal.aborted) return;
      if (caught instanceof ApiError && caught.status === 409) {
        setError({key:"conflict"});
        setStale(true);
      } else {
        setError({key:"saveFailed"});
      }
    } finally {
      if (!signal.aborted) setBusy(false);
    }
  }

  return <>
    <h2>{text.history}</h2>
    {history.length === 0 ? <p>{text.historyEmpty}</p> : (
      <ul aria-label={text.revisionList}>
        {history.map((item) => (
          <li key={item.revision}>
            Revision {item.revision} · {item.is_active ? text.active : text.superseded} · {text.version} {item.config_version}
          </li>
        ))}
      </ul>
    )}
    <button type="button" className="secondary-button" disabled={busy} onClick={onReload}>{text.reload}</button>
    {loading && effective === null && <p role="status">{text.effectiveLoading}</p>}
    {(effectiveError || missingValues) && <p role="alert">{text.effectiveFailed}{" "}
      <button type="button" className="secondary-button" onClick={() => setAttempt(current => current + 1)}>{text.retryValues}</button>
    </p>}
    {incomplete ? <p role="alert">{text.historyLimit}</p> : effective && !effectiveError && !missingValues && (
      <form className="camera-editor config-editor" aria-label={text.form} noValidate onSubmit={(event) => void save(event)}>
        <h2>{text.values}</h2>
        <p>{text.valueHelp}</p>
        <fieldset disabled={busy || stale || loading}>
          <legend>{text.parameters}</legend>
          {sections.map(({ label, fields }, index) => (
            <details key={label} open={index === 0}>
              <summary>{configSectionLabel(label, locale)}</summary>
              <div className="config-fields">
                {fields.map((field) => {
                  const initial = initialValue(field);
                  const value = changes[field.path] ?? initial;
                  return <label key={field.path}>{configFieldLabel(field, locale)}
                    {field.kind === "number" ?
                      <input type="number" value={value} min={field.min} max={field.max}
                        step={field.integer ? 1 : "any"} required
                        onChange={(event) => change(field.path, initial, event.target.value)} /> :
                      <select value={value} onChange={(event) => change(field.path, initial, event.target.value)}>
                        <option value="true">{text.on}</option>
                        <option value="false">{text.off}</option>
                      </select>}
                  </label>;
                })}
              </div>
            </details>
          ))}
        </fieldset>
        {error && <p role="alert">{error.key === "emptyNumber" ? text.emptyNumber(configFieldLabel(error.field, locale))
          : error.key === "validation" ? configValidationText(error.message, locale) : text[error.key]}</p>}
        {saved && <p role="status">{text.saved}</p>}
        <div className="event-actions">
          <button type="submit" className="primary-button" disabled={busy || stale || loading || !dirty}>{text.save}</button>
        </div>
      </form>
    )}
  </>;
}

export function ConfigAdminPage() {
  const { locale } = useLocale();
  const { config: text, common } = settingsMessages[locale];
  const liveText = liveMessages[locale];
  const zoneLabel = eventMessages[locale].roi;
  const { rows: revisions, setRows, reload } = useRows(loadRevisions);
  const [scope, setScope] = useState<ConfigScope>("global");
  const [cameraId, setCameraId] = useState("");
  const [roiId, setRoiId] = useState("");
  const [busy, setBusy] = useState(false);
  const targetId = scope === "camera" ? cameraId : roiId;
  const behaviorTarget = useMemo(() => ({scope,scope_public_id:scope === "global" ? null : targetId || null}),[scope,targetId]);

  return <section className="page-section">
    <p className="eyebrow">{common.admin}</p>
    <h1>{text.title}</h1>
    <p>{text.storageInfo}</p>
    {scope === "global" && <SeveritySettings onSaved={created=>setRows(previous=>[created,...(previous || []).map(item=>item.scope === "global" && item.is_active ? {...item,is_active:false} : item)])}/>}
    <div className="live-camera-controls">
      <label>{text.scope}
        <select value={scope} disabled={busy} onChange={(event) => {
          setScope(event.target.value as ConfigScope);
          setCameraId("");
          setRoiId("");
        }}>
          <option value="global">{text.global}</option>
          <option value="camera">{liveText.camera}</option>
          <option value="roi">{zoneLabel}</option>
        </select>
      </label>
      {scope !== "global" && <TargetSelect label={liveText.camera} load={loadCameras} value={cameraId} disabled={busy}
        onChange={(id) => { setCameraId(id); setRoiId(""); }} />}
      {scope === "roi" && cameraId && <TargetSelect key={cameraId} label={zoneLabel} load={loadRois}
        parentId={cameraId} value={roiId} disabled={busy} onChange={setRoiId} />}
    </div>
    {enableBehaviors && (scope === "global" || targetId) && <BehaviorSettings key={`behavior:${scope}:${targetId}`} target={behaviorTarget} onSaved={reload}/>}
    {revisions === null && <p role="status">{text.revisionsLoading}</p>}
    {revisions === false && <p role="alert">
      {text.revisionsError}{" "}
      <button type="button" className="secondary-button" onClick={reload}>{liveText.retry}</button>
    </p>}
    {revisions && (scope === "global" || targetId) && <ConfigEditor key={`${scope}:${targetId}`}
      target={{ scope, scope_public_id: targetId || null }} cameraId={cameraId} revisions={revisions} busy={busy} setBusy={setBusy}
      onSaved={setRows} onReload={reload} />}
  </section>;
}
