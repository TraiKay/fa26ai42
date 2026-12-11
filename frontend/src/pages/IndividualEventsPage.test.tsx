import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { ApiError, apiClient, type SecurityEvent } from "../api/client";
import { LocaleProvider } from "../i18n/LocaleContext";
import { LanguageSwitch } from "../i18n/LanguageSwitch";
import { alertKey, type AlertCounts, type AlertItem } from "../alerts/individualTypes";
import { EventsPage } from "./EventsPage";
import { CameraActivity } from "./CameraActivity";

const flags=vi.hoisted(()=>({behaviors:false,role:"admin" as "admin"|"user"|null}));
vi.mock("../behaviors/types",async original=>({...await original<typeof import("../behaviors/types")>(),get enableBehaviors(){return flags.behaviors;}}));
vi.mock("../auth/AuthContext",()=>({useAuth:()=>({user:flags.role?{role:flags.role}:null})}));
vi.mock("../alerts/useIndividualAttention",()=>({useIndividualAttention:()=>({pulses:{},notice:undefined,soundEnabled:false,soundWanted:false,soundFailed:false,toggleSound:vi.fn(),clearNotice:vi.fn()})}));
vi.mock("../api/eventStream",()=>({subscribeEventStream:vi.fn(()=>()=>{})}));
const stamp="2026-11-29T12:00:00Z",id="e48982bd-1111-4111-8111-111111111111",otherId="e48982bd-2222-4222-8222-222222222222";
function item(extra:Partial<AlertItem>={}):AlertItem{return {subject_type:"security_event",subject_id:id,event_id:id,occurrence_id:null,camera_id:"camera-a",camera_name:"CAM 01 · Cổng chính",roi_id:"roi-a",roi_name:"Vùng cổng",camera_session_id:"session-a",canonical_track_id:"session-a:8",kind:"intrusion",object_class:"person",person_track_ids:[],vehicle_track_id:null,group_id:null,started_at:stamp,last_observed_at:stamp,ended_at:stamp,present_since:null,observed_duration_ms:null,status:"ended",handling_status:"new",handled_at:null,risk_level:"HIGH",has_snapshot:false,has_clip:false,revision:3,hidden:false,...extra};}
function security(eventId=id,extra:Partial<SecurityEvent>={}):SecurityEvent{return {event_id:eventId,event_type:"intrusion",camera_id:"camera-a",roi_id:"roi-a",canonical_track_id:`session-a:${eventId===id?8:9}`,status:"ended",handling_status:"new",handling_note:null,object_class:"person",risk_score:70,risk_level:"HIGH",started_at:stamp,snapshot_path:null,revision:3,hidden:false,...extra};}
const counts:AlertCounts={pending:2,high:2,today:2,closed:0,all:2,ongoing:0,top_ongoing_alert:null,as_of:stamp,today_start:stamp,today_end:stamp,timezone:"Asia/Saigon"};
beforeEach(()=>{
  window.history.replaceState(null,"","/events");flags.behaviors=false;flags.role="admin";localStorage.clear();
  vi.spyOn(apiClient,"listCameras").mockResolvedValue([{public_id:"camera-a",name:"CAM 01 · Cổng chính",source_type:"file",enabled:true,health_status:"online"}]);
  vi.spyOn(apiClient,"listAlerts").mockResolvedValue({items:[item(),item({subject_id:otherId,event_id:otherId,canonical_track_id:"session-a:9"})],next_cursor:null,as_of:stamp});
  vi.spyOn(apiClient,"getAlertCounts").mockResolvedValue(counts);
  vi.spyOn(apiClient,"getEvent").mockImplementation(async eventId=>security(eventId));
  vi.spyOn(apiClient,"getCamera").mockResolvedValue({public_id:"camera-a",name:"CAM 01 · Cổng chính",enabled:true,source_type:"file",health_status:"online"});
  vi.spyOn(apiClient,"listCameraRois").mockResolvedValue([{public_id:"roi-a",name:"Vùng cổng"} as never]);
  vi.spyOn(apiClient,"listEventGroups");vi.spyOn(apiClient,"getEventGroup");vi.spyOn(apiClient,"updateEventGroup");vi.spyOn(apiClient,"deleteEventGroup");
});
afterEach(()=>{vi.restoreAllMocks();localStorage.clear();window.history.replaceState(null,"","/");});
function mount(){return render(<EventsPage/>,{wrapper:LocaleProvider});}
function list(){return screen.getByRole("list",{name:"Danh sách cảnh báo"});}
function row(eventId:string){return document.querySelector<HTMLElement>(`[data-alert-key="security_event:${eventId}"]`)!;}

