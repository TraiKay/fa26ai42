import { act, fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { ApiError, apiClient } from "../api/client";
import { groupFixture } from "../test/alertFixtures";
import { Deliveries } from "./Deliveries";
import { EvidenceClip, EvidenceImage, EventEvidence } from "./Evidence";
import { GroupThumbnail } from "./GroupThumbnail";
import type { CaptureEvidence, EventDelivery } from "./types";

const evidence:CaptureEvidence={version:"1.0.0",full_snapshot_path:"events/full.jpg",source_width:640,source_height:360,
  captured_at:"2026-11-25T10:00:00Z",bbox_at_capture:{x1:100,y1:30,x2:200,y2:300}};
const event={...groupFixture().representative_event,clip_path:"events/clip.mp4",snapshot_path:"events/crop.jpg",metadata:{attributes:{evidence,semantic_class:"person_moto"}}};
beforeEach(()=>{
  vi.spyOn(URL,"createObjectURL").mockReturnValue("blob:proof");vi.spyOn(URL,"revokeObjectURL").mockImplementation(()=>{});
  vi.spyOn(apiClient,"getEventFullSnapshot").mockResolvedValue(new Blob(["jpeg"]));
  vi.spyOn(apiClient,"getEventSnapshot").mockResolvedValue(new Blob(["crop"]));
  vi.spyOn(apiClient,"getEventClip").mockResolvedValue(new Blob(["mp4"]));
  vi.spyOn(apiClient,"getEvent").mockResolvedValue(event);
});
afterEach(()=>{vi.restoreAllMocks();vi.unstubAllGlobals();vi.useRealTimers();});
it("full snapshot uses capture geometry and semantic tracking label, then releases URL",async()=>{
  const view=render(<EventEvidence event={event}/>);
  expect(await screen.findByRole("img")).toHaveAttribute("src","blob:proof");
  expect(screen.getByText("Người trên xe máy · ID 8")).toBeVisible();
  const svg=screen.getByLabelText("Vị trí đối tượng lúc chụp");expect(svg).toHaveAttribute("viewBox","0 0 640 360");
  const rect=svg.querySelector("rect")!;
  expect(rect).toHaveAttribute("height","270");
  expect(rect).toHaveAttribute("stroke","#c62839");
  expect(apiClient.getEventFullSnapshot).toHaveBeenCalledWith("event-a",expect.any(AbortSignal));
  view.unmount();expect(URL.revokeObjectURL).toHaveBeenCalledWith("blob:proof");

  const loiterView=render(<EventEvidence event={{...event,event_type:"loitering"}}/>);
  expect(await loiterView.findByRole("img")).toHaveAttribute("src","blob:proof");
  expect(loiterView.getByLabelText("Vị trí đối tượng lúc chụp").querySelector("rect")).toHaveAttribute("stroke","#ffd34f");
  loiterView.unmount();
});
it("legacy crop has no full-frame bbox; loading failure/decode error can retry",async()=>{
  vi.mocked(apiClient.getEventSnapshot).mockRejectedValueOnce(new Error());
  render(<EvidenceImage eventId="event-a" cropPath="crop.jpg"/>);
  expect(await screen.findByText("Ảnh không khả dụng")).toBeVisible();await userEvent.click(screen.getByRole("button",{name:"Thử lại ảnh"}));
  fireEvent.error(await screen.findByRole("img",{name:"Ảnh cắt đối tượng"}));
  expect(screen.queryByLabelText("Vị trí đối tượng lúc chụp")).toBeNull();
  expect(screen.getByText("Ảnh cắt · không có tọa độ toàn khung")).toBeVisible();
});
it("no image path and thumbnail placeholder are explicit",()=>{
  render(<EvidenceImage eventId="none" thumbnail/>);expect(screen.getByText("Chưa có ảnh")).toBeVisible();
});
it.each([true,false])("abort late image response %s",async success=>{
  let resolve!:(blob:Blob)=>void;let reject!:(error:Error)=>void;
  vi.mocked(apiClient.getEventFullSnapshot).mockReturnValue(new Promise((a,b)=>{resolve=a;reject=b;}));
  const view=render(<EvidenceImage eventId="old" evidence={evidence}/>);view.unmount();
  await act(async()=>{if(success)resolve(new Blob());else reject(new Error());});expect(URL.createObjectURL).not.toHaveBeenCalled();
});
it("clip is authenticated Blob, playable controls, decode warning and download",async()=>{
  const view=render(<EvidenceClip event={event}/>);
  const video=await screen.findByLabelText("Video bằng chứng sự kiện");expect(video).toHaveAttribute("controls");
  expect(screen.getByRole("link",{name:"Tải clip bằng chứng"})).toHaveAttribute("href","blob:proof");
  fireEvent.error(video);expect(screen.getByRole("status")).toHaveTextContent("không giải mã");view.unmount();expect(URL.revokeObjectURL).toHaveBeenCalledWith("blob:proof");
});
it("clip missing/errors retry with bounded backoff and user retry",async()=>{
  vi.useFakeTimers();vi.mocked(apiClient.getEventClip).mockRejectedValueOnce(new ApiError(404,"not ready")).mockRejectedValueOnce(new Error());
  render(<EvidenceClip event={event}/>);await act(async()=>{});expect(screen.getByRole("status")).toHaveTextContent("Clip chưa sẵn sàng");
  await act(async()=>{await vi.advanceTimersByTimeAsync(3000);});expect(screen.getByRole("status")).toHaveTextContent("Không tải được clip");
  fireEvent.click(screen.getByRole("button",{name:"Thử lại clip"}));await act(async()=>{});expect(screen.getByLabelText("Video bằng chứng sự kiện")).toBeVisible();
});
it.each([true,false])("abort late clip %s",async success=>{
  let resolve!:(blob:Blob)=>void;let reject!:(error:Error)=>void;
  vi.mocked(apiClient.getEventClip).mockReturnValue(new Promise((a,b)=>{resolve=a;reject=b;}));
  const view=render(<EvidenceClip event={event}/>);view.unmount();await act(async()=>{if(success)resolve(new Blob());else reject(new Error());});
  expect(URL.createObjectURL).not.toHaveBeenCalled();
});
const delivery:EventDelivery={delivery_ref:"delivery-a",event_id:"event-a",channel_name:"Bảo vệ",channel_type:"dashboard",status:"sent",attempt_count:1,
  created_at:"2026-11-25T10:00:00Z",next_attempt_at:null,sent_at:"2026-11-25T10:00:01Z",last_error_code:null};
it("real delivery states, deduplicated cursor pages, errors and refresh",async()=>{
  const list=vi.spyOn(apiClient,"listEventDeliveries").mockResolvedValueOnce({items:[delivery],next_cursor:"next"})
    .mockResolvedValueOnce({items:[delivery,{...delivery,delivery_ref:"other",status:"failed",last_error_code:"delivery_error"}],next_cursor:null}).mockRejectedValueOnce(new Error()).mockResolvedValue({items:[],next_cursor:null});
  render(<Deliveries eventId="event-a"/>);expect(await screen.findByText("Đã gửi · 1 lần thử")).toBeVisible();
  await userEvent.click(screen.getByRole("button",{name:"Tải thêm lịch sử gửi"}));expect(await screen.findByText("delivery_error")).toBeVisible();expect(screen.getAllByText("Bảo vệ")).toHaveLength(2);
  expect(list).toHaveBeenLastCalledWith("event-a","next",expect.any(AbortSignal));
  await userEvent.click(screen.getByRole("button",{name:"Tải lịch sử mới nhất"}));expect(await screen.findByRole("alert")).toHaveTextContent("Chưa thể xác nhận");
  await userEvent.click(screen.getByRole("button",{name:"Tải lịch sử mới nhất"}));expect(await screen.findByText("Chưa có bản ghi gửi thông báo cho lần này.")).toBeVisible();
});
it.each([true,false])("abort late delivery %s",async success=>{
  let resolve!:(value:any)=>void;let reject!:(error:Error)=>void;
  vi.spyOn(apiClient,"listEventDeliveries").mockReturnValue(new Promise((a,b)=>{resolve=a;reject=b;}));
  const view=render(<Deliveries eventId="event-a"/>);view.unmount();await act(async()=>{if(success)resolve({items:[],next_cursor:null});else reject(new Error());});
});
it("thumbnail lazily loads representative metadata and full-frame image once visible",async()=>{
  let callback!:IntersectionObserverCallback;const disconnect=vi.fn();const observe=vi.fn();
  vi.stubGlobal("IntersectionObserver",class {constructor(cb:IntersectionObserverCallback){callback=cb;}observe=observe;disconnect=disconnect;});
  const view=render(<GroupThumbnail eventId="event-a"/>);expect(apiClient.getEvent).not.toHaveBeenCalled();
  act(()=>callback([{isIntersecting:false}] as IntersectionObserverEntry[],{} as IntersectionObserver));expect(apiClient.getEvent).not.toHaveBeenCalled();
  act(()=>callback([{isIntersecting:true}] as IntersectionObserverEntry[],{} as IntersectionObserver));
  await screen.findByAltText("");expect(disconnect).toHaveBeenCalled();expect(observe).toHaveBeenCalled();view.unmount();
});
it("thumbnail metadata failure remains a placeholder",async()=>{
  vi.spyOn(apiClient,"getEvent").mockRejectedValue(new Error());render(<GroupThumbnail eventId="event-a"/>);await act(async()=>{});expect(screen.getByText("Ảnh")).toBeVisible();
});
it("thumbnail ignores metadata finishing after unmount",async()=>{
  let resolve!:(value:any)=>void;vi.mocked(apiClient.getEvent).mockReturnValue(new Promise(a=>{resolve=a;}));
  const view=render(<GroupThumbnail eventId="event-a"/>);view.unmount();await act(async()=>resolve(event));expect(apiClient.getEventFullSnapshot).not.toHaveBeenCalled();
});

it("behavior thumbnail loads snapshot directly and ignores errors/late unmounts",async()=>{
  vi.spyOn(apiClient,"getBehaviorMedia").mockResolvedValueOnce(new Blob(["beh-img"]));
  render(<GroupThumbnail eventId="beh-a" subjectType="behavior_occurrence"/>);
  const img=await screen.findByAltText("");
  expect(img).toHaveAttribute("src","blob:proof");
  expect(apiClient.getBehaviorMedia).toHaveBeenCalledWith("beh-a","snapshot",expect.any(AbortSignal));

  vi.mocked(apiClient.getBehaviorMedia).mockRejectedValueOnce(new Error("404"));
  render(<GroupThumbnail eventId="beh-err" subjectType="behavior_occurrence"/>);
  await act(async()=>{});
  expect(screen.getByText("Ảnh")).toBeVisible();

  let resolveLate!:(b:Blob)=>void;
  vi.mocked(apiClient.getBehaviorMedia).mockReturnValueOnce(new Promise(r=>{resolveLate=r;}));
  const lateView=render(<GroupThumbnail eventId="beh-late" subjectType="behavior_occurrence"/>);
  lateView.unmount();
  await act(async()=>{resolveLate(new Blob(["late"]));});
});

it("clip renders interactive ROI SVG overlay toggle and exports MP4 with ROIs",async()=>{
  vi.useFakeTimers();
  const rois=[
    {public_id:"roi-a",camera_public_id:"cam-a",name:"Cổng chính",rule_type:"intrusion",polygon:[[0.1,0.1],[0.9,0.1],[0.5,0.9]],coordinate_space:{width:1,height:1,mode:"normalized"},groups_watched:["people"],groups_forbidden:[],rule_parameters:{},enabled:true,revision:1,created_at:"",updated_at:""},
    {public_id:"roi-b",camera_public_id:"cam-a",name:"Bãi xe",rule_type:"restricted",polygon:[[10,10],[100,10],[100,100]],coordinate_space:{width:640,height:360,mode:"pixel"},groups_watched:[],groups_forbidden:["two_wheelers"],rule_parameters:{},enabled:true,revision:1,created_at:"",updated_at:""},
    {public_id:"roi-unknown",camera_public_id:"cam-a",name:"Khác",rule_type:"unknown",polygon:[[0.2,0.2],[0.3,0.2],[0.3,0.3]],coordinate_space:{width:1,height:1,mode:"normalized"},groups_watched:[],groups_forbidden:[],rule_parameters:{},enabled:true,revision:1,created_at:"",updated_at:""},
  ] as never[];
  const view=render(<EvidenceClip event={event} rois={rois}/>);
  await act(async()=>{});
  const video=screen.getByLabelText("Video bằng chứng sự kiện") as HTMLVideoElement;
  Object.defineProperty(video,"videoWidth",{configurable:true,value:0});
  Object.defineProperty(video,"videoHeight",{configurable:true,value:0});
  fireEvent.loadedMetadata(video);
  expect(screen.getByLabelText("Khung ROI trên video")).toHaveAttribute("viewBox","0 0 640 360");

  Object.defineProperty(video,"videoWidth",{configurable:true,value:1280});
  Object.defineProperty(video,"videoHeight",{configurable:true,value:720});
  fireEvent.loadedMetadata(video);

  const svg=screen.getByLabelText("Khung ROI trên video");
  expect(svg).toHaveAttribute("viewBox","0 0 1280 720");
  const polygons = svg.querySelectorAll("polygon");
  expect(polygons).toHaveLength(3);
  expect(polygons[0]).toHaveAttribute("stroke", "#2b7bd8");
  expect(polygons[1]).toHaveAttribute("stroke", "#b5307a");
  expect(polygons[2]).toHaveAttribute("stroke", "#ffd34f");

  fireEvent.click(screen.getByLabelText("Hiện khung ROI"));
  expect(screen.queryByLabelText("Khung ROI trên video")).toBeNull();
  fireEvent.click(screen.getByLabelText("Hiện khung ROI"));
  expect(screen.getByLabelText("Khung ROI trên video")).toBeInTheDocument();

  const roiExportSpy=vi.mocked(apiClient.getEventClip).mockRejectedValueOnce(new Error("rpc offline")).mockResolvedValueOnce(new Blob(["roi-mp4"]));
  fireEvent.click(screen.getByRole("button",{name:"Tải video có khung ROI"}));
  await act(async()=>{});
  expect(screen.getByRole("alert")).toHaveTextContent("Không xuất được video ROI");

  fireEvent.click(screen.getByRole("button",{name:"Tải video có khung ROI"}));
  await act(async()=>{await Promise.resolve();await Promise.resolve();});
  expect(roiExportSpy).toHaveBeenLastCalledWith("event-a",expect.any(AbortSignal),"roi");
  await act(async()=>{await vi.advanceTimersByTimeAsync(1100);});
  expect(URL.revokeObjectURL).toHaveBeenCalledWith("blob:proof");

  // Unmount mid-export for both resolve and reject ignores late updates
  for(const ok of [true,false]) {
    let res!:(b:Blob)=>void;let rej!:(e:Error)=>void;
    vi.mocked(apiClient.getEventClip).mockResolvedValueOnce(new Blob(["clip"])).mockReturnValueOnce(new Promise((a,b)=>{res=a;rej=b;}));
    const sub=render(<EvidenceClip event={event} rois={rois} locale="en"/>);
    await act(async()=>{await Promise.resolve();await Promise.resolve();});
    expect(screen.getByLabelText("ROI overlay on video")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button",{name:"Download video with ROI"}));
    sub.unmount();
    await act(async()=>{if(ok)res(new Blob(["late"]));else rej(new Error("late"));});
    await act(async()=>{await Promise.resolve();});
  }
  view.unmount();
  vi.useRealTimers();
});
