import {act, fireEvent, render, screen, waitFor} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import {afterEach, beforeEach, expect, it, vi} from "vitest";
import {apiClient, ApiError, type SecurityEvent} from "../api/client";
import type {BehaviorOccurrence} from "../behaviors/types";
import {IndividualAlertDetail} from "./IndividualAlertDetail";
import type {EventDelivery, EventDeliveryPage} from "./types";
import type {HandlingTransition} from "./individualTypes";

const auth=vi.hoisted(()=>({role:"admin" as string|undefined}));
vi.mock("../auth/AuthContext",()=>({useAuth:()=>({user:auth.role?{role:auth.role}:undefined})}));
const id="e48982bd-1111-4111-8111-111111111111",camera="c1000000-1111-4111-8111-111111111111",session="a1000000-1111-4111-8111-111111111111",at="2026-11-29T12:00:00Z";
const security=(extra:Partial<SecurityEvent>={}):SecurityEvent=>({event_id:id,event_type:"intrusion",camera_id:camera,roi_id:"roi",canonical_track_id:`${session}:8`,status:"active",handling_status:"acknowledged",handling_note:"Ghi chú đã lưu trước",object_class:"person",risk_score:70,risk_level:"HIGH",started_at:at,snapshot_path:null,revision:3,hidden:false,...extra});
const behavior=(extra:Partial<BehaviorOccurrence>={}):BehaviorOccurrence=>({occurrence_id:id,camera_id:camera,camera_name:"Camera đã lưu",roi_name:"Bãi xe",roi_id:"roi",camera_session_id:session,kind:"person_near_moto",status:"active",started_at:at,last_observed_at:at,ended_at:null,observed_duration_ms:7000,risk_level:"HIGH",handling_status:"new",person_track_ids:[`${session}:8`],vehicle_track_id:`${session}:2`,has_snapshot:false,has_clip:false,present_since:at,handled_at:at,...extra});
const securitySubject={subject_type:"security_event" as const,subject_id:id};
const behaviorSubject={subject_type:"behavior_occurrence" as const,subject_id:id};
function deferred<T>() {let resolve!:(value:T)=>void,reject!:(reason:Error)=>void;return {promise:new Promise<T>((a,b)=>{resolve=a;reject=b;}),resolve:(value:T)=>resolve(value),reject:(reason:Error)=>reject(reason)};}
const mount=(props:Partial<Parameters<typeof IndividualAlertDetail>[0]>={})=>render(<IndividualAlertDetail subject={securitySubject} version={1} onRefresh={vi.fn()} {...props}/>);

beforeEach(()=>{
  auth.role="admin";
  vi.spyOn(apiClient,"getEvent").mockResolvedValue(security());
  vi.spyOn(apiClient,"getCamera").mockResolvedValue({public_id:camera,name:"Camera đã lưu",source_type:"file",enabled:true,health_status:"online"});
  vi.spyOn(apiClient,"listCameraRois").mockResolvedValue([{public_id:"roi",name:"Bãi xe"} as never]);
  vi.spyOn(apiClient,"getBehavior").mockResolvedValue(behavior());
  vi.spyOn(apiClient,"listEventHandlingTransitions").mockResolvedValue([]);
  vi.spyOn(apiClient,"listBehaviorHandlingTransitions").mockResolvedValue([]);
  vi.spyOn(apiClient,"listEventDeliveries").mockResolvedValue({items:[],next_cursor:null});
  vi.spyOn(apiClient,"listBehaviorDeliveries").mockResolvedValue({items:[],next_cursor:null});
  vi.spyOn(URL,"createObjectURL").mockReturnValue("blob:detail-evidence");
  vi.spyOn(URL,"revokeObjectURL").mockImplementation(()=>{});
});
afterEach(()=>{vi.restoreAllMocks();});

