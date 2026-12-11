import { render, cleanup } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { EMPTY_HIGHLIGHTS } from "../alerts/useStickyTrackHighlights";
import { LiveOverlay } from "./LiveOverlay";
import type { LiveFrameMetadata, ManagedRoi } from "../api/client";
import type { LiveBehavior } from "../behaviors/types";
import { roiContains } from "./roiGeometry";

const roi = { public_id: "r", name: "Cổng", rule_type: "intrusion", enabled: true,
  coordinate_space: { mode: "normalized", width: 1, height: 1 }, polygon: [[0,0],[1,0],[1,1],[0,1]],
  groups_watched: ["people"], groups_forbidden: [], rule_parameters: {} } as ManagedRoi;
const metadata = { camera_session_id: "s", frame_sequence: 1, captured_at: "2026-11-21T00:00:00Z",
  source: { width: 640, height: 360 }, objects: [{canonical_track_id:"track", class_name:"person", group:"people",
    semantic_class:null, foot_point:{x:40,y:90}, bbox:{x1:20,y1:20,x2:60,y2:90}}] } as LiveFrameMetadata;
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

it("CAM thử chỉ đỏ sau xác nhận, giữ đỏ ngoài vùng và ưu tiên hơn màu hành vi", () => {
  const bboxColors: string[] = [];
  const trailColors: string[] = [];
  const context = {
    clearRect: vi.fn(), beginPath: vi.fn(), moveTo: vi.fn(), lineTo: vi.fn(), closePath: vi.fn(),
    strokeStyle: "", fillText: vi.fn(), fillRect: vi.fn(), measureText: vi.fn(() => ({ width: 100 })),
    stroke: vi.fn(function (this: { strokeStyle: string }) { trailColors.push(this.strokeStyle); }),
    strokeRect: vi.fn(function (this: { strokeStyle: string }) { bboxColors.push(this.strokeStyle); }),
  };
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(context as unknown as CanvasRenderingContext2D);
  const track = { ...metadata.objects[0], canonical_track_id: "s:8" };
  const frame = { ...metadata, objects: [track] };
  const view = render(<LiveOverlay metadata={frame} rois={[roi]} confirmedIntrusions={new Set()} />);
  expect(bboxColors.at(-1)).toBe("#67f5c2");
  const confirmed = new Set(["s:8"]);
  view.rerender(<LiveOverlay metadata={frame} rois={[roi]} confirmedIntrusions={confirmed} />);
  expect(bboxColors.at(-1)).toBe("#c62839");
  view.rerender(<LiveOverlay metadata={{ ...frame, frame_sequence: 2, objects: [{
    ...track, foot_point: { x: 50, y: 100 },
  }], behaviors: [{
    occurrence_id: "behavior", kind: "long_presence", people_count: 1, person_track_ids: ["s:8"],
    vehicle_track_id: null, bbox: track.bbox, observed_duration_ms: 5000,
  }] }} rois={[]} confirmedIntrusions={confirmed} />);
  expect(bboxColors.at(-1)).toBe("#c62839");
  expect(trailColors.at(-1)).toBe("#c62839");
  expect(context.lineTo).toHaveBeenCalledWith(50, 100);
  view.rerender(<LiveOverlay metadata={{ ...frame, frame_sequence: 3, objects: [{
    ...track, class_name: "truck",
  }, { ...track, canonical_track_id: "s:9" }] }} rois={[]} confirmedIntrusions={confirmed} />);
  expect(bboxColors.slice(-2)).toEqual(["#c62839", "#67f5c2"]);
  view.rerender(<LiveOverlay metadata={{ ...frame, camera_session_id: "new-session" }}
    rois={[]} confirmedIntrusions={confirmed} />);
  expect(bboxColors.at(-1)).toBe("#67f5c2");
});

