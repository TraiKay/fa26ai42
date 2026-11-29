import {useEffect, useState} from "react";

import {apiClient, type AlertChannel, type ConfigTarget, type ManagedCamera, type ManagedRoi} from "../api/client";
import {behaviorKinds, behaviorNames, type BehaviorConfig, type BehaviorEffective} from "./types";

type Section = [string, string, Array<[string, string]>];
const cameraSections: Section[] = [
  ["tracking","Nối lại ID",[["recovery_seconds","Thời gian tìm lại (giây)"],["recovery_distance_ratio","Tỷ lệ khoảng cách tìm lại"]]],
  ["presence","Hiện diện lâu",[["enabled","Bật hiện diện lâu"],["threshold_seconds","Thời gian hiện diện (giây)"]]],
  ["roi_loitering","Lảng vảng trong ROI",[["enabled","Bật lảng vảng ROI"]]],
  ["gathering","Tụ tập",[["enabled","Bật tụ tập"],["threshold_seconds","Thời gian nhóm đứng lại (giây)"],
    ["max_group_span_ratio","Tỷ lệ độ rộng nhóm"],["max_motion_ratio","Tỷ lệ mức dịch chuyển"],["motion_window_seconds","Cửa sổ kiểm tra (giây)"]]],
  ["timing","Khoảng mất dấu",[["max_observation_gap_seconds","Khoảng quan sát tối đa (giây)"],["missing_grace_seconds","Thời gian chờ (giây)"]]],
];
const motoSection: Section = ["near_moto","Người ở gần xe",[["enabled","Bật luật gần xe"],["distance_ratio","Tỷ lệ khoảng cách gần xe"],
  ["confirm_seconds","Thời gian ở gần (giây)"],["parked_seconds","Thời gian xe đứng (giây)"],["max_motion_ratio","Tỷ lệ xe dịch chuyển"]]];
const evidenceSection: Section = ["evidence","Bằng chứng",[["max_clip_seconds","Giới hạn clip (giây)"],
  ["pre_trigger_seconds","Trước khi đánh dấu (giây)"],["post_trigger_seconds","Sau khi đánh dấu (giây)"]]];
interface Schedule {days:number[];start:string;end:string}

