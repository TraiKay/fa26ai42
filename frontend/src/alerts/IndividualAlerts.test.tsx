import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { ApiError, apiClient, type SecurityEvent } from "../api/client";
import type { AlertCounts, AlertItem } from "./individualTypes";
import { alertKey } from "./individualTypes";
import { IndividualAlertList, individualAlertHref, itemObjectLabel } from "./IndividualAlertList";
import { IndividualAlertDetail } from "./IndividualAlertDetail";
import { IndividualDeleteConfirmation, useIndividualHandling } from "./IndividualAlertActions";

vi.mock("../auth/AuthContext",()=>({useAuth:()=>({user:{role:"admin"}})}));
const now="2026-11-29T12:00:00Z",eventId="e48982bd-1111-4111-8111-111111111111",cameraId="c1000000-1111-4111-8111-111111111111";
function fixture(extra:Partial<AlertItem>={}):AlertItem {return {subject_type:"security_event",subject_id:eventId,event_id:eventId,occurrence_id:null,camera_id:cameraId,camera_name:"CAM 01 · Cổng chính",roi_id:"roi-a",roi_name:"Vùng cổng",camera_session_id:"session-a",canonical_track_id:"session-a:8",kind:"intrusion",object_class:"person",person_track_ids:[],vehicle_track_id:null,group_id:null,started_at:now,last_observed_at:now,ended_at:null,present_since:null,observed_duration_ms:null,status:"active",handling_status:"new",handled_at:null,risk_level:"HIGH",has_snapshot:false,has_clip:false,revision:3,hidden:false,...extra};}
function security(extra:Partial<SecurityEvent>={}):SecurityEvent{return {event_id:eventId,event_type:"intrusion",camera_id:cameraId,roi_id:"roi-a",canonical_track_id:"session-a:8",status:"ended",handling_status:"new",handling_note:null,object_class:"person",risk_score:70,risk_level:"HIGH",started_at:now,snapshot_path:null,revision:3,hidden:false,...extra};}
function feed(items:AlertItem[]=[],extra={}) {const counts:AlertCounts={pending:20,high:19,today:22,closed:2,all:22,ongoing:0,top_ongoing_alert:null,as_of:now,today_start:now,today_end:now,timezone:"Asia/Saigon"};return {items,counts,loading:false,failed:false,stream:"connected" as const,more:false,version:1,ongoing:undefined,refresh:vi.fn(),loadMore:vi.fn(),...extra};}
const behavior=()=>({occurrence_id:eventId,camera_id:cameraId,camera_name:"CAM 07 · Sân",roi_name:null,kind:"gathering" as const,status:"ended" as const,started_at:now,last_observed_at:now,ended_at:now,observed_duration_ms:65000,risk_level:"HIGH" as const,handling_status:"new" as const,person_track_ids:["s:1","s:2","s:3"],vehicle_track_id:null,has_snapshot:false,has_clip:false,group_id:"actual-group",camera_session_id:"s",roi_id:null});
beforeEach(()=>{
  vi.spyOn(apiClient,"getEvent").mockResolvedValue(security());
  vi.spyOn(apiClient,"getCamera").mockResolvedValue({public_id:cameraId,name:"CAM 01 · Cổng chính",source_type:"file",enabled:true,health_status:"online"});
  vi.spyOn(apiClient,"listCameraRois").mockResolvedValue([{public_id:"roi-a",name:"Vùng cổng"} as never]);
  vi.spyOn(apiClient,"getBehavior").mockResolvedValue(behavior());
  vi.spyOn(apiClient,"listEventHandlingTransitions").mockResolvedValue([]);
  vi.spyOn(apiClient,"listBehaviorHandlingTransitions").mockResolvedValue([]);
  vi.spyOn(apiClient,"listEventDeliveries").mockResolvedValue({items:[],next_cursor:null});
  vi.spyOn(apiClient,"listBehaviorDeliveries").mockResolvedValue({items:[],next_cursor:null});
});
afterEach(()=>{vi.restoreAllMocks();});