it("nhãn CAM thử giảm 20% và có kích thước hiển thị ít nhất 10 CSS px", () => {
  const context = {
    clearRect: vi.fn(), beginPath: vi.fn(), moveTo: vi.fn(), lineTo: vi.fn(),
    stroke: vi.fn(), fillText: vi.fn(), fillRect: vi.fn(), measureText: vi.fn(() => ({ width: 100 })),
    strokeRect: vi.fn(), font: "",
  };
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(context as unknown as CanvasRenderingContext2D);
  vi.spyOn(HTMLElement.prototype, "clientWidth", "get").mockReturnValue(320);
  vi.spyOn(HTMLElement.prototype, "clientHeight", "get").mockReturnValue(180);
  render(<LiveOverlay metadata={metadata} rois={[]} confirmedIntrusions={new Set()} />);
  const fontSize = Number(context.font.split(" ")[1].replace("px", ""));
  expect(fontSize).toBeCloseTo(20.8);
  expect(fontSize * 0.5).toBeGreaterThanOrEqual(10);
});

it("tách nhãn của các track đứng sát và giữ vị trí khi thứ tự detections đổi", () => {
  const context = {
    clearRect: vi.fn(), beginPath: vi.fn(), moveTo: vi.fn(), lineTo: vi.fn(), closePath: vi.fn(),
    stroke: vi.fn(), fillText: vi.fn(), fillRect: vi.fn(), measureText: vi.fn(() => ({ width: 125 })),
    strokeRect: vi.fn(),
  };
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(context as unknown as CanvasRenderingContext2D);
  const objects = [0, 1, 2].map(index => ({
    ...metadata.objects[0],
    canonical_track_id: "session:" + (index + 1),
    bbox: { x1: 520 + index * 2, y1: 5, x2: 575 + index * 2, y2: 85 },
  }));
  const view = render(<LiveOverlay metadata={{ ...metadata, objects }} rois={[]} />);
  const labels = context.fillText.mock.calls.map(([text, x, y]) => [text, x, y]);
  expect(labels.map(([label]) => label)).toEqual(["Người · ID 1", "Người · ID 2", "Người · ID 3"]);
  const boxes = context.fillRect.mock.calls;
  expect(boxes).toHaveLength(3);
  for (const [index, [x, y, width, height]] of boxes.entries()) {
    expect(x).toBeGreaterThanOrEqual(0);
    expect(y).toBeGreaterThanOrEqual(0);
    expect(x + width).toBeLessThanOrEqual(640);
    expect(y + height).toBeLessThanOrEqual(360);
    for (const [a, b, w, h] of boxes.slice(0, index)) {
      expect(x < a + w && x + width > a && y < b + h && y + height > b).toBe(false);
    }
  }
  expect(context.strokeRect).toHaveBeenCalledTimes(3);
  context.fillText.mockClear();
  view.rerender(<LiveOverlay metadata={{ ...metadata, objects: [...objects].reverse() }} rois={[]} />);
  expect(context.fillText.mock.calls.map(([text, x, y]) => [text, x, y])).toEqual(labels);
});

it("ưu tiên nhãn ID khi ảnh nhỏ và vẫn vẽ toàn bộ bbox", () => {
  const context = {
    clearRect: vi.fn(), beginPath: vi.fn(), moveTo: vi.fn(), lineTo: vi.fn(),
    stroke: vi.fn(), fillText: vi.fn(), fillRect: vi.fn(), measureText: vi.fn(() => ({ width: 120 })),
    strokeRect: vi.fn(),
  };
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(context as unknown as CanvasRenderingContext2D);
  const object = { ...metadata.objects[0], bbox: { x1: 10, y1: 10, x2: 15, y2: 16 } };
  render(<LiveOverlay metadata={{ ...metadata, source: { width: 80, height: 22 }, objects: [
    { ...object, canonical_track_id: "session:1" }, { ...object, canonical_track_id: "session:2" },
  ], behaviors: [{
    occurrence_id: "occurrence", kind: "long_presence", people_count: 1, person_track_ids: ["session:1"],
    vehicle_track_id: null, bbox: object.bbox, observed_duration_ms: 60000,
  }] }} rois={[]} />);
  expect(context.strokeRect).toHaveBeenCalledTimes(3);
  expect(context.fillRect).toHaveBeenCalledExactlyOnceWith(0, 0, 80, 22);
  expect(context.fillText).toHaveBeenCalledExactlyOnceWith("Người · ID 1", 4, 11, 72);
});