it.each(["snapshot","clip"] as const)("behavior %s can retry download and decoder failures without losing its UUID",async kind=>{
  vi.mocked(apiClient.getBehavior).mockResolvedValue(behavior({has_snapshot:kind==="snapshot",has_clip:kind==="clip"}));
  const media=vi.spyOn(apiClient,"getBehaviorMedia").mockRejectedValueOnce(new Error("offline")).mockResolvedValue(new Blob([kind]));
  const view=mount({subject:behaviorSubject,locale:kind==="snapshot"?"vi":"en"});
  await screen.findByRole("heading",{name:kind==="snapshot"?"Người ở gần xe":"Person near motorbike"});
  if(kind==="clip")await userEvent.click(screen.getByRole("tab",{name:"Evidence clip"}));
  const retry=await screen.findByRole("button",{name:kind==="snapshot"?"Thử lại bằng chứng":"Retry evidence"});
  await userEvent.click(retry);
  const element=kind==="snapshot"?await screen.findByRole("img",{name:"Ảnh bằng chứng hành vi"}):await waitFor(()=>{const video=view.container.querySelector("video");expect(video).toBeTruthy();return video!;});
  expect(element).toHaveAttribute("src","blob:detail-evidence");
  fireEvent.error(element);await userEvent.click(screen.getByRole("button",{name:kind==="snapshot"?"Thử lại bằng chứng":"Retry evidence"}));
  await waitFor(()=>expect(media).toHaveBeenCalledTimes(3));
  expect(media).toHaveBeenLastCalledWith(id,kind,expect.any(AbortSignal));
  view.unmount();expect(URL.revokeObjectURL).toHaveBeenCalledWith("blob:detail-evidence");
});

it.each([true,false])("behavior media ignores a late response after leaving, success=%s",async success=>{
  vi.mocked(apiClient.getBehavior).mockResolvedValue(behavior({has_snapshot:true}));
  const pending=deferred<Blob>();vi.spyOn(apiClient,"getBehaviorMedia").mockReturnValue(pending.promise);
  const view=mount({subject:behaviorSubject});await screen.findByText("Đang tải bằng chứng…");view.unmount();
  await act(async()=>{if(success)pending.resolve(new Blob(["late"]));else pending.reject(new Error("late"));});
  expect(URL.createObjectURL).not.toHaveBeenCalled();
});

it("behavior without clip displays readiness and uses saved ROI name even for whole-camera legacy record",async()=>{
  vi.mocked(apiClient.getBehavior).mockResolvedValue(behavior({roi_id:null,roi_name:"Tên vùng lịch sử",group_id:"actual-group"}));
  mount({subject:behaviorSubject});expect(await screen.findByText("Tên vùng lịch sử")).toBeVisible();
  await userEvent.click(screen.getByRole("tab",{name:"Clip bằng chứng"}));expect(screen.getByText(/Clip chưa sẵn sàng/)).toBeVisible();
});

it("security optional descriptors and failed name lookups retain raw IDs and semantic class",async()=>{
  vi.mocked(apiClient.getCamera).mockRejectedValue(new Error("offline"));vi.mocked(apiClient.listCameraRois).mockRejectedValue(new Error("offline"));
  vi.mocked(apiClient.getEvent).mockResolvedValue(security({revision:undefined,hidden:undefined,ended_at:at,last_observed_at:at,metadata:{attributes:{semantic_class:"person_moto"}},handling_note:null}));
  mount({allowDelete:true});await screen.findByRole("heading",{name:"Xâm nhập"});
  expect(screen.getByText("Người trên xe máy · ID 8")).toBeVisible();expect(screen.getByText(id)).toBeInTheDocument();expect(screen.getByText(session)).toBeInTheDocument();
  expect(screen.queryByRole("button",{name:"Xóa cảnh báo"})).not.toBeInTheDocument();
});

it("missing ROI name stays a stable fallback while hidden events preserve saved notes",async()=>{
  vi.mocked(apiClient.listCameraRois).mockResolvedValue([]);vi.mocked(apiClient.getEvent).mockResolvedValue(security({hidden:true,handling_status:"resolved",metadata:{}}));
  mount({allowDelete:true});await screen.findByRole("heading",{name:"Xâm nhập"});
  expect(screen.getByText("Ghi chú đã lưu trước")).toBeVisible();expect(screen.getByText("Cảnh báo đã được ẩn khỏi danh sách.")).toBeVisible();expect(screen.queryByRole("button",{name:"Xóa cảnh báo"})).not.toBeInTheDocument();
});

it.each(["user",undefined])("non-admin role %s cannot open deletion",async role=>{
  auth.role=role;vi.mocked(apiClient.getEvent).mockResolvedValue(security({handling_status:"resolved"}));mount({allowDelete:true});
  await screen.findByRole("heading",{name:"Xâm nhập"});expect(screen.queryByRole("button",{name:"Xóa cảnh báo"})).not.toBeInTheDocument();
});

