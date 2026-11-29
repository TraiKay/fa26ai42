import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";

import { ACCESS_TOKEN_STORAGE_KEY } from "../auth/storage";
import { LocaleProvider } from "../i18n/LocaleContext";
import { alertFixture, alertPage } from "../test/individualAlertFixtures";
import { LivePage } from "./LivePage";
import * as intrusionHook from "../alerts/useConfirmedIntrusions";

vi.mock("../alerts/intrusionTrial", () => ({ intrusionTrialCameraId: "camera-a" }));
vi.mock("../alerts/eventBus", () => ({ listenForEvents: vi.fn(() => vi.fn()) }));
vi.mock("../alerts/useIndividualAttention", () => ({
  useIndividualAttention: () => ({ pulses: {}, soundEnabled: false, soundWanted: false, soundFailed: false,
    toggleSound: vi.fn(), clearNotice: vi.fn() }),
}));
vi.mock("../auth/AuthContext", () => ({ useAuth: () => ({ user: { role: "user" } }) }));
vi.mock("./CameraActivity", () => ({ CameraActivity: () => <aside aria-label="Hoạt động camera" /> }));

afterEach(() => { cleanup(); vi.restoreAllMocks(); vi.unstubAllGlobals(); sessionStorage.clear(); });

it("không truyền dấu đỏ của phiên cũ vào ảnh của phiên mới", async () => {
  vi.spyOn(intrusionHook, "useConfirmedIntrusions").mockReturnValue({
    sessionId: "old-session", confirmedTrackIds: new Set(["session-a:8"]), observeFrame: vi.fn(),
  });
  const colors: string[] = [];
  const context = {
    clearRect: vi.fn(), beginPath: vi.fn(), moveTo: vi.fn(), lineTo: vi.fn(), closePath: vi.fn(),
    stroke: vi.fn(), fillRect: vi.fn(), fillText: vi.fn(), measureText: () => ({ width: 100 }), strokeStyle: "",
    strokeRect: vi.fn(function (this: { strokeStyle: string }) { colors.push(this.strokeStyle); }),
  };
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(context as unknown as CanvasRenderingContext2D);
  vi.spyOn(URL, "createObjectURL").mockReturnValue("blob:new-session");
  vi.spyOn(URL, "revokeObjectURL").mockImplementation(() => {});
  sessionStorage.setItem(ACCESS_TOKEN_STORAGE_KEY, "test-access");
  vi.stubGlobal("fetch", vi.fn(async (url: string) => {
    if (url.endsWith("/cameras")) return Response.json([{ public_id: "camera-a", name: "CAM 01", enabled: true }]);
    if (url.endsWith("/rois")) return Response.json([]);
    if (url.includes("/image?")) return new Response("image");
    return Response.json({
      camera_session_id: "session-a", frame_sequence: 1, captured_at: "2026-11-29T12:00:00Z",
      source: { width: 640, height: 360 }, image_path: "latest.jpg",
      objects: [{ canonical_track_id: "session-a:8", class_name: "person", semantic_class: null, group: "people",
        bbox: { x1: 20, y1: 20, x2: 60, y2: 90 }, foot_point: { x: 40, y: 90 } }],
    });
  }));
  render(<MemoryRouter><LocaleProvider><LivePage /></LocaleProvider></MemoryRouter>);
  await waitFor(() => expect(colors.at(-1)).toBe("#67f5c2"));
});

it("CAM 01 khôi phục xác nhận và giữ đỏ khi đổi bố cục, tải ảnh lại và đổi phiên", async () => {
  const cameraId = "camera-a";
  let session = "session-a";
  const colors: string[] = [];
  const context = {
    clearRect: vi.fn(), beginPath: vi.fn(), moveTo: vi.fn(), lineTo: vi.fn(), closePath: vi.fn(),
    stroke: vi.fn(), fillRect: vi.fn(), fillText: vi.fn(), measureText: () => ({ width: 100 }),
    strokeStyle: "",
    strokeRect: vi.fn(function (this: { strokeStyle: string }) { colors.push(this.strokeStyle); }),
  };
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(context as unknown as CanvasRenderingContext2D);
  vi.spyOn(URL, "createObjectURL").mockReturnValue("blob:camera");
  vi.spyOn(URL, "revokeObjectURL").mockImplementation(() => {});
  sessionStorage.setItem(ACCESS_TOKEN_STORAGE_KEY, "test-access");
  const cameras = Array.from({ length: 6 }, (_, index) => ({
    public_id: index === 0 ? cameraId : "camera-" + index, name: "CAM " + index, enabled: true,
  }));
  const event = alertFixture({ camera_id: cameraId, canonical_track_id: "session-a:8", status: "ended", handling_status: "resolved" });
  vi.stubGlobal("fetch", vi.fn(async (url: string) => {
    if (url.endsWith("/cameras")) return Response.json(cameras);
    if (url.endsWith("/rois")) return Response.json([]);
    if (url.includes("/alerts?")) return Response.json(alertPage([event]));
    if (url.includes("/image?")) return new Response("image");
    if (url.endsWith("/live-frame")) return Response.json({
      camera_session_id: session, frame_sequence: 10, captured_at: "2026-11-29T12:00:00Z",
      source: { width: 640, height: 360 }, image_path: "latest.jpg",
      objects: url.includes("/cameras/camera-a/") ? [{
        canonical_track_id: session + ":8", class_name: "person", semantic_class: null, group: "people",
        bbox: { x1: 20, y1: 20, x2: 60, y2: 90 }, foot_point: { x: 40, y: 90 },
      }] : [],
    });
    throw new Error(url);
  }));
  render(<MemoryRouter><LocaleProvider><LivePage /></LocaleProvider></MemoryRouter>);
  await waitFor(() => expect(colors.at(-1)).toBe("#c62839"));
  for (const label of ["1 camera", "4 camera", "8 camera", "Full · Tất cả camera"]) {
    fireEvent.click(screen.getByRole("button", { name: label }));
    await waitFor(() => expect(colors.at(-1)).toBe("#c62839"));
  }
  colors.length = 0;
  fireEvent.click(screen.getByRole("button", { name: "Làm mới ảnh" }));
  await waitFor(() => expect(colors.at(-1)).toBe("#c62839"));
  session = "session-b";
  colors.length = 0;
  fireEvent.click(screen.getByRole("button", { name: "Làm mới ảnh" }));
  await waitFor(() => expect(colors.at(-1)).toBe("#67f5c2"));
  await act(async () => {});
  expect(colors.at(-1)).toBe("#67f5c2");
});