it("vẽ khung hành vi theo dữ liệu cùng ảnh, giữ màu xâm nhập và hiện thời lượng", () => {
  const colors: string[] = [];
  const context = {
    clearRect: vi.fn(), beginPath: vi.fn(), moveTo: vi.fn(), lineTo: vi.fn(), closePath: vi.fn(),
    stroke: vi.fn(), fillText: vi.fn(), fillRect: vi.fn(), measureText: vi.fn(() => ({ width: 130 })),
    strokeStyle: "",
    strokeRect: vi.fn(function (this: { strokeStyle: string }) { colors.push(this.strokeStyle); }),
  };
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(context as unknown as CanvasRenderingContext2D);
  const signal: LiveBehavior = {
    occurrence_id: "occurrence", kind: "long_presence", people_count: 1, person_track_ids: ["track"], vehicle_track_id: null,
    bbox: metadata.objects[0].bbox, observed_duration_ms: 60000,
  };
  const view = render(<LiveOverlay metadata={{ ...metadata, behaviors: [signal] }} rois={[]} />);
  expect(colors).toEqual(["#ffd34f", "#ffd34f"]);
  expect(context.fillText).toHaveBeenCalledWith("Hiện diện lâu · 00:01:00", expect.any(Number), expect.any(Number), expect.any(Number));
  view.rerender(<LiveOverlay metadata={{ ...metadata, behaviors: [
    { ...signal, kind: "person_near_moto", vehicle_track_id: "other" },
    { ...signal, kind: "gathering", people_count: 3, observed_duration_ms: 66000 },
  ] }} rois={[roi]} locale="en" />);
  expect(colors.slice(-3)).toEqual(["#ffd34f", "#ffd34f", "#c62839"]);
  expect(context.fillText).toHaveBeenCalledWith("Person near motorbike · 00:01:00", expect.any(Number), expect.any(Number), expect.any(Number));
  expect(context.fillText).toHaveBeenCalledWith("Stationary gathering · 3 people · 00:01:06", expect.any(Number), expect.any(Number), expect.any(Number));
  view.rerender(<LiveOverlay metadata={{ ...metadata, behaviors: [
    { ...signal, kind: "gathering", people_count: 3, observed_duration_ms: 66000 },
  ] }} rois={[]} />);
  expect(context.fillText).toHaveBeenCalledWith("Tụ tập tại chỗ · 3 người · 00:01:06", expect.any(Number), expect.any(Number), expect.any(Number));
});

it("đổi bbox sang màu đỏ khi điểm chân của nhóm theo dõi nằm trong ROI", () => {
  const colors: unknown[] = [];
  const ctx = {clearRect:vi.fn(),beginPath:vi.fn(),moveTo:vi.fn(),lineTo:vi.fn(),closePath:vi.fn(),
    stroke:vi.fn(),fillText:vi.fn(),fillRect:vi.fn(),measureText:vi.fn(()=>({width:100})),strokeStyle:"",fillStyle:"",
    strokeRect:vi.fn(function(this: {strokeStyle:string}) { colors.push(this.strokeStyle); })};
  vi.spyOn(HTMLCanvasElement.prototype,"getContext").mockReturnValue(ctx as unknown as CanvasRenderingContext2D);
  render(<LiveOverlay metadata={metadata} rois={[roi]} />);
  expect(colors).toEqual(["#c62839"]);
});