function Editor({target,onSaved}: {target:ConfigTarget;onSaved:()=>void}) {
  const [loaded,setLoaded]=useState<BehaviorEffective>();
  const [configVersion,setConfigVersion]=useState<"2.1.0"|"3.0.0">("2.1.0");
  const [changes,setChanges]=useState<BehaviorConfig>({});
  const [channels,setChannels]=useState<AlertChannel[]>([]);
  const [state,setState]=useState<"loading"|"ready"|"saving"|"error">("loading");
  const [status,setStatus]=useState("");
  const [revision,setRevision]=useState(0);
  useEffect(()=>{
    const controller=new AbortController();
    setState("loading");
    void Promise.all([apiClient.getBehaviorConfig(target,controller.signal),apiClient.getEffectiveConfig(controller.signal)]).then(([value,global])=>{
      if(!controller.signal.aborted){setLoaded(value);setConfigVersion(global.config_version === "3.0.0" ? "3.0.0" : "2.1.0");setChanges({});setState("ready");}
    }).catch(()=>{if(!controller.signal.aborted){setState("error");setStatus("Không tải được cấu hình hành vi.");}});
    if(target.scope==="global") void apiClient.listAlertChannels(controller.signal).then(setChannels).catch(()=>{});
    return ()=>controller.abort();
  },[target,revision]);
  const base=loaded?.effective_config;
  const section=(key:string)=>({...base?.[key] as BehaviorConfig,...changes[key] as BehaviorConfig});
  function change(group:string,key:string,value:unknown){
    const source=base?.[group] as BehaviorConfig|undefined;
    setChanges(previous=>{
      const nested={...previous[group] as BehaviorConfig};
      if(JSON.stringify(value)===JSON.stringify(source?.[key])) delete nested[key];
      else nested[key]=value;
      const next={...previous};
      if(Object.keys(nested).length) next[group]=nested; else delete next[group];
      return next;
    });
  }
  async function save(){
    if(!loaded || !Object.keys(changes).length) return;
    setState("saving");setStatus("");
    try {
      await apiClient.saveBehaviorConfig(target,changes,loaded.current_revision,new AbortController().signal,configVersion);
      setStatus("Đã lưu cấu hình hành vi.");onSaved();setRevision(value=>value+1);
    } catch(error) {
      setStatus(error instanceof Error ? error.message : "Không lưu được cấu hình.");setState("ready");
    }
  }
  if(state==="loading") return <p role="status">Đang tải cấu hình hành vi…</p>;
  if(state==="error" || !loaded) return <div><p role="alert">{status}</p><button type="button" onClick={()=>setRevision(value=>value+1)}>Tải lại cấu hình hành vi</button></div>;
  const sections=target.scope==="roi" ? [motoSection] : target.scope==="global" ? [...cameraSections,motoSection,evidenceSection] : cameraSections;
  const schedule=(section("near_moto").schedules ?? []) as Schedule[];
  const dateNames=["Hai","Ba","Tư","Năm","Sáu","Bảy","CN"];
  function changeWindow(index:number,value:Schedule){change("near_moto","schedules",schedule.map((slot,i)=>i===index ? value : slot));}
  return <form className="behavior-settings" onSubmit={event=>{event.preventDefault();void save();}}>
    <div role="status">{status}</div>
    <fieldset disabled={state==="saving"}>
      {sections.map(([group,title,fields])=><fieldset key={group}><legend>{title}</legend>{fields.map(([key,name])=>{
        const value=section(group)[key];
        return <label key={key}>{name}{typeof value==="boolean" ? <input type="checkbox" checked={value} onChange={event=>change(group,key,event.target.checked)}/>
          : <input type="number" required step="any" min="0" max={key.endsWith("_ratio")?1:86400}
            value={typeof value==="number" ? value : ""} onChange={event=>change(group,key,event.target.value ? Number(event.target.value) : null)}/>}</label>;
      })}</fieldset>)}
    </fieldset>
    {target.scope!=="camera" && <fieldset disabled={state==="saving"}><legend>Lịch gần xe theo giờ Việt Nam</legend>
      {schedule.map((row,index)=><fieldset key={index}><legend>Khung giờ {index+1}</legend>
        {dateNames.map((day,i)=><label key={day}>{day}<input type="checkbox" checked={row.days.includes(i+1)} onChange={event=>{
          changeWindow(index,{...row,days:event.target.checked ? [...row.days,i+1].sort() : row.days.filter(value=>value!==i+1)});
        }}/></label>)}
        <label>Bắt đầu<input type="time" required value={row.start} onChange={event=>changeWindow(index,{...row,start:event.target.value})}/></label>
        <label>Kết thúc<input type="time" required value={row.end} onChange={event=>changeWindow(index,{...row,end:event.target.value})}/></label>
        <button type="button" onClick={()=>change("near_moto","schedules",schedule.filter((_,i)=>i!==index))}>Bỏ khung giờ</button>
      </fieldset>)}
      <button type="button" disabled={schedule.length>=24} onClick={()=>change("near_moto","schedules",[...schedule,{days:[1,2,3,4,5,6,7],start:"23:00",end:"05:00"}])}>Thêm khung giờ</button>
    </fieldset>}
    {target.scope==="global" && <fieldset disabled={state==="saving"}><legend>Mức độ và kênh gửi</legend>
      {behaviorKinds.map(kind=><fieldset key={kind}><legend>{behaviorNames.vi[kind]}</legend>
        <label>Mức độ<select value={String(section("levels_by_kind")[kind])} onChange={event=>change("levels_by_kind",kind,event.target.value)}>
          <option value="LOW">Thấp</option><option value="MEDIUM">Trung bình</option><option value="HIGH">Cao</option><option value="CRITICAL">Nghiêm trọng</option>
        </select></label>
        {channels.map(channel=>{
          const chosen=(section("channels_by_kind")[kind] ?? []) as string[];
          return <label key={channel.public_id}>{channel.name}<input type="checkbox" checked={chosen.includes(channel.public_id)}
            onChange={event=>change("channels_by_kind",kind,event.target.checked ? [...chosen,channel.public_id] : chosen.filter(id=>id!==channel.public_id))}/></label>;
        })}
      </fieldset>)}
      <label>Chu kỳ cập nhật lịch sử (giây)<input type="number" min="1" max="60" required step="any"
        value={String(changes.history_update_seconds ?? base?.history_update_seconds ?? "")}
        onChange={event=>setChanges(value=>({...value,history_update_seconds:event.target.valueAsNumber}))}/></label>
    </fieldset>}
    <button type="submit" disabled={state==="saving" || !Object.keys(changes).length}>{state==="saving" ? "Đang lưu…" : "Lưu cấu hình hành vi"}</button>
    <button type="button" disabled={state==="saving"} onClick={()=>setRevision(value=>value+1)}>Tải lại cấu hình hành vi</button>
  </form>;
}

export function BehaviorSettings({target,onSaved}:{target:ConfigTarget;onSaved:()=>void}) {
  const [opened,setOpened]=useState(false);
  return <details onToggle={event=>setOpened(event.currentTarget.open)}>
    <summary>Cấu hình hành vi</summary>
    {opened&&<Editor target={target} onSaved={onSaved}/>}
  </details>;
}
