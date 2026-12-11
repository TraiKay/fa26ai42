import { useEffect,useRef,useState } from "react";
import { ApiError,apiClient,type EffectiveConfig,type ConfigRevision } from "../api/client";
import { alertEventLabels, alertRiskLabels } from "../i18n/alertMessages";
import { useLocale } from "../i18n/LocaleContext";
import { settingsMessages } from "../i18n/settingsMessages";
import type { EventType, RiskLevel } from "./types";

type Levels=Record<EventType,RiskLevel>;
export function SeveritySettings({onSaved}:{onSaved:(revision:ConfigRevision)=>void}) {
  const { locale } = useLocale();
  const text = settingsMessages[locale].severity;
  const eventLabels = alertEventLabels[locale];
  const riskLabels = alertRiskLabels[locale];
  const [source,setSource]=useState<EffectiveConfig>();
  const [levels,setLevels]=useState<Levels>();
  const [attempt,setAttempt]=useState(0);
  const [error,setError]=useState<"loadFailed"|"conflict"|"uncertain">();
  const [saved,setSaved]=useState<number>();
  const [saving,setSaving]=useState(false);
  const [stale,setStale]=useState(false);
  const pending=useRef<AbortController|null>(null);
  useEffect(()=>{
    const controller=new AbortController();setSource(undefined);setLevels(undefined);setError(undefined);setStale(false);setSaved(undefined);
    void apiClient.getEffectiveConfig(controller.signal).then(item=>{
      if(controller.signal.aborted) return;
      const risk=item.effective_config.risk as {levels_by_event_type:Levels};
      setSource(item);setLevels({...risk.levels_by_event_type});
    }).catch(()=>{if(!controller.signal.aborted) setError("loadFailed");});
    return ()=>{controller.abort();pending.current?.abort();};
  },[attempt]);
  async function save() {
    const controller=new AbortController();pending.current=controller;setSaving(true);setError(undefined);setSaved(undefined);
    try {
      const config={...source!.active_override,risk:{...(source!.active_override.risk as object),levels_by_event_type:levels}};
      const ver = (source!.config_version as string) === "3.1.0" ? "3.1.0" : source!.config_version === "3.0.0" ? "3.0.0" : "2.0.0";
      const created=await apiClient.createConfigRevisionV2({scope:"global",scope_public_id:null},config,source!.current_revision,controller.signal,ver as "2.0.0"|"3.0.0");
      if(!controller.signal.aborted) {
        setSource({...source!,current_revision:created.revision,active_override:config});
        setSaved(created.revision);onSaved(created);
      }
    } catch(caught) {
      if(!controller.signal.aborted) {setStale(true);setError(caught instanceof ApiError && caught.status===409 ? "conflict" : "uncertain");}
    } finally {if(!controller.signal.aborted) setSaving(false);}
  }
  return <section className="severity-settings" aria-label={text.title}>
    <header className="alert-subheading"><div><h2>{text.title}</h2><p>{text.scope}</p></div>
      <button type="button" className="secondary-button" disabled={saving} onClick={()=>setAttempt(value=>value+1)}>{text.reload}</button></header>
    {!source && !error && <p role="status">{text.loading}</p>}
    {levels && <fieldset disabled={saving||stale}><legend>{text.select}</legend><div className="severity-fields">
      {(Object.keys(eventLabels) as EventType[]).map(type=><label key={type}>{eventLabels[type]}
        <select aria-label={text.levelLabel(eventLabels[type])} value={levels[type]} onChange={event=>{setLevels({...levels,[type]:event.target.value as RiskLevel});setSaved(undefined);}}>
          {(Object.keys(riskLabels) as RiskLevel[]).map(level=><option key={level} value={level}>{riskLabels[level]}</option>)}
        </select></label>)}
    </div></fieldset>}
    {error && <p role="alert">{text[error]}</p>}{saved !== undefined && <p role="status">{text.saved(saved)}</p>}
    {source && <><p className="muted">{text.revisionInfo(source.current_revision)}</p>
      <button className="primary-button" type="button" disabled={saving||stale} onClick={()=>void save()}>{saving ? text.saving : text.save}</button></>}
  </section>;
}