it("phân biệt nhóm bị cấm, lảng vảng, ngoài ROI và vệt di chuyển theo cùng track", () => {
  const colors: unknown[] = [];
  const ctx = {clearRect:vi.fn(),beginPath:vi.fn(),moveTo:vi.fn(),lineTo:vi.fn(),closePath:vi.fn(),
    stroke:vi.fn(),fillText:vi.fn(),fillRect:vi.fn(),measureText:vi.fn(()=>({width:100})),strokeStyle:"",fillStyle:"",
    strokeRect:vi.fn(function(this: {strokeStyle:string}) { colors.push(this.strokeStyle); })};
  vi.spyOn(HTMLCanvasElement.prototype,"getContext").mockReturnValue(ctx as unknown as CanvasRenderingContext2D);
  const restricted = {...roi, rule_type:"restricted",groups_forbidden:["people"]} as ManagedRoi;
  const view=render(<LiveOverlay metadata={metadata} rois={[restricted]} />);
  expect(colors.at(-1)).toBe("#c62839");
  for(let i=2;i<=23;i++){
    view.rerender(<LiveOverlay metadata={{...metadata,frame_sequence:i,objects:[{...metadata.objects[0],
      foot_point:{x:40+i,y:90}}]}} rois={[restricted]} />);
  }
  expect(ctx.lineTo).toHaveBeenCalledWith(63,90);
  view.rerender(<LiveOverlay metadata={{...metadata,frame_sequence:23}} rois={[{...roi,rule_type:"loitering"}]} />);
  expect(colors.at(-1)).toBe("#ffd34f");
  view.rerender(<LiveOverlay metadata={{...metadata,frame_sequence:24}} rois={[{...roi,enabled:false}]} />);
  expect(colors.at(-1)).toBe("#67f5c2");
  view.rerender(<LiveOverlay metadata={{...metadata,frame_sequence:25}} rois={[{...roi,groups_watched:[]}]} />);
  expect(colors.at(-1)).toBe("#67f5c2");
  view.rerender(<LiveOverlay metadata={{...metadata,frame_sequence:26,objects:[]}} rois={[]} />);
  ctx.lineTo.mockClear();
  view.rerender(<LiveOverlay metadata={{...metadata,camera_session_id:"another"}} rois={[]} />);
  expect(ctx.lineTo).not.toHaveBeenCalled();
});

it("đổi đúng tọa độ pixel và normalized, bao gồm cạnh và đỉnh, loại ngoài đa giác",()=>{
  const pixel={...roi,coordinate_space:{mode:"pixel",width:320,height:180},
    polygon:[[0,0],[160,0],[160,90],[0,90]]} as ManagedRoi;
  for(const point of [{x:0,y:0},{x:160,y:90},{x:320,y:180},{x:0,y:90},{x:320,y:0}]){
    expect(roiContains(pixel,point,640,360)).toBe(true);
  }
  for(const point of [{x:500,y:300},{x:-20,y:0},{x:0,y:-20},{x:0,y:300},{x:500,y:0}]){
    expect(roiContains(pixel,point,640,360)).toBe(false);
  }
  expect(roiContains(roi,{x:320,y:180},640,360)).toBe(true);
});

it("nhãn có nền nằm trong ảnh và đổi loại vẫn giữ ID và vệt",()=>{
  const ctx={clearRect:vi.fn(),beginPath:vi.fn(),moveTo:vi.fn(),lineTo:vi.fn(),closePath:vi.fn(),
    stroke:vi.fn(),fillText:vi.fn(),fillRect:vi.fn(),measureText:vi.fn(()=>({width:100})),strokeRect:vi.fn(),font:""};
  vi.spyOn(HTMLCanvasElement.prototype,"getContext").mockReturnValue(ctx as unknown as CanvasRenderingContext2D);
  vi.spyOn(HTMLElement.prototype,"clientWidth","get").mockReturnValue(320);
  vi.spyOn(HTMLElement.prototype,"clientHeight","get").mockReturnValue(180);
  const first={...metadata,objects:[{...metadata.objects[0],canonical_track_id:"session:8",
    bbox:{x1:630,y1:350,x2:640,y2:360}}]};
  const view=render(<LiveOverlay metadata={first} rois={[]}/>);
  expect(ctx.font).toBe("600 26px sans-serif");
  expect(ctx.fillText).toHaveBeenCalledWith("Người · ID 8",536,333,100);
  for(const [x,y,w,h] of ctx.fillRect.mock.calls){
    expect(x).toBeGreaterThanOrEqual(0);expect(y).toBeGreaterThanOrEqual(0);
    expect(x+w).toBeLessThanOrEqual(640);expect(y+h).toBeLessThanOrEqual(360);
  }
  view.rerender(<LiveOverlay metadata={{...first,frame_sequence:2,objects:[{...first.objects[0],
    class_name:"truck",foot_point:{x:50,y:95}}]}} rois={[]}/>);
  expect(ctx.fillText).toHaveBeenCalledWith("Xe tải · ID 8",expect.any(Number),expect.any(Number),100);
  expect(ctx.lineTo).toHaveBeenCalledWith(50,95);
});

