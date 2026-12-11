import { act, cleanup, fireEvent, render, screen, within,waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ACCESS_TOKEN_STORAGE_KEY } from "../auth/storage";
import { LanguageSwitch } from "../i18n/LanguageSwitch";
import { LocaleProvider } from "../i18n/LocaleContext";
import { LivePage, resolveLivePollMs } from "./LivePage";
import { useIndividualAttention } from "../alerts/useIndividualAttention";
import { alertFixture, alertCounts, alertPage } from "../test/individualAlertFixtures";
vi.mock("../alerts/eventBus",()=>({listenForEvents:vi.fn(()=>vi.fn())}));
vi.mock("../alerts/useIndividualAttention",()=>({useIndividualAttention:vi.fn(()=>({notice:undefined,pulses:{},soundEnabled:false,soundWanted:false,soundFailed:false,toggleSound:vi.fn(),clearNotice:vi.fn()}))}));

vi.hoisted(() => { vi.stubEnv("VITE_LIVE_FRAME_POLL_MS", "1000"); });
vi.mock("./CameraActivity",()=>({CameraActivity:()=> <aside aria-label="Hoạt động camera"/>}));
vi.mock("../auth/AuthContext", () => ({ useAuth: () => ({ user: { role: "user" } }) }));

function renderLive() {
  return render(
    <MemoryRouter initialEntries={[window.location.pathname + window.location.search]}>
      <LocaleProvider><LanguageSwitch /><LivePage /></LocaleProvider>
    </MemoryRouter>
  );
}

const json = (data: unknown, status = 200) => Response.json(data, { status });
const cameras = [
  { public_id: "gate", name: "Cổng chính", enabled: true },
  { public_id: "yard", name: "Sân sau", enabled: true }
];
const metadata = {
  camera_session_id: "session-a", frame_sequence: 42, captured_at: "2026-11-21T10:30:00Z", image_path: "internal/latest.jpg",
  source: { width: 640, height: 360 },
  objects: [{ canonical_track_id: "track-1", class_name: "moto", semantic_class: "person_moto",
    group: "two_wheelers", foot_point: {x: 128, y: 180},
    bbox: { x1: 64, y1: 72, x2: 192, y2: 180 } }]
};
const featureFlags = vi.hoisted(() => ({ behaviors: false }));
vi.mock("../behaviors/types", async (importOriginal) => ({
  ...await importOriginal<typeof import("../behaviors/types")>(),
  get enableBehaviors() { return featureFlags.behaviors; },
}));
const drawing = Object.fromEntries(
  ["clearRect", "strokeRect", "fillRect", "fillText", "beginPath", "moveTo", "lineTo", "closePath", "stroke"]
    .map((name) => [name, vi.fn()])
);
drawing.measureText = vi.fn((text: string) => ({ width: text.length * 7 }));
const makeRoi = (mode: "pixel" | "normalized", enabled: boolean) => ({
  public_id: mode, name: mode, enabled, rule_type: "intrusion",
  groups_watched: ["people"], groups_forbidden: [],
  coordinate_space: { mode, width: 320, height: 180 },
  polygon: mode === "pixel" ? [[32, 36], [96, 36], [96, 90]] : [[0.5, 0.25], [0.75, 0.25], [0.75, 0.5]]
});

it("camera attention ring and critical navigation keep the original camera identifier",async()=>{
  const signal={item:alertFixture({camera_id:"gate",risk_level:"CRITICAL"})};
  vi.mocked(useIndividualAttention).mockReturnValue({notice:signal,pulses:{gate:signal},soundEnabled:false,soundWanted:false,soundFailed:false,toggleSound:vi.fn(),clearNotice:vi.fn()});
  setup(json(cameras),new Response(null,{status:204}));
  await screen.findByLabelText("Camera");await userEvent.click(screen.getByRole("button",{name:/Nghiêm trọng mới.*Xem ngay/}));
  expect(screen.getByLabelText("Camera")).toHaveValue("gate");expect(document.querySelector(".camera-attention-ring")).toHaveAttribute("data-risk","CRITICAL");
});

const setup = (...responses: Array<Response | Promise<Response>>) => mount(json([]), responses);