it("shows two independently confirmed events and opens the exact second UUID",async()=>{
  mount();await screen.findByText("Người · ID 9");expect(list().querySelectorAll("[data-alert-key]")).toHaveLength(2);
  await userEvent.click(within(row(otherId)).getByRole("button",{name:/Xâm nhập.*Người · ID 9/}));
  await waitFor(()=>expect(apiClient.getEvent).toHaveBeenLastCalledWith(otherId,expect.any(AbortSignal)));
  expect(window.location.search).toBe(`?event=${otherId}`);expect(apiClient.listEventGroups).not.toHaveBeenCalled();expect(apiClient.getEventGroup).not.toHaveBeenCalled();
  expect(screen.getByRole("button",{name:"Chưa xử lý 2"})).toBeVisible();
});
it("quick resolve changes only the selected event and never mutates an alert group",async()=>{
  const save=vi.spyOn(apiClient,"updateEventHandling").mockResolvedValue(security(otherId,{handling_status:"resolved"}));mount();await screen.findByText("Người · ID 9");
  await userEvent.click(within(row(otherId)).getByRole("button",{name:"Xử lý"}));expect(save).not.toHaveBeenCalled();
  await userEvent.click(within(screen.getByRole("dialog")).getByRole("button",{name:"Xác nhận"}));expect(save).toHaveBeenCalledWith(otherId,"resolved",null,expect.any(AbortSignal));expect(apiClient.updateEventGroup).not.toHaveBeenCalled();
});
it("camera, kind and chips are sent to the server; language change keeps filters and draft",async()=>{
  render(<LocaleProvider><LanguageSwitch/><EventsPage/></LocaleProvider>);await screen.findByText("Người · ID 9");
  await userEvent.selectOptions(screen.getByLabelText("Camera"),"camera-a");await userEvent.selectOptions(screen.getByLabelText("Loại sự kiện"),"intrusion");await userEvent.click(screen.getByRole("button",{name:"Cao trở lên 2"}));
  await waitFor(()=>expect(apiClient.listAlerts).toHaveBeenLastCalledWith({source:"security_event",camera_id:"camera-a",kind:"intrusion",chip:"high"},null,expect.any(AbortSignal)));
  await userEvent.click(within(row(otherId)).getByRole("button",{name:"Báo nhầm"}));const note=screen.getByRole("textbox");await userEvent.type(note,"Đã xem lại");
  await userEvent.click(screen.getByRole("button",{name:"English"}));expect(screen.getByRole("heading",{name:"Events"})).toBeVisible();expect(screen.getByLabelText("Camera")).toHaveValue("camera-a");expect(screen.getByLabelText("Event type")).toHaveValue("intrusion");expect(screen.getByRole("button",{name:"High or critical 2"})).toHaveAttribute("aria-pressed","true");expect(screen.getByRole("textbox")).toBe(note);expect(note).toHaveValue("Đã xem lại");
});
it("legacy group links require explicit member selection and do not choose representative",async()=>{
  window.history.replaceState(null,"","/events?group=legacy-group");const members=vi.spyOn(apiClient,"listEventGroupOccurrences").mockResolvedValue({items:[security(id),security(otherId)],next_cursor:null,group_id:"legacy-group",group_revision:1,as_of:stamp});mount();
  const legacy=await screen.findByText(/Đây là liên kết nhóm cũ/);expect(legacy).toBeVisible();expect(apiClient.getEvent).not.toHaveBeenCalled();
  const parent=legacy.closest("aside")!;await userEvent.click(within(parent).getAllByRole("button")[1]);await waitFor(()=>expect(apiClient.getEvent).toHaveBeenCalledWith(otherId,expect.any(AbortSignal)));expect(members).toHaveBeenCalledWith("legacy-group",null,expect.any(AbortSignal));expect(apiClient.getEventGroup).not.toHaveBeenCalled();
});
it("cleared legacy history gives a visible retry state without inventing a replacement",async()=>{
  window.history.replaceState(null,"","/events?group=cleared");vi.spyOn(apiClient,"listEventGroupOccurrences").mockRejectedValue(new ApiError(404,"gone"));mount();expect(await screen.findByText(/Không tải được liên kết cũ/)).toBeVisible();expect(apiClient.getEvent).not.toHaveBeenCalled();
});
it("deep event links load their UUID even when it is outside the first filtered page",async()=>{
  const deep="e48982bd-3333-4333-8333-333333333333";window.history.replaceState(null,"",`/events?event=${deep}`);mount();await waitFor(()=>expect(apiClient.getEvent).toHaveBeenCalledWith(deep,expect.any(AbortSignal)));
  expect(await screen.findByRole("heading",{name:"Xâm nhập"})).toBeVisible();
});
it("processed admin deletion hides only its typed UUID and keeps another alert",async()=>{
  vi.mocked(apiClient.listAlerts).mockResolvedValue({items:[item({handling_status:"resolved"}),item({subject_id:otherId,event_id:otherId,canonical_track_id:"session-a:9",handling_status:"resolved"})],next_cursor:null,as_of:stamp});vi.mocked(apiClient.getEvent).mockImplementation(async eventId=>security(eventId,{handling_status:"resolved"}));vi.mocked(apiClient.getAlertCounts).mockResolvedValue({...counts,closed:2});const remove=vi.spyOn(apiClient,"deleteEvent").mockResolvedValue();mount();
  await screen.findByRole("heading",{name:"Xâm nhập"});expect(screen.queryByRole("button",{name:"Xóa cảnh báo"})).not.toBeInTheDocument();await userEvent.click(screen.getByRole("button",{name:"Đã xử lý 2"}));
  await userEvent.click(await screen.findByRole("button",{name:"Xóa cảnh báo"}));expect(remove).not.toHaveBeenCalled();await userEvent.click(screen.getByRole("button",{name:"Xác nhận xóa"}));
  await waitFor(()=>expect(row(id)).toBeNull());expect(row(otherId)).toBeInTheDocument();expect(remove).toHaveBeenCalledWith(id,3,expect.any(AbortSignal));expect(apiClient.deleteEventGroup).not.toHaveBeenCalled();
});
it.each(["user",null] as const)("does not offer event deletion for role %s",async role=>{
  flags.role=role;vi.mocked(apiClient.getEvent).mockResolvedValue(security(id,{handling_status:"resolved"}));vi.mocked(apiClient.getAlertCounts).mockResolvedValue({...counts,closed:1});mount();await screen.findByRole("heading",{name:"Xâm nhập"});await userEvent.click(screen.getByRole("button",{name:"Đã xử lý 1"}));expect(screen.queryByRole("button",{name:"Xóa cảnh báo"})).not.toBeInTheDocument();
});
it("camera panel filters its camera and links to exact events without grouping",async()=>{
  render(<CameraActivity cameraId="camera-a" cameraName="CAM 01"/>);const links=await screen.findAllByRole("link",{name:/Xâm nhập/});expect(links[0]).toHaveAttribute("href",`/events?event=${id}`);expect(links[1]).toHaveAttribute("href",`/events?event=${otherId}`);
  expect(apiClient.listAlerts).toHaveBeenCalledWith({camera_id:"camera-a",chip:"pending"},null,expect.any(AbortSignal));expect(apiClient.listEventGroups).not.toHaveBeenCalled();
});
it("merges security and behavior events without extra tabs while keeping deep links",async()=>{
  flags.behaviors=true;window.history.replaceState(null,"",`/events?view=behaviors&occurrence=${id}`);
  const behavior=item({subject_type:"behavior_occurrence",event_id:null,occurrence_id:id,kind:"gathering",person_track_ids:["s:1","s:2","s:3"],group_id:"actual-group",canonical_track_id:null,object_class:null,roi_id:null,roi_name:null});
  vi.mocked(apiClient.listAlerts).mockResolvedValue({items:[behavior],next_cursor:null,as_of:stamp});vi.spyOn(apiClient,"getBehavior").mockResolvedValue({occurrence_id:id,camera_id:"camera-a",camera_name:"Sân",roi_name:null,kind:"gathering",status:"ended",started_at:stamp,last_observed_at:stamp,ended_at:stamp,observed_duration_ms:65000,risk_level:"HIGH",handling_status:"new",person_track_ids:["s:1","s:2","s:3"],vehicle_track_id:null,has_snapshot:false,has_clip:false});mount();
  expect(await screen.findByRole("heading",{name:"Tụ tập tại chỗ"})).toBeVisible();
  expect(screen.queryByRole("navigation",{name:/Loại lịch sử|History tabs/})).toBeNull();
  expect(screen.queryByText("J/K · Enter · A/F")).toBeNull();
  expect(screen.getByRole("option",{name:"Xâm nhập"})).toBeInTheDocument();
  expect(screen.getByRole("option",{name:"Hiện diện lâu"})).toBeInTheDocument();
  expect(apiClient.listAlerts).toHaveBeenCalledWith({source:"all",chip:"pending"},null,expect.any(AbortSignal));expect(apiClient.getBehavior).toHaveBeenCalledWith(id,expect.any(AbortSignal));expect(screen.getAllByText("3 người · ID 1, ID 2, ID 3").length).toBeGreaterThan(0);expect(apiClient.getEvent).not.toHaveBeenCalled();
});
it("camera filter load failures retry and requests abort when page unmounts",async()=>{
  vi.mocked(apiClient.listCameras).mockRejectedValueOnce(new Error("offline")).mockResolvedValue([{public_id:"camera-a",name:"CAM 01",source_type:"file",enabled:true,health_status:"online"}]);const view=mount();await userEvent.click(await screen.findByRole("button",{name:"Thử lại camera"}));expect(await screen.findByRole("option",{name:"CAM 01"})).toBeVisible();const signal=vi.mocked(apiClient.listAlerts).mock.calls[0][2];view.unmount();expect(signal.aborted).toBe(true);
});