it.each([true,false])("clipboard preserves full IDs and reports permission outcome %s",async success=>{
  const write=vi.fn().mockImplementation(()=>success?Promise.resolve():Promise.reject(new Error("denied")));
  Object.defineProperty(navigator,"clipboard",{configurable:true,value:{writeText:write}});
  mount({locale:"en"});await screen.findByRole("heading",{name:"Intrusion"});
  await userEvent.click(screen.getByText("Technical details"));await userEvent.click(screen.getByRole("button",{name:"Copy identifiers"}));
  expect(JSON.parse(write.mock.calls[0][0])).toMatchObject({event_id:id,camera_id:camera,camera_session_id:session,canonical_track_id:`${session}:8`});
  expect(await screen.findByText(success?"Identifiers copied.":"Copy failed. Select the text to copy it manually.")).toBeVisible();
});

it.each([404,503])("detail error %s can reload and only unavailable UUID is removed",async status=>{
  const removed=vi.fn(),refresh=vi.fn();vi.mocked(apiClient.getEvent).mockRejectedValueOnce(new ApiError(status,"failed"));
  mount({onRemoved:removed,onRefresh:refresh});await screen.findByRole("alert");expect(removed).toHaveBeenCalledTimes(status===404?1:0);
  await userEvent.click(screen.getByRole("button",{name:"Tải lại chi tiết"}));await screen.findByRole("heading",{name:"Xâm nhập"});expect(refresh).toHaveBeenCalled();
});

it("missing deep link can report unavailable without a removal callback",async()=>{
  vi.mocked(apiClient.getEvent).mockRejectedValue(new ApiError(404,"missing"));mount();expect(await screen.findByRole("alert")).toHaveTextContent("Không tải được chi tiết cảnh báo.");
});

it.each(["security_event","behavior_occurrence"] as const)("late %s detail success and failure do not cross selection",async source=>{
  const first=deferred<any>(),second=deferred<any>();
  if(source==="security_event")vi.mocked(apiClient.getEvent).mockReturnValueOnce(first.promise).mockReturnValueOnce(second.promise);
  else vi.mocked(apiClient.getBehavior).mockReturnValueOnce(first.promise).mockReturnValueOnce(second.promise);
  const view=mount({subject:{subject_type:source,subject_id:id}});view.rerender(<IndividualAlertDetail subject={{subject_type:source,subject_id:"other"}} version={1} onRefresh={vi.fn()}/>);
  await act(async()=>first.resolve(source==="security_event"?security():behavior()));
  expect(screen.queryByRole("heading")).not.toBeInTheDocument();view.unmount();await act(async()=>second.reject(new Error("late")));
});

it("security detail clip keeps the original UUID and a completed delete notifies only that key",async()=>{
  vi.mocked(apiClient.getEvent).mockResolvedValue(security({handling_status:"resolved"}));vi.spyOn(apiClient,"deleteEvent").mockResolvedValue();
  const removed=vi.fn(),refresh=vi.fn();mount({allowDelete:true,onRemoved:removed,onRefresh:refresh});
  await userEvent.click(await screen.findByRole("button",{name:"Xóa cảnh báo"}));await userEvent.click(screen.getByRole("button",{name:"Xác nhận xóa"}));
  await waitFor(()=>expect(removed).toHaveBeenCalledWith(`security_event:${id}`));expect(refresh).toHaveBeenCalled();
  await userEvent.click(screen.getByRole("tab",{name:"Clip bằng chứng"}));expect(screen.getByRole("region",{name:"Clip bằng chứng"})).toBeVisible();
});