const mount = (rois: Response | Promise<Response>, responses: Array<Response | Promise<Response>>) => {
  sessionStorage.setItem(ACCESS_TOKEN_STORAGE_KEY, "test-token");
  const fetcher = vi.fn<typeof fetch>();
  for (const response of responses) fetcher.mockImplementationOnce(() => Promise.resolve(response));
  const roiFetcher = vi.fn<typeof fetch>().mockImplementation(async () => (await rois).clone());
  vi.stubGlobal("fetch", (...args: Parameters<typeof fetch>) =>
    String(args[0]).includes("/alerts/counts") ? Promise.resolve(json(alertCounts())) :
      String(args[0]).includes("/alerts?") ? Promise.resolve(json(alertPage())) :
      String(args[0]).includes("/events?") ? Promise.resolve(json([])) :
      String(args[0]).endsWith("/rois") ? roiFetcher(...args) : fetcher(...args));
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(drawing as unknown as CanvasRenderingContext2D);
  const createUrl = vi.spyOn(URL, "createObjectURL").mockReturnValue("blob:test-frame");
  const revokeUrl = vi.spyOn(URL, "revokeObjectURL").mockImplementation(() => {});
  return { fetcher, roiFetcher, createUrl, revokeUrl, ...renderLive() };
};

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.clearAllMocks();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  localStorage.clear();
  featureFlags.behaviors = false;
});

