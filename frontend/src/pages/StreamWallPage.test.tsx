import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ACCESS_TOKEN_STORAGE_KEY } from "../auth/storage";
import { writeDisplayPrefs } from "../detection/displayPrefs";
import { LocaleProvider } from "../i18n/LocaleContext";
import { StreamWallPage } from "./StreamWallPage";

const authState = vi.hoisted(() => ({ role: "user" as "admin" | "user", publicId: "guard-1" }));
vi.mock("../auth/AuthContext", () => ({
  useAuth: () => ({ user: { public_id: authState.publicId, role: authState.role } }),
}));
vi.mock("../alerts/useStickyTrackHighlights", async (importOriginal) => ({
  ...await importOriginal<typeof import("../alerts/useStickyTrackHighlights")>(),
  useStickyTrackHighlights: () => ({
    getCamera: (cameraId: string) =>
      cameraId === "cam-1"
        ? { sessionId: "s-1", trackLevels: new Map([["s-1:1", "violation" as const]]) }
        : cameraId === "cam-2"
          ? { sessionId: "s-2", trackLevels: new Map([["s-2:1", "warning" as const]]) }
          : undefined,
    observeFrame: vi.fn(),
  }),
}));

const featureFlags = vi.hoisted(() => ({ behaviors: true }));
vi.mock("../behaviors/types", async (importOriginal) => ({
  ...await importOriginal<typeof import("../behaviors/types")>(),
  get enableBehaviors() { return featureFlags.behaviors; },
}));

const drawing = Object.fromEntries(
  ["clearRect", "strokeRect", "fillRect", "fillText", "beginPath", "moveTo", "lineTo", "closePath", "stroke"]
    .map((name) => [name, vi.fn()]),
);
drawing.measureText = vi.fn((text: string) => ({ width: text.length * 7 }));

const sixCameras = [
  { public_id: "cam-1", name: "CAM 01 · Cổng", enabled: true },
  { public_id: "cam-2", name: "CAM 02", enabled: true },
  { public_id: "cam-3", name: "CAM 03", enabled: true },
  { public_id: "cam-4", name: "CAM 04", enabled: true },
  { public_id: "cam-5", name: "CAM 05", enabled: true },
  { public_id: "cam-6", name: "CAM 06", enabled: true },
  { public_id: "cam-off", name: "CAM OFF", enabled: false },
];

const frameMetadata = {
  schema_version: "2.0.0",
  camera_session_id: "s-1",
  frame_sequence: 10,
  captured_at: "2026-12-09T03:00:00Z",
  image_path: "live/cam-1/latest.jpg",
  source: { width: 640, height: 360 },
  objects: [
    {
      canonical_track_id: "s-1:1",
      class_name: "person",
      semantic_class: null,
      group: "people",
      foot_point: { x: 100, y: 200 },
      bbox: { x1: 80, y1: 120, x2: 120, y2: 200 },
    },
  ],
  behaviors: [
    {
      occurrence_id: "occ-1",
      kind: "gathering",
      people_count: 3,
      person_track_ids: ["s-1:1"],
      vehicle_track_id: null,
      bbox: { x1: 80, y1: 120, x2: 120, y2: 200 },
      observed_duration_ms: 8000,
    },
  ],
};

function LiveDestination() {
  const { search } = useLocation();
  return (
    <div>
      <h1>Live destination</h1>
      <p data-testid="live-search">{search}</p>
    </div>
  );
}

function renderStream(initialPath = "/stream?slots=8") {
  sessionStorage.setItem(ACCESS_TOKEN_STORAGE_KEY, "stream-token");
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(drawing as unknown as CanvasRenderingContext2D);
  vi.spyOn(URL, "createObjectURL").mockReturnValue("blob:stream-frame");
  vi.spyOn(URL, "revokeObjectURL").mockImplementation(() => {});

  return render(
    <MemoryRouter initialEntries={[initialPath]}>
      <LocaleProvider>
        <Routes>
          <Route path="/stream" element={<StreamWallPage />} />
          <Route path="/live" element={<LiveDestination />} />
        </Routes>
      </LocaleProvider>
    </MemoryRouter>,
  );
}

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  localStorage.clear();
  sessionStorage.clear();
  Object.defineProperty(document, "fullscreenElement", { configurable: true, value: null });
});