it("shows Delete All only when enabled for admin, requires password, and handles errors/success",async()=>{
  vi.spyOn(apiClient,"getStorageUiFlags").mockResolvedValueOnce({delete_all_enabled:false});
  const firstView=mount();
  await screen.findByRole("heading",{name:"Xâm nhập"});
  expect(screen.queryByRole("button",{name:"Delete All"})).toBeNull();
  firstView.unmount();

  vi.mocked(apiClient.getStorageUiFlags).mockResolvedValue({delete_all_enabled:true});
  const delAll=vi.spyOn(apiClient,"deleteAllHistory")
    .mockRejectedValueOnce(new ApiError(401,"Bad password"))
    .mockRejectedValueOnce(new ApiError(409,"Disabled"))
    .mockRejectedValueOnce(new Error("network"))
    .mockResolvedValueOnce({cutoff_at:stamp,deleted_events:4,deleted_event_groups:1,deleted_behavior_occurrences:2,deleted_deliveries:3,deleted_other_rows:5,deleted_files:6,deleted_directories:2,freed_bytes:2048});

  const user=userEvent.setup();
  mount();
  const deleteAllBtn=await screen.findByRole("button",{name:"Delete All"});
  await user.click(deleteAllBtn);

  const dialog=screen.getByRole("dialog");
  await user.click(within(dialog).getByRole("button",{name:"Xác nhận Delete All"}));
  expect(within(dialog).getByRole("alert")).toHaveTextContent("Vui lòng nhập mật khẩu Admin.");
  expect(delAll).not.toHaveBeenCalled();

  await user.keyboard("{Escape}");
  expect(screen.queryByRole("dialog")).toBeNull();

  await user.click(deleteAllBtn);
  await user.click(screen.getByRole("button",{name:"Hủy"}));
  expect(screen.queryByRole("dialog")).toBeNull();

  await user.click(deleteAllBtn);
  const input=screen.getByLabelText("Nhập mật khẩu Admin để xác nhận");
  await user.type(input,"wrong-pw");
  await user.click(screen.getByRole("button",{name:"Xác nhận Delete All"}));
  expect(await screen.findByRole("alert")).toHaveTextContent("Mật khẩu quản trị không đúng.");

  await user.click(screen.getByRole("button",{name:"Xác nhận Delete All"}));
  expect(await screen.findByRole("alert")).toHaveTextContent("Chức năng Delete All đang tắt");

  await user.click(screen.getByRole("button",{name:"Xác nhận Delete All"}));
  expect(await screen.findByRole("alert")).toHaveTextContent("Không thực hiện được dọn dẹp.");

  await user.click(screen.getByRole("button",{name:"Xác nhận Delete All"}));
  expect(delAll).toHaveBeenLastCalledWith("wrong-pw");
  expect(await screen.findByText(/Đã xóa sạch 4 sự kiện, 2 hành vi/)).toBeVisible();
});

it("hides Delete All for non-admin users even if ui-flags would return true",async()=>{
  flags.role="user";
  const spy=vi.spyOn(apiClient,"getStorageUiFlags").mockResolvedValue({delete_all_enabled:true});
  mount();
  await screen.findByRole("heading",{name:"Xâm nhập"});
  expect(spy).not.toHaveBeenCalled();
  expect(screen.queryByRole("button",{name:"Delete All"})).toBeNull();
});

it("ignores late storage ui-flags resolution and rejection after unmount",async()=>{
  for(const ok of [true,false]) {
    let res!:(v:{delete_all_enabled:boolean})=>void;let rej!:(e:Error)=>void;
    vi.spyOn(apiClient,"getStorageUiFlags").mockReturnValueOnce(new Promise((a,b)=>{res=a;rej=b;}));
    const view=mount();
    view.unmount();
    await act(async()=>{if(ok)res({delete_all_enabled:true});else rej(new Error("aborted"));});
  }
});
