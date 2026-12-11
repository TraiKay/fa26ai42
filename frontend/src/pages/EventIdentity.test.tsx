import { act, cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import { apiClient, type ManagedCamera, type ManagedRoi, type SecurityEvent } from "../api/client";
import { EventIdentityProvider, EventIdentitySummary, EventIdentifiers } from "./EventIdentity";

const event = {event_id:"e48982bd-1111",camera_id:"camera-uuid",roi_id:"roi-uuid",
  canonical_track_id:"session-uuid:8",object_class:"person"} as SecurityEvent;
afterEach(()=>{cleanup();vi.restoreAllMocks();});

it("tra tên theo public_id và sao chép đầy đủ định danh", async()=>{
  const camera=vi.spyOn(apiClient,"getCamera").mockResolvedValue({public_id:event.camera_id,name:"CAM 05 · Sân trước"} as ManagedCamera);
  const rois=vi.spyOn(apiClient,"listCameraRois").mockResolvedValue([{public_id:event.roi_id,name:"Vùng cổng"} as ManagedRoi]);
  const write=vi.fn().mockResolvedValue(undefined);
  const user=userEvent.setup();
  Object.defineProperty(navigator,"clipboard",{configurable:true,value:{writeText:write}});
  render(<EventIdentityProvider events={[event]}><EventIdentitySummary event={event}/><EventIdentifiers event={event}/></EventIdentityProvider>);
  expect(await screen.findByText(/SK-e48982bd · CAM 05 · Sân trước/)).toBeVisible();
  expect(screen.getByText("Vùng cổng · Người · ID 8")).toBeVisible();
  expect(camera.mock.calls[0][0]).toBe(event.camera_id);
  expect(rois.mock.calls[0][0]).toBe(event.camera_id);
  await user.click(screen.getByText("Thông tin kỹ thuật"));
  await user.click(screen.getByRole("button",{name:"Sao chép định danh"}));
  expect(JSON.parse(write.mock.calls[0][0])).toEqual({event_id:event.event_id,camera_id:event.camera_id,
    roi_id:event.roi_id,canonical_track_id:event.canonical_track_id,camera_session_id:"session-uuid"});
  expect(await screen.findByText("Đã sao chép định danh.")).toBeVisible();
  write.mockRejectedValueOnce(new Error("denied"));
  await user.click(screen.getByRole("button",{name:"Sao chép định danh"}));
  expect(await screen.findByText(/Không sao chép được/)).toBeVisible();
});

it("lookup lỗi dùng tên lịch sử hoặc tên ngắn ổn định", async()=>{
  vi.spyOn(apiClient,"getCamera").mockRejectedValue(new Error("404"));
  vi.spyOn(apiClient,"listCameraRois").mockRejectedValue(new Error("404"));
  const historical={...event,metadata:{roi_name:"Vùng cũ",semantic_class:"person_moto"}};
  render(<EventIdentityProvider events={[historical]}><EventIdentitySummary event={historical}/></EventIdentityProvider>);
  await act(async()=>{});
  expect(screen.getByText("Vùng cũ · Người trên xe máy · ID 8")).toBeVisible();
  expect(screen.getByText(/Camera · merauuid/)).toBeVisible();
});

it("bỏ kết quả tên cũ sau khi chuyển khỏi trang",async()=>{
  let cameraDone!:(value:ManagedCamera)=>void;
  let roiDone!:(value:ManagedRoi[])=>void;
  vi.spyOn(apiClient,"getCamera").mockReturnValue(new Promise(r=>{cameraDone=r;}));
  vi.spyOn(apiClient,"listCameraRois").mockReturnValue(new Promise(r=>{roiDone=r;}));
  const view=render(<EventIdentityProvider events={[event]}><EventIdentitySummary event={event}/></EventIdentityProvider>);
  view.unmount();
  await act(async()=>{cameraDone({name:"Cũ"} as ManagedCamera);roiDone([]);});
});

it("phân biệt tiền tố trùng cả khi sự kiện đã xem nằm ở màn hình khác",async()=>{
  vi.spyOn(apiClient,"getCamera").mockRejectedValue(new Error());
  vi.spyOn(apiClient,"listCameraRois").mockRejectedValue(new Error());
  const second={...event,event_id:"e48982bd-2222"};
  render(<EventIdentityProvider events={[second]}><EventIdentitySummary event={second}/></EventIdentityProvider>);
  await act(async()=>{});
  expect(screen.getByText(/SK-e48982bd-2/)).toBeVisible();
});

it("dịch trạng thái sao chép và phiên còn thiếu khi đổi ngôn ngữ", async () => {
  const withoutSession = { ...event, canonical_track_id: "8" };
  const user = userEvent.setup();
  const write = vi.fn().mockResolvedValue(undefined);
  Object.defineProperty(navigator, "clipboard", { configurable: true, value: { writeText: write } });
  const view = render(<EventIdentifiers event={withoutSession} />);
  await user.click(screen.getByText("Thông tin kỹ thuật"));
  await user.click(screen.getByRole("button", { name: "Sao chép định danh" }));
  expect(await screen.findByText("Đã sao chép định danh.")).toBeVisible();
  expect(JSON.parse(write.mock.calls[0][0]).canonical_track_id).toBe("8");
  view.rerender(<EventIdentifiers event={withoutSession} locale="en" />);
  expect(screen.getByText("Identifiers copied.")).toBeVisible();
  expect(screen.getByText("Not provided")).toBeVisible();
  expect(write).toHaveBeenCalledOnce();
});

it("empty history does not request camera or ROI identities",()=>{
  const camera=vi.spyOn(apiClient,"getCamera");
  const rois=vi.spyOn(apiClient,"listCameraRois");
  render(<EventIdentityProvider events={[]}><p>Chưa có sự kiện</p></EventIdentityProvider>);
  expect(screen.getByText("Chưa có sự kiện")).toBeVisible();
  expect(camera).not.toHaveBeenCalled();expect(rois).not.toHaveBeenCalled();
});

it("formats __system__:full_frame ROI metadata cleanly in VI and EN", async () => {
  vi.spyOn(apiClient, "getCamera").mockResolvedValue({ public_id: event.camera_id, name: "CAM 01" } as ManagedCamera);
  vi.spyOn(apiClient, "listCameraRois").mockResolvedValue([]);
  const fullFrameEvent = {
    ...event,
    metadata: { attributes: { roi_name: "__system__:full_frame:intrusion" } },
  };
  const view = render(<EventIdentityProvider events={[fullFrameEvent]}><EventIdentitySummary event={fullFrameEvent} /></EventIdentityProvider>);
  expect(await screen.findByText("Toàn khung hình · Người · ID 8")).toBeVisible();
  expect(screen.queryByText(/__system__:/)).toBeNull();
  view.rerender(<EventIdentityProvider events={[fullFrameEvent]}><EventIdentitySummary event={fullFrameEvent} locale="en" /></EventIdentityProvider>);
  expect(screen.getByText("Full frame · Person · ID 8")).toBeVisible();
});