it("detail action opens confirmation without writing and completed deletion can omit callback",async()=>{
  const patch=vi.spyOn(apiClient,"updateEventHandling").mockResolvedValue(security());
  const view=mount();await userEvent.click(await screen.findByRole("button",{name:"Báo nhầm"}));expect(screen.getByRole("dialog")).toBeVisible();expect(patch).not.toHaveBeenCalled();view.unmount();
  vi.mocked(apiClient.getEvent).mockResolvedValue(security({handling_status:"resolved"}));vi.spyOn(apiClient,"deleteEvent").mockResolvedValue();mount({allowDelete:true});
  await userEvent.click(await screen.findByRole("button",{name:"Xóa cảnh báo"}));await userEvent.click(screen.getByRole("button",{name:"Xác nhận xóa"}));await waitFor(()=>expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
});

const delivery=(ref:string):EventDelivery=>({delivery_ref:ref,event_id:id,channel_name:"Kênh "+ref,channel_type:"dashboard",status:"rate_limited",attempt_count:2,created_at:at,next_attempt_at:at,sent_at:null,last_error_code:null});
it("subject delivery cursor merges duplicates, keeps retry time and refreshes authoritative history",async()=>{
  vi.mocked(apiClient.listBehaviorHandlingTransitions).mockResolvedValue([{from_status:"new",to_status:"resolved",handled_by_user_public_id:"actor",note:null,occurred_at:at}]);
  vi.mocked(apiClient.listBehaviorDeliveries).mockImplementation(async(_id,cursor)=>({items:cursor?[delivery("a"),{...delivery("b"),status:"future-state" as never}]:[delivery("a")],next_cursor:cursor?null:"next"}));
  mount({subject:behaviorSubject,locale:"en"});await screen.findByRole("heading",{name:"Person near motorbike"});await userEvent.click(screen.getByRole("tab",{name:"History"}));
  await userEvent.click(await screen.findByRole("button",{name:"More deliveries"}));expect(await screen.findByText("Kênh b")).toBeVisible();expect(screen.getAllByText("Kênh a")).toHaveLength(1);expect(screen.getAllByText(/Retry at/)).toHaveLength(2);
  await userEvent.click(screen.getByRole("button",{name:"Refresh history"}));await waitFor(()=>expect(screen.queryByText("Kênh b")).not.toBeInTheDocument());
});

it("history errors retain a retry and do not claim successful delivery",async()=>{
  vi.mocked(apiClient.listEventHandlingTransitions).mockRejectedValueOnce(new Error("audit offline"));vi.mocked(apiClient.listEventDeliveries).mockRejectedValueOnce(new Error("delivery offline"));
  mount();await screen.findByRole("heading",{name:"Xâm nhập"});await userEvent.click(screen.getByRole("tab",{name:"Lịch sử"}));
  expect(await screen.findByText("Không tải được lịch sử xử lý.")).toBeVisible();expect(screen.getByText(/Không tải được lịch sử gửi/)).toBeVisible();
  await userEvent.click(screen.getByRole("button",{name:"Tải lịch sử mới nhất"}));expect(await screen.findByText("Chưa có thao tác xử lý.")).toBeVisible();expect(screen.getByText("Chưa có bản ghi gửi thông báo cho cảnh báo này.")).toBeVisible();
});

it.each([true,false])("late audit and delivery responses are ignored after tab closes, success=%s",async success=>{
  const audit=deferred<HandlingTransition[]>(),deliveries=deferred<EventDeliveryPage>();
  vi.mocked(apiClient.listEventHandlingTransitions).mockReturnValue(audit.promise);vi.mocked(apiClient.listEventDeliveries).mockReturnValue(deliveries.promise);
  mount();await screen.findByRole("heading",{name:"Xâm nhập"});await userEvent.click(screen.getByRole("tab",{name:"Lịch sử"}));await screen.findByText("Đang tải lịch sử gửi…");
  await userEvent.click(screen.getByRole("tab",{name:"Tổng quan"}));await act(async()=>{if(success){audit.resolve([]);deliveries.resolve({items:[],next_cursor:null});}else {audit.reject(new Error("late"));deliveries.reject(new Error("late"));}});
  expect(screen.queryByText(/Không tải được lịch sử/)).not.toBeInTheDocument();
});

it("behavior clip exports ROI MP4, retries bounded 404s, and supports admin manual video deletion with storage link",async()=>{
  vi.useFakeTimers();
  vi.mocked(apiClient.getBehavior).mockResolvedValue(behavior({status:"ended",ended_at:at,has_clip:true,handling_status:"resolved"}));
  const mediaSpy=vi.spyOn(apiClient,"getBehaviorMedia")
    .mockRejectedValueOnce(new ApiError(404,"not ready"))
    .mockResolvedValueOnce(new Blob(["clip"]))
    .mockResolvedValueOnce(new Blob(["clip-roi"]));
  const delSpy=vi.spyOn(apiClient,"deleteSubjectMedia")
    .mockRejectedValueOnce(new Error("rpc fail"))
    .mockResolvedValueOnce({subject_type:"behavior_occurrence",subject_id:id,include_snapshots:true,deleted_files:2,deleted_directories:1,freed_bytes:1024});
  const refresh=vi.fn();
  const view=mount({subject:behaviorSubject,onRefresh:refresh});
  await act(async()=>{await Promise.resolve();await Promise.resolve();});

  expect(screen.getByRole("link",{name:"Kho lưu video →"})).toHaveAttribute("href","/admin/storage");
  fireEvent.click(screen.getByRole("tab",{name:"Clip bằng chứng"}));
  await act(async()=>{await Promise.resolve();});
  await act(async()=>{await vi.advanceTimersByTimeAsync(1500);});
  expect(screen.getByRole("button",{name:"Tải video có khung ROI"})).toBeInTheDocument();

  fireEvent.click(screen.getByRole("button",{name:"Tải video có khung ROI"}));
  await act(async()=>{await Promise.resolve();await Promise.resolve();});
  expect(mediaSpy).toHaveBeenLastCalledWith(id,"clip",expect.any(AbortSignal),"roi");
  await act(async()=>{await vi.advanceTimersByTimeAsync(1100);});

  fireEvent.click(screen.getByRole("button",{name:"Xóa video cảnh báo"}));
  fireEvent.click(screen.getByLabelText("Xóa thêm ảnh bằng chứng"));
  fireEvent.click(screen.getByRole("button",{name:"Xác nhận xóa video"}));
  await act(async()=>{await Promise.resolve();});
  expect(screen.getByRole("alert")).toHaveTextContent("Không xóa được tệp video");

  fireEvent.click(screen.getByRole("button",{name:"Xác nhận xóa video"}));
  await act(async()=>{await Promise.resolve();});
  expect(delSpy).toHaveBeenCalledWith("behavior_occurrence",id,true);
  expect(refresh).toHaveBeenCalled();

  fireEvent.click(screen.getByRole("button",{name:"Xóa video cảnh báo"}));
  fireEvent.click(screen.getByRole("button",{name:"Hủy"}));
  view.unmount();

  auth.role="user";
  vi.mocked(apiClient.listCameraRois).mockRejectedValueOnce(new Error("offline"));
  render(<IndividualAlertDetail subject={behaviorSubject} version={2} onRefresh={vi.fn()}/>);
  await act(async()=>{await Promise.resolve();});
  expect(screen.queryByRole("link",{name:"Kho lưu video →"})).toBeNull();
  expect(screen.queryByRole("button",{name:"Xóa video cảnh báo"})).toBeNull();
  vi.useRealTimers();
});

it("formats __system__:full_frame ROI names cleanly for behavior and hidden system security events",async()=>{
  vi.mocked(apiClient.listCameraRois).mockResolvedValue([]);
  vi.mocked(apiClient.getBehavior).mockResolvedValue(behavior({roi_name:"__system__:full_frame:person_near_moto"}));
  const behView=mount({subject:behaviorSubject});
  expect(await screen.findByText("Camera đã lưu · Toàn khung hình")).toBeVisible();
  expect(screen.getByText("Toàn khung hình")).toBeVisible();
  expect(screen.queryByText(/__system__:/)).toBeNull();
  behView.rerender(<IndividualAlertDetail subject={behaviorSubject} version={1} locale="en" onRefresh={vi.fn()}/>);
  expect(await screen.findByText("Camera đã lưu · Full frame")).toBeVisible();
  expect(screen.getByText("Full frame")).toBeVisible();
  behView.unmount();

  vi.mocked(apiClient.getEvent).mockResolvedValue(security({metadata:{attributes:{roi_name:"__system__:full_frame:intrusion"}}}));
  const secView=mount({subject:securitySubject});
  expect(await screen.findByText("Camera đã lưu · Toàn khung hình")).toBeVisible();
  expect(screen.getByText("Toàn khung hình")).toBeVisible();
  secView.unmount();

  vi.mocked(apiClient.getEvent).mockResolvedValue(security({metadata:{roi_name:"__system__:full_frame:restricted"}}));
  mount({subject:securitySubject,locale:"en"});
  expect(await screen.findByText("Camera đã lưu · Full frame")).toBeVisible();
});