it("áp dụng tùy chọn hiển thị độc lập cho nhãn ID, bbox và cỡ chữ >= 10 px mà vẫn giữ vệt và hành vi", () => {
  const fontsByText: Record<string, string> = {};
  let currentFont = "";
  const ctx = {
    clearRect: vi.fn(), beginPath: vi.fn(), moveTo: vi.fn(), lineTo: vi.fn(), closePath: vi.fn(),
    stroke: vi.fn(),
    fillText: vi.fn((label: string) => { fontsByText[label] = currentFont; }),
    fillRect: vi.fn(),
    measureText: vi.fn(() => ({ width: 80 })),
    strokeRect: vi.fn(),
    get font() { return currentFont; },
    set font(value: string) { currentFont = value; },
  };
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(ctx as unknown as CanvasRenderingContext2D);
  vi.spyOn(HTMLElement.prototype, "clientWidth", "get").mockReturnValue(320);
  vi.spyOn(HTMLElement.prototype, "clientHeight", "get").mockReturnValue(180);

  const behFrame: LiveFrameMetadata = {
    ...metadata,
    objects: [{ ...metadata.objects[0], canonical_track_id: "s:5" }],
    behaviors: [{
      occurrence_id: "b1", kind: "long_presence", people_count: 1,
      person_track_ids: ["s:5"], vehicle_track_id: null,
      bbox: { x1: 20, y1: 20, x2: 60, y2: 90 }, observed_duration_ms: 5000,
    }],
  };

  const view = render(
    <LiveOverlay
      metadata={behFrame}
      rois={[roi]}
      displayPrefs={{ show_track_label: true, show_bounding_boxes: true, font_size_css_px: 18 }}
    />,
  );
  // scale = 0.5, so 18 CSS px => 36 canvas px for ID label, while behavior label stays at 26px!
  expect(fontsByText["Người · ID 5"]).toBe("600 36px sans-serif");
  expect(fontsByText["Hiện diện lâu · 00:00:05"]).toBe("600 26px sans-serif");
  expect(ctx.strokeRect).toHaveBeenCalledTimes(2);
  expect(ctx.fillText.mock.calls.some(([label]) => label === "Người · ID 5")).toBe(true);

  ctx.strokeRect.mockClear();
  ctx.fillText.mockClear();
  view.rerender(
    <LiveOverlay
      metadata={{ ...behFrame, frame_sequence: 2 }}
      rois={[roi]}
      displayPrefs={{ show_track_label: false, show_bounding_boxes: false, font_size_css_px: 10 }}
    />,
  );
  // No bounding boxes drawn, no track identity label drawn, but behavior label remains and trail stays intact!
  expect(ctx.strokeRect).not.toHaveBeenCalled();
  expect(ctx.fillText.mock.calls.some(([label]) => label === "Người · ID 5")).toBe(false);
  expect(ctx.fillText.mock.calls.some(([label]) => String(label).includes("Hiện diện lâu"))).toBe(true);
});

