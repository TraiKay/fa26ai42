import { act, fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { ApiError, apiClient, type SecurityEvent } from "../api/client";
import { groupFixture } from "../test/alertFixtures";
import { EventDetail } from "./EventDetail";
import { EventIdentityProvider } from "./EventIdentity";

const base:SecurityEvent={...groupFixture().representative_event,snapshot_path:"evidence/crop.jpg"};
beforeEach(()=>{
  vi.spyOn(apiClient,"getEvent").mockResolvedValue(base);
  vi.spyOn(apiClient,"getCamera").mockResolvedValue({public_id:"camera-a",name:"CAM 05 · Sân trước",source_type:"file",enabled:true,health_status:"online"});
  vi.spyOn(apiClient,"listCameraRois").mockResolvedValue([]);
  vi.spyOn(apiClient,"getEventSnapshot").mockRejectedValue(new Error());
});
afterEach(()=>vi.restoreAllMocks());
function mount(item=base,onUpdate=vi.fn()) {
  vi.mocked(apiClient.getEvent).mockResolvedValue(item);
  return {onUpdate,...render(<EventIdentityProvider events={[item]}><EventDetail id={item.event_id} onUpdate={onUpdate}/></EventIdentityProvider>)};
}
it("conserve UUID, canonical ID, lifecycle and note when acknowledging",async()=>{
  const save=vi.spyOn(apiClient,"updateEventHandling").mockResolvedValue({...base,handling_status:"acknowledged",handling_note:"Đã kiểm tra"});
  mount();expect(await screen.findByText("Người · ID 8")).toBeVisible();
  const user=userEvent.setup();await user.type(screen.getByRole("textbox")," Đã kiểm tra ");await user.click(screen.getByRole("button",{name:"Xác nhận"}));
  expect(save).toHaveBeenCalledWith("event-a","acknowledged","Đã kiểm tra",expect.any(AbortSignal));
  expect(await screen.findByText("Đã kiểm tra")).toBeVisible();expect(screen.getByText("Đã kết thúc")).toBeVisible();
  expect(screen.getByRole("textbox")).toHaveValue("");
});
it.each(["false_alarm","dismissed","resolved"] as const)("terminal status %s has no actions",async status=>{
  mount({...base,handling_status:status,snapshot_path:null});
  expect(await screen.findByText("Sự kiện đã ở trạng thái cuối.")).toBeVisible();
  expect(screen.getByText("Chưa có ảnh bằng chứng.")).toBeVisible();expect(screen.queryByRole("textbox")).toBeNull();
});
it.each([409,503])("save error %s disables mutations and reloads server truth",async status=>{
  vi.spyOn(apiClient,"updateEventHandling").mockRejectedValue(new ApiError(status,"failure"));
  mount();await userEvent.click(await screen.findByRole("button",{name:"Đánh dấu đã xử lý"}));
  expect(await screen.findByRole("alert")).toHaveTextContent(status === 409 ? "Trạng thái đã thay đổi" : "Không xác nhận được kết quả lưu");
  expect(screen.getByRole("button",{name:"Bỏ qua"})).toBeDisabled();
  vi.mocked(apiClient.getEvent).mockResolvedValue({...base,handling_status:"resolved"});
  await userEvent.click(screen.getByRole("button",{name:"Tải lại chi tiết"}));expect(await screen.findByText("Sự kiện đã ở trạng thái cuối.")).toBeVisible();
});
it("retries a failed detail load",async()=>{
  const view=mount();view.unmount();
  vi.mocked(apiClient.getEvent).mockRejectedValueOnce(new Error());
  render(<EventDetail id="event-a" onUpdate={vi.fn()}/>);
  expect(await screen.findByRole("alert")).toHaveTextContent("Không tải được chi tiết");
  await userEvent.click(screen.getByRole("button",{name:"Tải lại chi tiết"}));expect(await screen.findByRole("textbox")).toBeVisible();
});
it("loads authenticated crop, handles decoding failure and releases Blob URL",async()=>{
  vi.mocked(apiClient.getEventSnapshot).mockResolvedValue(new Blob(["jpeg"]));
  vi.spyOn(URL,"createObjectURL").mockReturnValue("blob:crop");const revoke=vi.spyOn(URL,"revokeObjectURL");
  const view=mount();const img=await screen.findByRole("img");expect(img).toHaveAttribute("src","blob:crop");
  fireEvent.error(img);expect(screen.getByText("Ảnh bằng chứng không khả dụng.")).toBeVisible();view.unmount();expect(revoke).toHaveBeenCalledWith("blob:crop");
});
it("full-frame evidence is used for an occurrence when its capture descriptor exists",async()=>{
  vi.spyOn(apiClient,"getEventFullSnapshot").mockResolvedValue(new Blob());vi.spyOn(URL,"createObjectURL").mockReturnValue("blob:full");
  mount({...base,metadata:{attributes:{evidence:{version:"1.0.0",full_snapshot_path:"full.jpg",source_width:160,source_height:96,captured_at:base.started_at,bbox_at_capture:{x1:16,y1:20,x2:51,y2:70}}}}});
  expect(await screen.findByRole("img",{name:"Ảnh toàn khung tại thời điểm sự kiện"})).toBeVisible();expect(apiClient.getEventSnapshot).not.toHaveBeenCalled();
});
it.each([true,false])("aborts late detail response (success %s)",async success=>{
  let resolve!:(value:SecurityEvent)=>void;let reject!:(error:Error)=>void;
  vi.mocked(apiClient.getEvent).mockReturnValue(new Promise((a,b)=>{resolve=a;reject=b;}));
  const onUpdate=vi.fn();const view=render(<EventDetail id="event-a" onUpdate={onUpdate}/>);view.unmount();
  expect(vi.mocked(apiClient.getEvent).mock.calls[0][1]!.aborted).toBe(true);
  await act(async()=>{if(success)resolve(base);else reject(new Error());});expect(onUpdate).not.toHaveBeenCalled();
});
it.each([true,false])("aborts late crop response (success %s)",async success=>{
  let resolve!:(value:Blob)=>void;let reject!:(error:Error)=>void;
  vi.mocked(apiClient.getEventSnapshot).mockReturnValue(new Promise((a,b)=>{resolve=a;reject=b;}));
  const create=vi.spyOn(URL,"createObjectURL");const view=mount();await screen.findByText("Đang tải ảnh bằng chứng…");view.unmount();
  await act(async()=>{if(success)resolve(new Blob());else reject(new Error());});expect(create).not.toHaveBeenCalled();
});
it.each([true,false])("aborts mutation and ignores late result (success %s)",async success=>{
  let resolve!:(value:SecurityEvent)=>void;let reject!:(error:Error)=>void;
  const save=vi.spyOn(apiClient,"updateEventHandling").mockReturnValue(new Promise((a,b)=>{resolve=a;reject=b;}));
  const view=mount();await userEvent.click(await screen.findByRole("button",{name:"Bỏ qua"}));expect(screen.getByRole("button",{name:"Bỏ qua"})).toBeDisabled();
  view.unmount();expect(save.mock.calls[0][3]!.aborted).toBe(true);
  await act(async()=>{if(success)resolve(base);else reject(new Error());});expect(view.onUpdate).toHaveBeenCalledTimes(1);
});
