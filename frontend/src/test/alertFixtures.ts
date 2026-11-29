import type { GroupCounts, GroupDetail } from "../alerts/types";

export function groupFixture(id="group-a"): GroupDetail {
  return {
    group_id:id,requested_group_id:id,revision:4,camera_id:"camera-a",camera_name:"CAM 05 · Sân trước",
    roi_id:"roi-a",roi_name:"Vùng cổng",event_type:"intrusion",risk_level:"HIGH",
    event_count:100,pending_count:100,handling_counts:{new:100,acknowledged:0,resolved:0,dismissed:0,false_alarm:0},
    active_count:0,fresh_active_count:0,ongoing_risk_level:null,first_started_at:"2026-11-25T10:00:00Z",
    last_started_at:"2026-11-25T12:00:00Z",today_event_count:100,representative_event_id:"event-a",evidence:null,
    representative_event:{event_id:"event-a",camera_id:"camera-a",roi_id:"roi-a",canonical_track_id:"session:8",
      event_type:"intrusion",status:"ended",handling_status:"new",handling_note:null,object_class:"person",
      risk_score:70,risk_level:"HIGH",started_at:"2026-11-25T12:00:00Z",snapshot_path:null,clip_path:null}
  };
}
export function countsFixture(): GroupCounts {
  return {as_of:"2026-11-25T12:00:00Z",timezone:"Asia/Saigon",today_start:"2026-11-24T17:00:00Z",today_end:"2026-11-25T17:00:00Z",
    pending:{group_count:18,event_count:137},high:{group_count:12,event_count:120},today:{group_count:20,event_count:142},
    closed:{group_count:2,event_count:5},ongoing:{group_count:0,event_count:0},top_ongoing_group_id:null};
}