describe("StreamWallPage", () => {
  it("hiển thị 6 camera, 2 ô X, áp dụng displayPrefs và ẩn hoàn toàn chi tiết/cảnh báo", async () => {
    writeDisplayPrefs("guard-1", "cam-1", {
      show_track_label: false,
      show_bounding_boxes: true,
      font_size_css_px: 16,
    });
    vi.stubGlobal("fetch", (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/cameras")) return Promise.resolve(Response.json(sixCameras));
      if (url.includes("/rois")) return Promise.resolve(Response.json([]));
      if (url.includes("/live-frame-v2/image")) return Promise.resolve(new Response("jpeg"));
      if (url.includes("cam-1") && url.includes("/live-frame-v2")) {
        return Promise.resolve(Response.json(frameMetadata));
      }
      return Promise.resolve(new Response(null, { status: 204 }));
    });

    renderStream("/stream?slots=8");

    expect(await screen.findByText("CAM 01 · Cổng")).toBeVisible();
    expect(screen.getAllByRole("img", { name: "Ô camera trống" })).toHaveLength(2);
    expect(document.querySelectorAll(".stream-empty-mark")).toHaveLength(2);
    expect(screen.queryByText(/Khung hình lúc/)).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Mở chi tiết/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Cấu hình camera" })).not.toBeInTheDocument();
    await waitFor(() => expect(screen.getByText(/Tụ tập/)).toBeVisible());
    expect(drawing.strokeRect).toHaveBeenCalled();
  });

  it("báo lỗi tải camera rồi thử lại và hỗ trợ abort khi unmount", async () => {
    const user = userEvent.setup();
    const fetcher = vi.fn<typeof fetch>()
      .mockResolvedValueOnce(Response.json({}, { status: 503 }))
      .mockResolvedValueOnce(Response.json(sixCameras))
      .mockImplementation(() => Promise.resolve(new Response(null, { status: 204 })));
    vi.stubGlobal("fetch", fetcher);

    renderStream("/stream?slots=4&cameras=cam-2,cam-off");
    expect(await screen.findByRole("alert")).toHaveTextContent("Không tải được danh sách camera.");
    await user.click(screen.getByRole("button", { name: "Thử lại" }));
    expect(await screen.findByText("CAM 02")).toBeVisible();
    expect(screen.getAllByRole("img", { name: "Ô camera trống" })).toHaveLength(3);

    for (const shouldResolve of [true, false]) {
      cleanup();
      let finish!: (response: Response) => void;
      const pending = new Promise<Response>((resolve) => { finish = resolve; });
      const abortFetcher = vi.fn<typeof fetch>().mockReturnValueOnce(pending);
      vi.stubGlobal("fetch", abortFetcher);
      const view = renderStream("/stream?slots=1");
      expect(screen.getByRole("status")).toHaveTextContent("Đang tải danh sách camera");
      view.unmount();
      await act(async () => finish(shouldResolve ? Response.json(sixCameras) : Response.json({}, { status: 500 })));
    }
  });

  it("hỗ trợ thanh điều khiển tự mờ, đổi số ô 1/4/8, chọn camera, fullscreen, VI/EN và quay lại Live", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    vi.stubGlobal("fetch", (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/cameras")) return Promise.resolve(Response.json(sixCameras));
      if (url.includes("/rois")) return Promise.resolve(Response.json([]));
      return Promise.resolve(new Response(null, { status: 204 }));
    });

    renderStream("/stream?slots=8&cameras=cam-2,cam-3,cam-4,cam-5,cam-6");
    await screen.findByText("CAM 02");

    const toolbar = screen.getByRole("toolbar", { name: "Điều khiển tường Stream" });
    expect(toolbar).toHaveAttribute("data-idle", "false");
    await act(async () => { vi.advanceTimersByTime(3100); });
    expect(toolbar).toHaveAttribute("data-idle", "true");
    fireEvent.mouseMove(window);
    expect(toolbar).toHaveAttribute("data-idle", "false");
    await act(async () => { vi.advanceTimersByTime(3100); });
    expect(toolbar).toHaveAttribute("data-idle", "true");

    // Fullscreen fallback khi jsdom không có requestFullscreen
    await user.click(within(toolbar).getByRole("button", { name: "Toàn màn hình" }));
    const wall = document.querySelector(".stream-wall-page") as HTMLElement;
    const reqFs = vi.fn().mockRejectedValueOnce(new Error("blocked")).mockImplementationOnce(async () => {
      Object.defineProperty(document, "fullscreenElement", { configurable: true, value: wall });
      fireEvent(document, new Event("fullscreenchange"));
    });
    const exitFs = vi.fn().mockImplementation(async () => {
      Object.defineProperty(document, "fullscreenElement", { configurable: true, value: null });
      fireEvent(document, new Event("fullscreenchange"));
    });
    Object.defineProperty(wall, "requestFullscreen", { configurable: true, value: reqFs });
    Object.defineProperty(document, "exitFullscreen", { configurable: true, value: exitFs });

    await user.click(within(toolbar).getByRole("button", { name: "Toàn màn hình" }));
    await user.click(within(toolbar).getByRole("button", { name: "Toàn màn hình" }));
    expect(within(toolbar).getByRole("button", { name: "Thoát toàn màn" })).toBeVisible();
    await user.click(within(toolbar).getByRole("button", { name: "Thoát toàn màn" }));
    expect(exitFs).toHaveBeenCalled();

    // Đổi số màn xuống 4 (giữ cameras đã thu hẹp) rồi sang 1 rồi lên 4
    await user.click(within(toolbar).getByRole("button", { name: "4 màn" }));
    expect(screen.queryAllByRole("img", { name: "Ô camera trống" })).toHaveLength(0);

    // Mở picker chọn lại 2 camera trên 4 màn & hủy / áp dụng
    await user.click(within(toolbar).getByRole("button", { name: "Chọn camera" }));
    await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Hủy" }));
    await user.click(within(toolbar).getByRole("button", { name: "Chọn camera" }));
    const dialog = screen.getByRole("dialog");
    const boxes = within(dialog).getAllByRole("checkbox");
    await user.click(boxes[3]); // uncheck cam-4
    await user.click(boxes[4]); // uncheck cam-5
    await user.click(within(dialog).getByRole("button", { name: "Áp dụng" }));
    expect(screen.getAllByRole("img", { name: "Ô camera trống" })).toHaveLength(2);

    // Đổi sang 1 màn (ẩn nút Chọn camera, bật Trước/Sau & ArrowLeft/Right), kiểm tra nút English, sang 8 màn và mở picker 8 màn
    await user.click(within(toolbar).getByRole("button", { name: "1 màn" }));
    expect(within(toolbar).queryByRole("button", { name: "Chọn camera" })).not.toBeInTheDocument();
    expect(await screen.findByText("CAM 02")).toBeVisible();

    // Bấm Sau › chuyển CAM 02 -> CAM 03, ArrowLeft quay về CAM 02 -> vòng về CAM 01
    await user.click(within(toolbar).getByRole("button", { name: "Camera tiếp theo" }));
    expect(await screen.findByText("CAM 03")).toBeVisible();
    fireEvent.keyDown(window, { key: "ArrowLeft" });
    expect(await screen.findByText("CAM 02")).toBeVisible();
    fireEvent.keyDown(window, { key: "ArrowLeft" });
    expect(await screen.findByText("CAM 01 · Cổng")).toBeVisible();

    // Bấm ‹ Trước quay vòng về CAM 06, rồi ArrowRight quay lại CAM 01
    await user.click(within(toolbar).getByRole("button", { name: "Camera trước" }));
    expect(await screen.findByText("CAM 06")).toBeVisible();
    fireEvent.keyDown(window, { key: "ArrowRight" });
    expect(await screen.findByText("CAM 01 · Cổng")).toBeVisible();

    // Bỏ qua Arrow khi giữ Ctrl hoặc focus nằm trong INPUT hoặc phím khác
    fireEvent.keyDown(window, { key: "ArrowRight", ctrlKey: true });
    fireEvent.keyDown(window, { key: "KeyA" });
    const dummyInput = document.createElement("input");
    document.body.appendChild(dummyInput);
    fireEvent.keyDown(dummyInput, { key: "ArrowRight" });
    dummyInput.remove();
    expect(screen.getByText("CAM 01 · Cổng")).toBeVisible();

    await user.click(within(toolbar).getByRole("button", { name: "8 màn" }));
    await user.click(within(toolbar).getByRole("button", { name: "English" }));
    await user.click(within(toolbar).getByRole("button", { name: "Select cameras" }));
    expect(screen.getByRole("dialog", { name: "Select cameras to stream (up to 8)" })).toBeInTheDocument();
    await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Cancel" }));

    // Quay lại Live
    await user.click(within(toolbar).getByRole("button", { name: "Back to Live" }));
    expect(await screen.findByRole("heading", { name: "Live destination" })).toBeVisible();
  });

  it("click ô cam ở 8 màn và nhãn góc ở 1 màn để mở /live?camera=<id>, và disable Trước/Sau khi chỉ có 1 cam", async () => {
    const user = userEvent.setup();
    vi.stubGlobal("fetch", (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/cameras")) return Promise.resolve(Response.json(sixCameras));
      if (url.includes("/rois")) return Promise.resolve(Response.json([]));
      return Promise.resolve(new Response(null, { status: 204 }));
    });

    const multiView = renderStream("/stream?slots=8");
    await user.click(await screen.findByRole("button", { name: "Mở sự kiện của CAM 02" }));
    expect(await screen.findByRole("heading", { name: "Live destination" })).toBeVisible();
    expect(screen.getByTestId("live-search")).toHaveTextContent("?camera=cam-2");
    multiView.unmount();

    // Chế độ 1 màn click nhãn CAM 06 ↗ ở góc trên
    cleanup();
    const singleView = renderStream("/stream?slots=1&cameras=cam-6");
    await user.click(await screen.findByRole("button", { name: "Mở sự kiện của CAM 06" }));
    expect(await screen.findByRole("heading", { name: "Live destination" })).toBeVisible();
    expect(screen.getByTestId("live-search")).toHaveTextContent("?camera=cam-6");
    singleView.unmount();

    // Chỉ có 1 camera đang bật -> Trước / Sau bị disable
    cleanup();
    vi.stubGlobal("fetch", (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/cameras")) return Promise.resolve(Response.json([sixCameras[0]]));
      if (url.includes("/rois")) return Promise.resolve(Response.json([]));
      return Promise.resolve(new Response(null, { status: 204 }));
    });
    renderStream("/stream?slots=1");
    await screen.findByText("CAM 01 · Cổng");
    expect(screen.getByRole("button", { name: "Camera trước" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Camera tiếp theo" })).toBeDisabled();
  });
});