it("tô vàng đồng nhất cả người và xe máy trong hành vi gần xe và giữ sticky đúng thứ tự Đỏ > Vàng > Xanh", () => {
  const bboxColors: Record<string, string> = {};
  const ctx = {
    clearRect: vi.fn(), beginPath: vi.fn(), moveTo: vi.fn(), lineTo: vi.fn(), closePath: vi.fn(),
    stroke: vi.fn(), fillText: vi.fn(), fillRect: vi.fn(), measureText: vi.fn(() => ({ width: 80 })),
    strokeStyle: "", fillStyle: "",
    strokeRect: vi.fn(function (this: { strokeStyle: string }, x1: number) {
      bboxColors[String(x1)] = this.strokeStyle;
    }),
  };
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(ctx as unknown as CanvasRenderingContext2D);

  const personObj = {
    canonical_track_id: "s:1", class_name: "person", group: "people" as const,
    semantic_class: null, foot_point: { x: 40, y: 120 }, bbox: { x1: 20, y1: 40, x2: 60, y2: 120 },
  };
  const bikeObj = {
    canonical_track_id: "s:2", class_name: "motorbike", group: "two_wheelers" as const,
    semantic_class: null, foot_point: { x: 140, y: 120 }, bbox: { x1: 100, y1: 60, x2: 180, y2: 120 },
  };
  const nearMotoFrame: LiveFrameMetadata = {
    camera_session_id: "s",
    frame_sequence: 1,
    captured_at: "2026-12-10T00:00:00Z",
    source: { width: 640, height: 360 },
    objects: [personObj, bikeObj],
    behaviors: [{
      occurrence_id: "beh-near",
      kind: "person_near_moto",
      people_count: 1,
      person_track_ids: ["s:1"],
      vehicle_track_id: "s:2",
      bbox: { x1: 20, y1: 40, x2: 180, y2: 120 },
      observed_duration_ms: 4000,
    }],
  };

  // Khi hành vi gần xe đang diễn ra: cả người (x1=20) và xe (x1=100) đều phải màu vàng #ffd34f
  const view = render(<LiveOverlay metadata={nearMotoFrame} rois={[]} trackHighlights={EMPTY_HIGHLIGHTS} />);
  expect(bboxColors["20"]).toBe("#ffd34f");
  expect(bboxColors["100"]).toBe("#ffd34f");

  // Sau khi người rời xe, chỉ sticky trên người (s:1 -> warning); xe quay về xanh #67f5c2
  view.rerender(
    <LiveOverlay
      metadata={{ ...nearMotoFrame, frame_sequence: 2, behaviors: [] }}
      rois={[]}
      trackHighlights={new Map([["s:1", "warning"]])}
    />,
  );
  expect(bboxColors["20"]).toBe("#ffd34f");
  expect(bboxColors["100"]).toBe("#67f5c2");

  // Khi track s:1 đã từng vi phạm Đỏ (violation), vẫn giữ Đỏ dù đang trong ROI loitering (warning)
  view.rerender(
    <LiveOverlay
      metadata={{ ...nearMotoFrame, frame_sequence: 3, behaviors: [] }}
      rois={[{ ...roi, rule_type: "loitering" }]}
      trackHighlights={new Map([["s:1", "violation"]])}
    />,
  );
  expect(bboxColors["20"]).toBe("#c62839");

  // Ở chế độ Live/Stream (trackHighlights được truyền): cả restricted và loitering đều chỉ đổi màu sau xác nhận,
  // và giữ nguyên Đỏ/Vàng bám theo khi đã ra khỏi ROI
  view.rerender(
    <LiveOverlay
      metadata={{ ...nearMotoFrame, frame_sequence: 4, objects: [personObj], behaviors: [] }}
      rois={[
        { ...roi, public_id: "r-res", rule_type: "restricted", groups_forbidden: ["people"] },
        { ...roi, public_id: "r-loit", rule_type: "loitering", groups_watched: ["people"] },
      ]}
      trackHighlights={EMPTY_HIGHLIGHTS}
    />,
  );
  expect(bboxColors["20"]).toBe("#67f5c2");

  view.rerender(
    <LiveOverlay
      metadata={{ ...nearMotoFrame, frame_sequence: 5, objects: [personObj], behaviors: [] }}
      rois={[]}
      trackHighlights={new Map([["s:1", "warning"]])}
    />,
  );
  expect(bboxColors["20"]).toBe("#ffd34f");
});