describe("Trang giám sát trực tiếp", () => {
  it("giữ đúng ảnh và lớp phủ v2 khi slot hết hạn rồi phục hồi", async () => {
    vi.useFakeTimers();
    featureFlags.behaviors = true;
    let frameSequence = 42;
    let imageUnavailable = false;
    let metadataStatus = 200;
    const behavior = {
      occurrence_id: "occurrence-id", kind: "long_presence", people_count: 1, person_track_ids: ["session-a:8"], vehicle_track_id: null,
      bbox: { x1: 20, y1: 20, x2: 80, y2: 80 }, observed_duration_ms: 62000,
    };
    const fetcher = vi.fn(async (url: string) => {
      if (url.endsWith("/cameras")) return json(cameras);
      if (url.endsWith("/rois") || url.includes("/events?")) return json([]);
      if (url.endsWith("live-frame-v2")) {
        if (metadataStatus === 204) return new Response(null, { status: 204 });
        if (metadataStatus !== 200) return json({}, metadataStatus);
        return json({ ...metadata, schema_version: "2.0.0", frame_sequence: frameSequence, behaviors: [behavior] });
      }
      if (url.includes("live-frame-v2/image?")) return imageUnavailable ? json({}, 404) : new Response("jpeg");
      if (url.endsWith("/live-frame")) return new Response(null, { status: 204 });
      throw new Error(url);
    });
    vi.stubGlobal("fetch", fetcher);
    vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(drawing as unknown as CanvasRenderingContext2D);
    const createUrl = vi.spyOn(URL, "createObjectURL").mockReturnValueOnce("blob:first").mockReturnValue("blob:recovered");
    const revokeUrl = vi.spyOn(URL, "revokeObjectURL").mockImplementation(() => {});
    renderLive();
    await act(async () => {});
    const image = screen.getByRole("img", { name: "Khung hình mới nhất" });
    expect(image).toHaveAttribute("src", "blob:first");
    expect(screen.getByRole("link", { name: "Hiện diện lâu · 00:01:02" })).toHaveAttribute("href", "/events?view=behaviors&occurrence=occurrence-id");
    expect(fetcher.mock.calls.some(([url]) => url.includes("live-frame-v2/image?camera_session_id=session-a&frame_sequence=42"))).toBe(true);
    imageUnavailable = true;
    frameSequence = 43;
    const advance = async () => act(async () => { await vi.advanceTimersByTimeAsync(1000); });
    await advance();
    expect(image).toHaveAttribute("src", "blob:first");
    expect(screen.getByText(/Đang hiển thị ảnh trước đó/)).toBeVisible();
    expect(screen.queryByRole("link", { name: /Hiện diện lâu/ })).toBeNull();
    metadataStatus = 204;
    await advance();
    expect(fetcher.mock.calls.some(([url]) => url.endsWith("/live-frame"))).toBe(true);
    expect(image).toHaveAttribute("src", "blob:first");
    metadataStatus = 404;
    await advance();
    expect(image).toHaveAttribute("src", "blob:first");
    metadataStatus = 503;
    await advance();
    expect(image).toHaveAttribute("src", "blob:first");
    metadataStatus = 200;
    imageUnavailable = false;
    await advance();
    expect(image).toHaveAttribute("src", "blob:recovered");
    expect(screen.getByRole("link", { name: /Hiện diện lâu/ })).toBeVisible();
    expect(createUrl).toHaveBeenCalledTimes(2);
    expect(revokeUrl).toHaveBeenCalledWith("blob:first");
  });

  it("đổi ngôn ngữ vẽ lại nhãn cùng ID, giữ ảnh, giờ gốc và camera đang xem", async () => {
    const frame = { ...metadata, objects: [{ ...metadata.objects[0], canonical_track_id: "session-a:8" }] };
    const { fetcher, createUrl, revokeUrl } = setup(json(cameras), json(frame), new Response("jpeg"));
    const image = await screen.findByRole("img", { name: "Khung hình mới nhất" });
    const capture = document.querySelector(".camera-frame-info time")!;
    const meta = document.querySelector(".camera-frame-meta")!;
    const firstTooltip = meta.getAttribute("data-tooltip");
    await waitFor(() => expect(drawing.fillText).toHaveBeenCalledWith("Người trên xe máy · ID 8", expect.any(Number), expect.any(Number), expect.any(Number)));
    await userEvent.click(screen.getByRole("button", { name: "English" }));
    expect(screen.getByRole("heading", { name: "Live monitoring" })).toBeVisible();
    expect(screen.getByRole("img", { name: "Latest frame" })).toBe(image);
    expect(screen.getByRole("combobox", { name: "Camera" })).toHaveValue("gate");
    expect(capture).toHaveAttribute("datetime", frame.captured_at);
    expect(capture.textContent).toBe("17:30:00");
    expect(meta.getAttribute("data-tooltip")).not.toBe(firstTooltip);
    expect(meta.getAttribute("data-tooltip")).toContain("Frame captured at");
    await waitFor(() => expect(drawing.fillText).toHaveBeenLastCalledWith("Motorcycle rider · ID 8", expect.any(Number), expect.any(Number), expect.any(Number)));
    expect(fetcher).toHaveBeenCalledTimes(3);
    expect(createUrl).toHaveBeenCalledOnce();
    expect(revokeUrl).not.toHaveBeenCalled();
  });

  it("Xem camera deep link chooses the original UUID in single layout",async()=>{
    window.history.replaceState(null,"","/live?camera=yard");
    try {setup(json(cameras),new Response(null,{status:204}));expect(await screen.findByLabelText("Camera")).toHaveValue("yard");expect(screen.getByRole("button",{name:"1 camera"})).toHaveAttribute("aria-pressed","true");}
    finally {window.history.replaceState(null,"","/");}
  });
  it("phân biệt reset phiên với ID switch và giữ ID khi đổi bố cục", async()=>{
    vi.useFakeTimers();
    let session="session-a";
    const frame=()=>({...metadata,camera_session_id:session,
      objects:[{...metadata.objects[0],canonical_track_id:session+":8",class_name:"person",semantic_class:null}]});
    vi.stubGlobal("fetch",vi.fn(async(url:string)=>{
      if(url.endsWith("/cameras"))return json(cameras);
      if(url.endsWith("/rois")||url.includes("/events?"))return json([]);
      return url.includes("/image?")?new Response("jpeg"):json(frame());
    }));
    vi.spyOn(HTMLCanvasElement.prototype,"getContext").mockReturnValue(drawing as unknown as CanvasRenderingContext2D);
    vi.spyOn(URL,"createObjectURL").mockReturnValue("blob:frame");
    vi.spyOn(URL,"revokeObjectURL").mockImplementation(()=>{});
    renderLive();
    await act(async()=>{});
    expect(drawing.fillText).toHaveBeenCalledWith("Người · ID 8",expect.any(Number),expect.any(Number),expect.any(Number));
    expect(screen.queryByText("Phiên tracking mới")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button",{name:"4 camera"}));
    await act(async()=>{});
    fireEvent.click(screen.getByRole("button",{name:"Full · Tất cả camera"}));
    await act(async()=>{});
    expect(screen.queryByText("Phiên tracking mới")).not.toBeInTheDocument();
    session="session-b";
    fireEvent.click(screen.getByRole("button",{name:"Xem Cổng chính"}));
    await act(async()=>{await vi.advanceTimersByTimeAsync(1000);});
    expect(screen.getByText("Phiên tracking mới")).toBeVisible();
    expect(drawing.fillText).toHaveBeenLastCalledWith("Người · ID 8",expect.any(Number),expect.any(Number),expect.any(Number));
    await act(async()=>{await vi.advanceTimersByTimeAsync(4000);});
    expect(screen.queryByText("Phiên tracking mới")).not.toBeInTheDocument();
  });
  it("mặc định lấy khung mới trong 50 ms", () => {
    expect(resolveLivePollMs(undefined)).toBe(50);
  });
  it.each([4, 9])("xem nhiều nguồn độc lập, giới hạn tám suất (%i camera bật)", async (count) => {
    const sources = Array.from({ length: count }, (_, i) => ({
      public_id: String(i + 1), name: `Nguồn ${i + 1}`, enabled: true
    }));
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      if (url.endsWith("/cameras")) return json([{ public_id: "off", name: "Đã tắt", enabled: false }, ...sources]);
      if (url.endsWith("/rois")) return json([]);
      return url.endsWith("/1/live-frame") ? json({}, 503) : new Response(null, { status: 204 });
    }));
    renderLive();
    const tile = await screen.findByRole("region", { name: "Nguồn 1" });
    expect(await within(tile).findByRole("alert")).toBeVisible();
    expect(within(screen.getByRole("region", { name: "Nguồn 2" })).getByRole("status")).toHaveTextContent("chưa có");
    expect(screen.queryByText("Đã tắt")).not.toBeInTheDocument();
    expect(screen.queryByText("Nguồn 9")).not.toBeInTheDocument();
    const user = userEvent.setup();
    if (count === 9) {
      expect(screen.getByRole("button", { name: "Full · Tất cả camera" })).toHaveAttribute("aria-pressed", "true");
      expect(screen.getByText(/1 camera đang chờ/)).toBeVisible();
      await user.click(screen.getByRole("button", { name: "4 camera" }));
      await user.selectOptions(screen.getByLabelText("Nhóm camera"), "1");
      expect(screen.getByRole("heading", { name: "Nguồn 8" })).toBeVisible();
      expect(screen.queryByRole("heading", { name: "Nguồn 1" })).not.toBeInTheDocument();
    } else {
      expect(screen.getByRole("button", { name: "Full · Tất cả camera" })).toHaveAttribute("aria-pressed", "true");
    }
    await user.click(screen.getByRole("button", { name: "1 camera" }));
    expect(screen.getByLabelText("Camera")).toBeVisible();
    expect(document.querySelectorAll(".camera-tile")).toHaveLength(1);
    await user.click(screen.getByRole("button", { name: "Full · Tất cả camera" }));
    await user.click(screen.getByRole("button", { name: "Xem Nguồn 2" }));
    expect(screen.getByLabelText("Camera")).toHaveValue("2");
    await user.click(screen.getByRole("button", { name: "Mở chi tiết Nguồn 2" }));
    expect(screen.getByRole("complementary", { name: "Hoạt động camera" })).toBeVisible();
  });
  it("đọc cấu hình nhịp tải và xử lý giá trị ngoài giới hạn", () => {
    expect(resolveLivePollMs("500")).toBe(500);
    expect(resolveLivePollMs("100")).toBe(100);
    expect(resolveLivePollMs("abc")).toBe(50);
    expect(resolveLivePollMs("9999999999")).toBe(2147483647);
  });

  it("vẽ bbox, track và ROI trên canvas có kích thước ảnh nguồn", async () => {
    const disabled = { ...makeRoi("pixel", false), public_id: "disabled", name: "disabled" };
    const { roiFetcher } = mount(json([makeRoi("pixel", true), makeRoi("normalized", true), disabled]),
      [json(cameras), json(metadata), new Response("jpeg")]);
    await screen.findByRole("img", { name: "Khung hình mới nhất" });
    const canvas = screen.getByLabelText("Khung theo dõi và vùng giám sát");
    expect(canvas).toHaveAttribute("width", "640");
    expect(canvas).toHaveAttribute("height", "360");
    await waitFor(()=>expect(drawing.strokeRect).toHaveBeenCalledWith(64, 72, 128, 108));
    expect(drawing.fillText).toHaveBeenCalledWith("Người trên xe máy · ID track-1", 68, 61, expect.any(Number));
    expect(drawing.moveTo).toHaveBeenCalledWith(64, 72);
    await waitFor(()=>expect(drawing.moveTo).toHaveBeenCalledWith(320, 90));
    expect(drawing.fillText).not.toHaveBeenCalledWith("disabled", expect.any(Number), expect.any(Number));
    expect(roiFetcher).toHaveBeenCalledWith("/api/v1/cameras/gate/rois", expect.anything());
  });

  it("tự tải khung mới, bỏ sequence trùng và nhận session mới", async () => {
    vi.useFakeTimers();
    const { fetcher, createUrl, revokeUrl, unmount } = setup(json(cameras), json(metadata), new Response("first"),
      json(metadata), json({ ...metadata, camera_session_id: "session-b" }), new Response("second"));
    createUrl.mockReturnValueOnce("blob:first").mockReturnValueOnce("blob:second");
    await act(async () => {});
    expect(screen.getByRole("img")).toHaveAttribute("src", "blob:first");
    const originalImage = screen.getByRole("img");
    await act(async () => { await vi.advanceTimersByTimeAsync(1000); });
    expect(createUrl).toHaveBeenCalledOnce();
    await act(async () => { await vi.advanceTimersByTimeAsync(1000); });
    expect(screen.getByRole("img")).toHaveAttribute("src", "blob:second");
    expect(screen.getByRole("img")).toBe(originalImage);
    expect(revokeUrl).toHaveBeenCalledWith("blob:first");
    unmount();
    await act(async () => { await vi.advanceTimersByTimeAsync(3000); });
    expect(fetcher).toHaveBeenCalledTimes(6);
  });

  it("giữ ảnh cũ khi lỗi, phục hồi khi kết nối lại và giải phóng ảnh khi nhận 204", async () => {
    vi.useFakeTimers();
    const { revokeUrl, fetcher } = setup(json(cameras), json(metadata), new Response("jpeg"),
      json({}, 503), json(metadata), new Response(null, { status: 204 }));
    await act(async () => {});
    await act(async () => { await vi.advanceTimersByTimeAsync(1000); });
    expect(screen.getByText(/Đang hiển thị ảnh trước đó/)).toBeVisible();
    expect(screen.getByRole("img")).toBeVisible();
    await act(async () => { await vi.advanceTimersByTimeAsync(1000); });
    expect(screen.queryByText(/Đang hiển thị ảnh trước đó/)).not.toBeInTheDocument();
    await act(async () => { await vi.advanceTimersByTimeAsync(1000); });
    expect(screen.getByText("Camera chưa có khung hình.")).toBeVisible();
    expect(screen.queryByRole("img")).not.toBeInTheDocument();
    expect(revokeUrl).toHaveBeenCalledOnce();
    expect(fetcher).toHaveBeenCalledTimes(6);
  });

  it("đợi request hiện tại trước khi lên lịch tải tiếp", async () => {
    vi.useFakeTimers();
    let finish!: (response: Response) => void;
    const pending = new Promise<Response>((resolve) => { finish = resolve; });
    const empty = () => new Response(null, { status: 204 });
    const { fetcher } = setup(json(cameras), pending, empty());
    await act(async () => { await vi.advanceTimersByTimeAsync(3000); });
    expect(fetcher).toHaveBeenCalledTimes(2);
    await act(async () => finish(empty()));
    await act(async () => { await vi.advanceTimersByTimeAsync(1000); });
    expect(fetcher).toHaveBeenCalledTimes(3);
  });

  it("vẫn hiển thị ảnh và class gốc khi danh sách ROI bị lỗi", async () => {
    const frame = { ...metadata, objects: [{ ...metadata.objects[0], semantic_class: null }] };
    mount(json({}, 503), [json(cameras), json(frame), new Response("jpeg")]);
    expect(await screen.findByText(/Không tải được vùng giám sát/)).toBeVisible();
    expect(screen.getByRole("img")).toBeVisible();
    await waitFor(()=>expect(drawing.fillText).toHaveBeenCalledWith("Xe máy · ID track-1", 68, 61, expect.any(Number)));
  });

  it("vẫn hiển thị JPEG khi trình duyệt không có canvas 2D", async () => {
    setup(json(cameras), json(metadata), new Response("jpeg"));
    vi.mocked(HTMLCanvasElement.prototype.getContext).mockReturnValue(null);
    expect(await screen.findByRole("img")).toBeVisible();
    expect(drawing.strokeRect).not.toHaveBeenCalled();
  });

  it.each([true, false])("hủy ROI đang tải khi rời trang (thành công: %s)", async (success) => {
    let finish!: (response: Response) => void;
    const pending = new Promise<Response>((resolve) => { finish = resolve; });
    const { roiFetcher, unmount } = mount(pending, [json(cameras), new Response(null, { status: 204 })]);
    await screen.findByText("Camera chưa có khung hình.");
    unmount();
    expect(roiFetcher.mock.calls[0][1]?.signal?.aborted).toBe(true);
    await act(async () => finish(success ? json([]) : json({}, 503)));
  });

  it("tải JPEG đúng sequence qua API có Bearer và giải phóng ảnh khi rời trang", async () => {
    const { fetcher, createUrl, revokeUrl, unmount } = setup(
      json(cameras), json(metadata), new Response("jpeg", { headers: { "Content-Type": "image/jpeg" } })
    );
    expect(await screen.findByRole("img", { name: "Khung hình mới nhất" })).toHaveAttribute("src", "blob:test-frame");
    expect(fetcher.mock.calls.map(([url]) => url)).toEqual([
      "/api/v1/cameras", "/api/v1/cameras/gate/live-frame",
      "/api/v1/cameras/gate/live-frame/image?frame_sequence=42"
    ]);
    for (const [, options] of fetcher.mock.calls) {
      expect(new Headers(options?.headers).get("Authorization")).toBe("Bearer test-token");
    }
    expect(createUrl).toHaveBeenCalledOnce();
    unmount();
    expect(revokeUrl).toHaveBeenCalledWith("blob:test-frame");
  });

  it("phân biệt 204 với lỗi và cho làm mới khi sequence không còn", async () => {
    setup(json(cameras), new Response(null, { status: 204 }), json(metadata), json({}, 404),
      new Response(null, { status: 204 }));
    const user = userEvent.setup();
    expect(await screen.findByText("Camera chưa có khung hình.")).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Làm mới ảnh" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Không tải được khung hình.");
    await user.click(screen.getByRole("button", { name: "Làm mới ảnh" }));
    expect(await screen.findByText("Camera chưa có khung hình.")).toBeVisible();
  });

  it("hủy yêu cầu cũ và không hiển thị ảnh nhầm camera", async () => {
    let finish!: (response: Response) => void;
    const previousImage = new Promise<Response>((resolve) => { finish = resolve; });
    const { fetcher, createUrl } = setup(json(cameras), json(metadata), previousImage,
      new Response(null, { status: 204 }));
    await vi.waitFor(() => expect(fetcher).toHaveBeenCalledTimes(3));
    await userEvent.setup().selectOptions(screen.getByLabelText("Camera"), "yard");
    expect(await screen.findByText("Camera chưa có khung hình.")).toBeVisible();
    expect(fetcher.mock.calls[2][1]?.signal?.aborted).toBe(true);
    await act(async () => finish(new Response("old")));
    expect(createUrl).not.toHaveBeenCalled();
    expect(screen.queryByRole("img")).not.toBeInTheDocument();
  });

  it("hiển thị trạng thái trống khi không có camera", async () => {
    const { fetcher } = setup(json([]));
    expect(await screen.findByText("Chưa có camera để giám sát.")).toBeVisible();
    expect(fetcher).toHaveBeenCalledOnce();
  });

  it("báo lỗi danh sách và thử lại", async () => {
    setup(json({}, 503), json([]));
    expect(await screen.findByRole("alert")).toHaveTextContent("Không tải được danh sách camera.");
    await userEvent.setup().click(screen.getByRole("button", { name: "Thử lại" }));
    expect(await screen.findByText("Chưa có camera để giám sát.")).toBeVisible();
  });

  it.each([true, false])("bỏ kết quả danh sách sau unmount (thành công: %s)", async (success) => {
    let finish!: (response: Response) => void;
    const pending = new Promise<Response>((resolve) => { finish = resolve; });
    const { fetcher, unmount } = setup(pending);
    expect(screen.getByRole("status")).toHaveTextContent("Đang tải danh sách camera");
    unmount();
    expect(fetcher.mock.calls[0][1]?.signal?.aborted).toBe(true);
    await act(async () => finish(success ? json(cameras) : json({}, 503)));
    expect(fetcher).toHaveBeenCalledOnce();
  });

  it.each([true, false])("bỏ metadata sau khi đổi camera (thành công: %s)", async (success) => {
    let finish!: (response: Response) => void;
    const pending = new Promise<Response>((resolve) => { finish = resolve; });
    const { fetcher } = setup(json(cameras), pending, new Response(null, { status: 204 }));
    const selector = await screen.findByLabelText("Camera");
    expect(screen.getByText("Đang tải khung hình…")).toBeVisible();
    await userEvent.setup().selectOptions(selector, "yard");
    expect(await screen.findByText("Camera chưa có khung hình.")).toBeVisible();
    expect(fetcher.mock.calls[1][1]?.signal?.aborted).toBe(true);
    await act(async () => finish(success ? json(metadata) : json({}, 503)));
    expect(fetcher).toHaveBeenCalledTimes(3);
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });
});