it("lists every typed UUID independently and uses server event counts",async()=>{
  const first=fixture(),second=fixture({subject_id:"other",event_id:"other",canonical_track_id:"session-a:9"}),third=fixture({subject_type:"behavior_occurrence",event_id:null,occurrence_id:eventId,kind:"gathering",person_track_ids:["s:1","s:2","s:3"]});
  const open=vi.fn(),handle=vi.fn(),change=vi.fn();render(<IndividualAlertList feed={feed([first,second,third])} chip="pending" onChip={change} onOpen={open} onHandle={handle} scopeLabel="Tất cả camera"/>);
  const list=screen.getByRole("list",{name:"Danh sách cảnh báo"});expect(list.querySelectorAll("[data-alert-key]")).toHaveLength(3);
  expect(screen.queryByText("J/K · Enter · A/F")).toBeNull();
  expect(list.querySelector(`[data-alert-key="${alertKey(first)}"]`)).toBeTruthy();expect(list.querySelector(`[data-alert-key="${alertKey(third)}"]`)).toBeTruthy();
  expect(screen.getByRole("button",{name:"Chưa xử lý 20"})).toBeVisible();
  expect(screen.getByText("20 cảnh báo")).toBeVisible();
  expect(screen.queryByText("Không có hiện diện mới được xác nhận.")).toBeNull();
  expect(screen.getByRole("button",{name:"Làm mới"})).toHaveAttribute("data-tooltip","Làm mới");
  expect(screen.getByText("3s").closest(".status-pill")).toHaveAttribute("data-tooltip");
  expect(within(list).getAllByRole("button",{name:"Xử lý"})[0]).toHaveAttribute("data-tooltip","Xử lý");
  expect(within(list).getAllByRole("button",{name:"Báo nhầm"})[0]).toHaveAttribute("data-tooltip","Báo nhầm");
  await userEvent.click(within(list).getByRole("button",{name:/Người · ID 9/}));expect(open).toHaveBeenCalledWith(second);
  await userEvent.click(screen.getByRole("button",{name:"Đã xử lý 2"}));expect(change).toHaveBeenCalledWith("closed");
  expect(individualAlertHref(first)).toContain(`event=${eventId}`);expect(individualAlertHref(third)).toContain(`occurrence=${eventId}`);
  expect(itemObjectLabel(third)).toContain("3 người · ID 1, ID 2, ID 3");
});
it("supports scoped keyboard navigation and confirmation shortcuts without direct writes",()=>{
  const item=fixture(),onOpen=vi.fn(),onHandle=vi.fn();render(<IndividualAlertList feed={feed([item])} chip="pending" onChip={vi.fn()} onOpen={onOpen} onHandle={onHandle} scopeLabel="Camera"/>);
  const list=screen.getByRole("list",{name:"Danh sách cảnh báo"});list.focus();fireEvent.keyDown(list,{key:"j"});expect(document.activeElement).toHaveClass("alert-row-open");
  fireEvent.keyDown(document.activeElement!,{key:"Enter"});expect(onOpen).toHaveBeenCalledWith(item);
  fireEvent.keyDown(document.activeElement!,{key:"a"});expect(onHandle).toHaveBeenCalledWith(item,"resolved");
  fireEvent.keyDown(document.activeElement!,{key:"f",ctrlKey:true});expect(onHandle).toHaveBeenCalledTimes(1);
  fireEvent.keyDown(document.activeElement!,{key:"f",repeat:true});expect(onHandle).toHaveBeenCalledTimes(1);
});
it("renders stable loading, failure, empty and fresh ongoing states",()=>{
  const item=fixture(),refresh=vi.fn();const view=render(<IndividualAlertList feed={feed([], {items:undefined,counts:undefined,loading:true})} chip="pending" onChip={vi.fn()} onHandle={vi.fn()} scopeLabel="Camera"/>);
  expect(screen.getByText(/Đang tải danh sách/)).toBeVisible();
  view.rerender(<IndividualAlertList feed={feed([], {failed:true})} chip="pending" onChip={vi.fn()} onHandle={vi.fn()} scopeLabel="Camera"/>);expect(screen.getByRole("alert")).toHaveTextContent("Không tải được cảnh báo");
  const data=feed([]);data.counts={...data.counts,ongoing:3,top_ongoing_alert:item};view.rerender(<IndividualAlertList feed={{...data,refresh}} chip="pending" onChip={vi.fn()} onHandle={vi.fn()} scopeLabel="Camera"/>);
  expect(screen.getByText("Không có cảnh báo trong bộ lọc này.")).toBeVisible();expect(screen.getByRole("link",{name:"Xem cảnh báo"})).toHaveAttribute("href",`/events?event=${eventId}`);
});

function HandlingHarness({item=fixture(),locale="vi"}: {item?:AlertItem;locale?:"vi"|"en"}) {const handling=useIndividualHandling(vi.fn(),locale);return <><button onClick={()=>handling.handle(item,"resolved")}>Open</button>{handling.confirmation}</>;}
it("confirms an exact event action and preserves another event",async()=>{
  const patch=vi.spyOn(apiClient,"updateEventHandling").mockResolvedValue(security({handling_status:"resolved"}));render(<HandlingHarness/>);
  await userEvent.click(screen.getByText("Open"));expect(patch).not.toHaveBeenCalled();
  await userEvent.type(screen.getByRole("textbox"),"Đã kiểm tra");await userEvent.click(screen.getByRole("button",{name:"Xác nhận"}));
  expect(patch).toHaveBeenCalledWith(eventId,"resolved","Đã kiểm tra",expect.any(AbortSignal));await waitFor(()=>expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
});
it("reconciles an uncertain action before allowing another write",async()=>{
  const patch=vi.spyOn(apiClient,"updateEventHandling").mockRejectedValue(new Error("network"));vi.mocked(apiClient.getEvent).mockResolvedValue(security({handling_status:"resolved"}));render(<HandlingHarness/>);
  await userEvent.click(screen.getByText("Open"));await userEvent.click(screen.getByRole("button",{name:"Xác nhận"}));
  expect(await screen.findByText(/Chưa xác nhận được kết quả/)).toBeVisible();expect(patch).toHaveBeenCalledTimes(1);
  await userEvent.click(screen.getByRole("button",{name:"Kiểm tra trạng thái"}));await waitFor(()=>expect(screen.queryByRole("dialog")).not.toBeInTheDocument());expect(patch).toHaveBeenCalledTimes(1);
});
it("behavior handling uses occurrence UUID and never group mutations",async()=>{
  const patch=vi.spyOn(apiClient,"handleBehavior").mockResolvedValue({...behavior(),handling_status:"resolved"});const group=vi.spyOn(apiClient,"updateEventGroup");
  render(<HandlingHarness item={fixture({subject_type:"behavior_occurrence",kind:"gathering",person_track_ids:["s:1","s:2","s:3"]})}/>);
  await userEvent.click(screen.getByText("Open"));expect(screen.queryByRole("textbox")).not.toBeInTheDocument();await userEvent.click(screen.getByRole("button",{name:"Xác nhận"}));
  expect(patch).toHaveBeenCalledWith(eventId,"resolved",expect.any(AbortSignal));expect(group).not.toHaveBeenCalled();
});
it("delete failure checks event.hidden, then finishes without a second DELETE",async()=>{
  const remove=vi.spyOn(apiClient,"deleteEvent").mockRejectedValue(new Error("response lost"));vi.mocked(apiClient.getEvent).mockResolvedValue(security({hidden:true,revision:4}));const done=vi.fn();
  render(<IndividualDeleteConfirmation id={eventId} revision={3} onClose={vi.fn()} onDone={done}/>);
  expect(screen.getByRole("button",{name:"Hủy"})).toHaveFocus();await userEvent.click(screen.getByRole("button",{name:"Xác nhận xóa"}));
  await userEvent.click(await screen.findByRole("button",{name:"Kiểm tra trạng thái"}));await waitFor(()=>expect(done).toHaveBeenCalled());expect(remove).toHaveBeenCalledTimes(1);expect(remove).toHaveBeenCalledWith(eventId,3,expect.any(AbortSignal));
});
it("delete conflicts require closing and reviewing; cancellation is inert",async()=>{
  const remove=vi.spyOn(apiClient,"deleteEvent").mockRejectedValue(new ApiError(409,"changed"));const close=vi.fn();render(<IndividualDeleteConfirmation id={eventId} revision={3} onClose={close} onDone={vi.fn()}/>);
  await userEvent.click(screen.getByRole("button",{name:"Xác nhận xóa"}));await waitFor(()=>expect(screen.getByRole("button",{name:"Xác nhận xóa"})).toBeDisabled());
  await userEvent.click(screen.getByRole("button",{name:"Hủy"}));expect(close).toHaveBeenCalled();expect(remove).toHaveBeenCalledTimes(1);
});
it("detail resolves saved names, exact IDs, individual audit and delivery history",async()=>{
  vi.mocked(apiClient.listEventHandlingTransitions).mockResolvedValue([{from_status:"new",to_status:"resolved",handled_by_user_public_id:"user-a",note:"Audit lịch sử",occurred_at:now}]);
  vi.mocked(apiClient.listEventDeliveries).mockResolvedValue({items:[{delivery_ref:"delivery-a",event_id:eventId,channel_name:"Telegram",channel_type:"telegram",status:"uncertain",attempt_count:1,created_at:now,next_attempt_at:null,sent_at:null,last_error_code:"delivery_outcome_uncertain"}],next_cursor:null});
  render(<IndividualAlertDetail subject={{subject_type:"security_event",subject_id:eventId}} version={1} onRefresh={vi.fn()} knownIds={[eventId,"e48982bd-2222-4222-8222-222222222222"]}/>);
  expect(await screen.findByRole("heading",{name:"Xâm nhập"})).toBeVisible();expect(screen.getAllByText("CAM 01 · Cổng chính").length).toBeGreaterThan(0);expect(screen.getByText("Người · ID 8")).toBeVisible();
  expect(screen.getAllByText("SK-e48982bd-1").length).toBeGreaterThan(0);expect(screen.getByText(eventId)).toBeInTheDocument();
  await userEvent.click(screen.getByRole("tab",{name:"Lịch sử"}));expect(await screen.findByText("Audit lịch sử")).toBeVisible();expect(screen.getByText(/Chưa xác minh kết quả/)).toBeVisible();
  expect(apiClient.listEventHandlingTransitions).toHaveBeenCalledWith(eventId,expect.any(AbortSignal));expect(apiClient.listEventDeliveries).toHaveBeenCalledWith(eventId,null,expect.any(AbortSignal));
});
it("gathering detail keeps the real members and group identity",async()=>{
  render(<IndividualAlertDetail subject={{subject_type:"behavior_occurrence",subject_id:eventId}} version={1} onRefresh={vi.fn()} allowDelete/>);
  expect(await screen.findByRole("heading",{name:"Tụ tập tại chỗ"})).toBeVisible();expect(screen.getByText("3 người · ID 1, ID 2, ID 3")).toBeVisible();expect(screen.getByText("actual-group")).toBeInTheDocument();expect(screen.queryByRole("button",{name:"Xóa cảnh báo"})).not.toBeInTheDocument();
  await userEvent.click(screen.getByRole("tab",{name:"Lịch sử"}));expect(await screen.findByText("Chưa có thao tác xử lý.")).toBeVisible();expect(apiClient.listBehaviorHandlingTransitions).toHaveBeenCalledWith(eventId,expect.any(AbortSignal));
});
it("closed admin security detail can open exact revision deletion without writing first",async()=>{
  vi.mocked(apiClient.getEvent).mockResolvedValue(security({handling_status:"resolved"}));const remove=vi.spyOn(apiClient,"deleteEvent").mockResolvedValue();render(<IndividualAlertDetail subject={{subject_type:"security_event",subject_id:eventId}} version={1} onRefresh={vi.fn()} allowDelete/>);
  await userEvent.click(await screen.findByRole("button",{name:"Xóa cảnh báo"}));expect(screen.getByRole("dialog")).toBeVisible();expect(remove).not.toHaveBeenCalled();
  await userEvent.click(screen.getByRole("button",{name:"Hủy"}));expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
});

it.each(["resolved","dismissed","false_alarm"] as const)("closed %s alerts cannot open handling again",async state=>{
  render(<HandlingHarness item={fixture({handling_status:state})}/>);await userEvent.click(screen.getByText("Open"));expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
});
it("cancel keeps an unsent draft for the same UUID and confirmation focus stays inside",async()=>{
  render(<HandlingHarness item={fixture({handling_status:"acknowledged"})}/>);await userEvent.click(screen.getByText("Open"));const dialog=screen.getByRole("dialog"),cancel=screen.getByRole("button",{name:"Hủy"});
  const targets=Array.from(dialog.querySelectorAll<HTMLElement>("button:not(:disabled),textarea:not(:disabled)")); targets[0].focus();fireEvent.keyDown(dialog,{key:"Tab",shiftKey:true});expect(targets[targets.length-1]).toHaveFocus();fireEvent.keyDown(dialog,{key:"Tab"});expect(targets[0]).toHaveFocus();
  await userEvent.type(screen.getByRole("textbox"),"Để kiểm tra");fireEvent.keyDown(dialog,{key:"Escape"});expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  await userEvent.click(screen.getByText("Open"));expect(screen.getByRole("textbox")).toHaveValue("Để kiểm tra");await userEvent.click(screen.getByRole("button",{name:"Hủy"}));
});
it.each(["new","acknowledged","false_alarm"] as const)("uncertain handling reconciles %s without silently submitting",async state=>{
  const patch=vi.spyOn(apiClient,"updateEventHandling").mockRejectedValueOnce(new Error("offline")).mockResolvedValue(security({handling_status:"resolved"}));vi.mocked(apiClient.getEvent).mockResolvedValue(security({handling_status:state}));render(<HandlingHarness locale="en"/>);
  await userEvent.click(screen.getByText("Open"));await userEvent.click(screen.getByRole("button",{name:"Confirm"}));await userEvent.click(await screen.findByRole("button",{name:"Check status"}));
  if(state==="false_alarm"){expect(screen.getByRole("button",{name:"Confirm"})).toBeDisabled();expect(screen.getByRole("alert")).toHaveTextContent("different final status");}
  else {expect(screen.getByRole("alert")).toHaveTextContent("not recorded");await userEvent.click(screen.getByRole("button",{name:"Confirm"}));expect(patch).toHaveBeenCalledTimes(2);}
});
it("known handling conflict blocks writes and behavior uncertain readback uses occurrence API",async()=>{
  const patch=vi.spyOn(apiClient,"handleBehavior").mockRejectedValue(new ApiError(503,"lost"));vi.mocked(apiClient.getBehavior).mockResolvedValue({...behavior(),handling_status:"resolved"});
  const view=render(<HandlingHarness item={fixture({subject_type:"behavior_occurrence",kind:"long_presence",person_track_ids:["s:8"]})}/>);await userEvent.click(screen.getByText("Open"));await userEvent.click(screen.getByRole("button",{name:"Xác nhận"}));await userEvent.click(await screen.findByRole("button",{name:"Kiểm tra trạng thái"}));await waitFor(()=>expect(screen.queryByRole("dialog")).not.toBeInTheDocument());expect(apiClient.getBehavior).toHaveBeenCalledWith(eventId,expect.any(AbortSignal));view.unmount();
  vi.spyOn(apiClient,"updateEventHandling").mockRejectedValue(new ApiError(409,"conflict"));render(<HandlingHarness/>);await userEvent.click(screen.getByText("Open"));await userEvent.click(screen.getByRole("button",{name:"Xác nhận"}));expect(await screen.findByRole("alert")).toHaveTextContent("Không thể áp dụng");expect(screen.getByRole("button",{name:"Xác nhận"})).toBeDisabled();
});
it.each([true,false])("late handling writes are ignored after leaving, success=%s",async success=>{
  let resolve!:(value:SecurityEvent)=>void,reject!:(value:Error)=>void;vi.spyOn(apiClient,"updateEventHandling").mockReturnValue(new Promise((done,fail)=>{resolve=done;reject=fail;}));const view=render(<HandlingHarness/>);await userEvent.click(screen.getByText("Open"));await userEvent.click(screen.getByRole("button",{name:"Xác nhận"}));view.unmount();await act(async()=>{if(success)resolve(security());else reject(new Error("late"));});
});
it.each(["same","changed","gone","offline"] as const)("delete readback %s prevents an unchecked repeat",async result=>{
  const remove=vi.spyOn(apiClient,"deleteEvent").mockRejectedValueOnce(new Error("lost")).mockResolvedValue();const done=vi.fn();
  if(result==="gone")vi.mocked(apiClient.getEvent).mockRejectedValue(new ApiError(404,"gone"));else if(result==="offline")vi.mocked(apiClient.getEvent).mockRejectedValue(new Error("offline"));else vi.mocked(apiClient.getEvent).mockResolvedValue(security({revision:result==="changed"?4:3}));
  render(<IndividualDeleteConfirmation id={eventId} revision={3} locale="en" onClose={vi.fn()} onDone={done}/>);await userEvent.click(screen.getByRole("button",{name:"Confirm deletion"}));await userEvent.click(await screen.findByRole("button",{name:"Check status"}));
  if(result==="same"){expect(screen.getByRole("alert")).toHaveTextContent("still visible");await userEvent.click(screen.getByRole("button",{name:"Confirm deletion"}));expect(done).toHaveBeenCalled();}
  else if(result==="changed")expect(screen.getByRole("button",{name:"Confirm deletion"})).toBeDisabled();else if(result==="gone")expect(done).toHaveBeenCalled();else expect(screen.getByRole("button",{name:"Check status"})).toBeEnabled();
  expect(remove).toHaveBeenCalledTimes(result==="same"?2:1);
});
it("busy delete traps focus, ignores Escape and does not send twice",async()=>{
  let resolve!:()=>void;const remove=vi.spyOn(apiClient,"deleteEvent").mockReturnValue(new Promise(done=>{resolve=done;})),close=vi.fn();render(<IndividualDeleteConfirmation id={eventId} revision={3} onClose={close} onDone={vi.fn()}/>);const dialog=screen.getByRole("dialog");
  fireEvent.keyDown(dialog,{key:"Tab",shiftKey:true});expect(screen.getByRole("button",{name:"Xác nhận xóa"})).toHaveFocus();fireEvent.keyDown(dialog,{key:"Tab"});expect(screen.getByRole("button",{name:"Hủy"})).toHaveFocus();
  await userEvent.click(screen.getByRole("button",{name:"Xác nhận xóa"}));fireEvent.keyDown(dialog,{key:"Tab"});expect(dialog).toHaveFocus();fireEvent.keyDown(dialog,{key:"Escape"});expect(close).not.toHaveBeenCalled();expect(remove).toHaveBeenCalledTimes(1);await act(async()=>resolve());
});
it.each([true,false])("late deletion and readback responses cannot update a closed panel %s",async success=>{
  let resolve!:()=>void,reject!:(value:Error)=>void;vi.spyOn(apiClient,"deleteEvent").mockReturnValue(new Promise((done,fail)=>{resolve=done;reject=fail;}));const done=vi.fn(),view=render(<IndividualDeleteConfirmation id={eventId} revision={3} onClose={vi.fn()} onDone={done}/>);await userEvent.click(screen.getByRole("button",{name:"Xác nhận xóa"}));view.unmount();await act(async()=>{if(success)resolve();else reject(new Error());});expect(done).not.toHaveBeenCalled();
});

it("list supports empty metadata, moving-person near-moto labels and english pagination",async()=>{
  const data=feed([fixture({object_class:null,canonical_track_id:null,roi_name:null,camera_name:"",handling_status:"resolved"}),fixture({subject_type:"behavior_occurrence",kind:"person_near_moto",person_track_ids:["s:4"],vehicle_track_id:"s:12",roi_id:null,handling_status:"acknowledged"})],{more:true});
  const view=render(<IndividualAlertList feed={data} chip="all" locale="en" onChip={vi.fn()} onHandle={vi.fn()} scopeLabel="All cameras" notice="Updated" attentionKeys={new Set([alertKey(data.items[0])])}/>);
  expect(screen.getByText("Updated")).toBeVisible();expect(itemObjectLabel(data.items[1],"en")).toContain("Motorcycle · ID 12");await userEvent.click(screen.getByRole("button",{name:"Load more"}));expect(data.loadMore).toHaveBeenCalled();
  view.rerender(<IndividualAlertList feed={{...data,loading:true}} chip="all" locale="en" onChip={vi.fn()} onHandle={vi.fn()} scopeLabel="All cameras"/>);expect(screen.getByRole("button",{name:"Loading…"})).toBeDisabled();
});
it("list preserves a focused visible anchor on reorder and uses native list-scoped navigation",()=>{
  const a=fixture(),b=fixture({subject_id:"b",event_id:"b",canonical_track_id:"s:9"}),open=vi.fn(),handle=vi.fn();const view=render(<IndividualAlertList feed={feed([a,b])} chip="pending" onChip={vi.fn()} onOpen={open} onHandle={handle} scopeLabel="Camera"/>);const list=screen.getByRole("list",{name:"Danh sách cảnh báo"}),rows=Array.from(list.querySelectorAll<HTMLElement>("[data-alert-key]"));let shift=0;
  vi.spyOn(list,"getBoundingClientRect").mockImplementation(()=>({top:20,bottom:200,left:0,right:100,width:100,height:180,x:0,y:20,toJSON:()=>({})}));rows.forEach((row,index)=>vi.spyOn(row,"getBoundingClientRect").mockImplementation(()=>({top:30+index*60+shift,bottom:80+index*60+shift,left:0,right:100,width:100,height:50,x:0,y:0,toJSON:()=>({})})));
  fireEvent.scroll(list);const buttons=within(list).getAllByRole("button",{name:/Xâm nhập.*ID/});buttons[1].focus();fireEvent.focus(buttons[1]);shift=40;view.rerender(<IndividualAlertList feed={feed([a,{...b,risk_level:"CRITICAL"}])} chip="pending" onChip={vi.fn()} onOpen={open} onHandle={handle} scopeLabel="Camera"/>);expect(list.scrollTop).toBe(40);
  fireEvent.keyDown(list,{key:"k"});expect(buttons[1]).toHaveFocus();fireEvent.keyDown(buttons[1],{key:"k"});expect(buttons[0]).toHaveFocus();fireEvent.keyDown(list,{key:"Enter"});expect(open).toHaveBeenCalledWith(a);
  fireEvent.keyDown(buttons[0],{key:"f"});expect(handle).toHaveBeenCalledWith(a,"false_alarm");fireEvent.keyDown(within(rows[0]).getByRole("button",{name:"Xử lý"}),{key:"Enter"});expect(open).toHaveBeenCalledTimes(1);
  view.rerender(<IndividualAlertList feed={feed([])} chip="closed" onChip={vi.fn()} onOpen={open} onHandle={handle} scopeLabel="Other"/>);expect(list.scrollTop).toBe(0);fireEvent.keyDown(list,{key:"j"});
});

it.each([true,false])("leaving during handling readback ignores its late result %s",async success=>{
  vi.spyOn(apiClient,"updateEventHandling").mockRejectedValue(new Error("lost"));
  let resolve!:(value:SecurityEvent)=>void,reject!:(error:Error)=>void;
  const get=vi.mocked(apiClient.getEvent).mockReturnValue(new Promise((done,fail)=>{resolve=done;reject=fail;}));
  const view=render(<HandlingHarness/>);await userEvent.click(screen.getByText("Open"));await userEvent.click(screen.getByRole("button",{name:"Xác nhận"}));
  await userEvent.click(await screen.findByRole("button",{name:"Kiểm tra trạng thái"}));
  expect(get).toHaveBeenCalledOnce();view.unmount();
  await act(async()=>{if(success)resolve(security({handling_status:"resolved"}));else reject(new Error("late"));});
});
it.each([true,false])("leaving during deletion readback ignores its late result %s",async success=>{
  vi.spyOn(apiClient,"deleteEvent").mockRejectedValue(new Error("lost"));
  let resolve!:(value:SecurityEvent)=>void,reject!:(error:Error)=>void;
  vi.mocked(apiClient.getEvent).mockReturnValue(new Promise((done,fail)=>{resolve=done;reject=fail;}));
  const done=vi.fn(),view=render(<IndividualDeleteConfirmation id={eventId} revision={3} onClose={vi.fn()} onDone={done}/>);
  await userEvent.click(screen.getByRole("button",{name:"Xác nhận xóa"}));await userEvent.click(await screen.findByRole("button",{name:"Kiểm tra trạng thái"}));view.unmount();
  await act(async()=>{if(success)resolve(security({hidden:true}));else reject(new Error("late"));});expect(done).not.toHaveBeenCalled();
});
it("guards rapid repeated confirmations while the first write is pending",async()=>{
  let resolve!:(event:SecurityEvent)=>void;const patch=vi.spyOn(apiClient,"updateEventHandling").mockReturnValue(new Promise(done=>{resolve=done;}));
  const view=render(<HandlingHarness/>);await userEvent.click(screen.getByText("Open"));const confirm=screen.getByRole("button",{name:"Xác nhận"});
  act(()=>{confirm.click();confirm.click();});expect(patch).toHaveBeenCalledOnce();await act(async()=>resolve(security()));view.unmount();
  let removeResolve!:()=>void;const remove=vi.spyOn(apiClient,"deleteEvent").mockReturnValue(new Promise(done=>{removeResolve=done;}));
  render(<IndividualDeleteConfirmation id={eventId} revision={3} onClose={vi.fn()} onDone={vi.fn()}/>);const deleteButton=screen.getByRole("button",{name:"Xác nhận xóa"});
  act(()=>{deleteButton.click();deleteButton.click();});expect(remove).toHaveBeenCalledOnce();await act(async()=>removeResolve());
});
it("keyboard navigation scrolls offscreen rows into view and honors selected identity",()=>{
  const first=fixture(),second=fixture({subject_id:"second",event_id:"second",canonical_track_id:"s:2",handling_status:"acknowledged"}),handle=vi.fn(),open=vi.fn();
  render(<IndividualAlertList feed={feed([first,second])} chip="pending" onChip={vi.fn()} onOpen={open} onHandle={handle} scopeLabel="Camera" selected={alertKey(first)}/>);
  const list=screen.getByRole("list",{name:"Danh sách cảnh báo"}),rows=Array.from(list.querySelectorAll<HTMLElement>("[data-alert-key]"));
  vi.spyOn(list,"getBoundingClientRect").mockReturnValue({top:10,bottom:100} as DOMRect);
  vi.spyOn(rows[0],"getBoundingClientRect").mockReturnValue({top:-60,bottom:0} as DOMRect);
  vi.spyOn(rows[1],"getBoundingClientRect").mockReturnValue({top:110,bottom:180} as DOMRect);
  list.focus();fireEvent.keyDown(list,{key:"j"});expect(document.activeElement).toBe(rows[1].querySelector(".alert-row-open"));expect(list.scrollTop).toBe(80);
  fireEvent.keyDown(document.activeElement!,{key:"k"});expect(list.scrollTop).toBe(10);
  fireEvent.keyDown(rows[1].querySelector(".alert-row-open")!,{key:"a"});expect(handle).toHaveBeenCalledWith(second,"resolved");
  for(const options of [{altKey:true},{metaKey:true},{isComposing:true}])fireEvent.keyDown(list,{key:"a",...options});
  const input=document.createElement("input");list.append(input);fireEvent.keyDown(input,{key:"a"});expect(handle).toHaveBeenCalledTimes(1);
  fireEvent.keyDown(list,{key:"x"});fireEvent.keyDown(list,{key:"j",ctrlKey:true});
});
it("list can open ongoing, refresh and quick actions without deriving a group",async()=>{
  const item=fixture({subject_type:"behavior_occurrence",kind:"gathering",person_track_ids:["s:1","s:2","s:3"],roi_id:null}),onOpen=vi.fn(),onHandle=vi.fn();
  const data=feed([item]);data.counts={...data.counts,ongoing:1,top_ongoing_alert:item};
  render(<IndividualAlertList feed={data} chip="pending" locale="en" onChip={vi.fn()} onOpen={onOpen} onHandle={onHandle} scopeLabel="All cameras"/>);
  await userEvent.click(screen.getByRole("button",{name:"View alert"}));expect(onOpen).toHaveBeenCalledWith(item);
  await userEvent.click(screen.getByRole("button",{name:"Refresh"}));expect(data.refresh).toHaveBeenCalled();
  await userEvent.click(screen.getByRole("button",{name:"Resolve"}));await userEvent.click(screen.getByRole("button",{name:"False alarm"}));expect(onHandle).toHaveBeenNthCalledWith(1,item,"resolved");expect(onHandle).toHaveBeenNthCalledWith(2,item,"false_alarm");
  expect(itemObjectLabel(item,"en")).toContain("3 people");
});
it("list reconciles missing counts and a vanished focused row without losing list focus",()=>{
  const a=fixture(),b=fixture({subject_id:"second",event_id:"second"});const view=render(<IndividualAlertList feed={feed([a,b])} chip="pending" onChip={vi.fn()} onOpen={vi.fn()} onHandle={vi.fn()} scopeLabel="Camera"/>);
  const list=screen.getByRole("list",{name:"Danh sách cảnh báo"}),rows=Array.from(list.querySelectorAll<HTMLElement>("[data-alert-key]"));
  vi.spyOn(list,"getBoundingClientRect").mockReturnValue({top:0,bottom:100} as DOMRect);rows.forEach(row=>vi.spyOn(row,"getBoundingClientRect").mockReturnValue({top:10,bottom:40} as DOMRect));
  rows[0].querySelector<HTMLElement>(".alert-row-open")!.focus();fireEvent.focus(rows[0].querySelector(".alert-row-open")!);
  view.rerender(<IndividualAlertList feed={feed([b],{counts:undefined})} chip="pending" onChip={vi.fn()} onOpen={vi.fn()} onHandle={vi.fn()} scopeLabel="Camera"/>);
  expect(list).toHaveFocus();expect(list.parentElement!.querySelector(".alert-panel-footer")).toHaveTextContent("Đang tải");
});
it("a security row loads the thumbnail for its own event UUID",async()=>{
  vi.mocked(apiClient.getEvent).mockResolvedValue(security({snapshot_path:"events/snapshot.jpg"}));
  const snapshot=vi.spyOn(apiClient,"getEventSnapshot").mockResolvedValue(new Blob(["jpeg"],{type:"image/jpeg"}));
  vi.spyOn(URL,"createObjectURL").mockReturnValue("blob:individual-thumb");vi.spyOn(URL,"revokeObjectURL").mockImplementation(()=>{});
  render(<IndividualAlertList feed={feed([fixture({has_snapshot:true})])} chip="pending" onChip={vi.fn()} onHandle={vi.fn()} scopeLabel="Camera"/>);
  await waitFor(()=>expect(snapshot).toHaveBeenCalledWith(eventId,expect.any(AbortSignal)));
  expect(await screen.findByAltText("")).toHaveAttribute("src","blob:individual-thumb");
});
it("formats internal full-frame ROI names cleanly in both VI and EN",()=>{
  const nearMoto=fixture({subject_type:"behavior_occurrence",event_id:null,occurrence_id:eventId,kind:"person_near_moto",roi_name:"__system__:full_frame:person_near_moto",person_track_ids:["s:3"],vehicle_track_id:"s:2"});
  const view=render(<IndividualAlertList feed={feed([nearMoto])} chip="pending" onChip={vi.fn()} onHandle={vi.fn()} scopeLabel="Gần xe 04"/>);
  expect(screen.getByText("Người ở gần xe · Toàn khung hình")).toBeVisible();
  expect(screen.queryByText(/__system__:/)).toBeNull();
  view.rerender(<IndividualAlertList feed={feed([nearMoto])} chip="pending" locale="en" onChip={vi.fn()} onHandle={vi.fn()} scopeLabel="Gần xe 04"/>);
  expect(screen.getByText("Person near motorbike · Full frame")).toBeVisible();
  expect(screen.queryByText(/__system__:/)).toBeNull();
});
