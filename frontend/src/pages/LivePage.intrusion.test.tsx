import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";

import { ACCESS_TOKEN_STORAGE_KEY } from "../auth/storage";
import { LocaleProvider } from "../i18n/LocaleContext";
import { alertFixture, alertPage } from "../test/individualAlertFixtures";
import { LivePage } from "./LivePage";
import * as stickyHook from "../alerts/useStickyTrackHighlights";

vi.mock("../alerts/eventBus", () => ({ listenForEvents: vi.fn(() => vi.fn()) }));
vi.mock("../alerts/useIndividualAttention", () => ({
  useIndividualAttention: () => ({
    pulses: {},
    soundEnabled: false,
    soundWanted: false,
    soundFailed: false,
    toggleSound: vi.fn(),
    clearNotice: vi.fn(),
  }),
}));
vi.mock("../auth/AuthContext", () => ({ useAuth: () => ({ user: { role: "user" } }) }));
vi.mock("./CameraActivity", () => ({ CameraActivity: () => <aside aria-label="Hoạt động camera" /> }));

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  sessionStorage.clear();
});

it("không truyền dấu đỏ hoặc vàng của phiên cũ vào ảnh của phiên mới", async () => {
  vi.spyOn(stickyHook, "useStickyTrackHighlights").mockReturnValue({
    getCamera: () => ({ sessionId: "old-session", trackLevels: new Map([["session-a:8", "violation"]]) }),
    observeFrame: vi.fn(),
  });
  const colors: string[] = [];
  const context = {
    clearRect: vi.fn(),
    beginPath: vi.fn(),
    moveTo: vi.fn(),
    lineTo: vi.fn(),
    closePath: vi.fn(),
    stroke: vi.fn(),
    fillRect: vi.fn(),
    fillText: vi.fn(),
    measureText: () => ({ width: 100 }),
    strokeStyle: "",
    strokeRect: vi.fn(function (this: { strokeStyle: string }) {
      colors.push(this.strokeStyle);
    }),
  };
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(context as unknown as CanvasRenderingContext2D);
  vi.spyOn(URL, "createObjectURL").mockReturnValue("blob:new-session");
  vi.spyOn(URL, "revokeObjectURL").mockImplementation(() => {});
  sessionStorage.setItem(ACCESS_TOKEN_STORAGE_KEY, "test-access");
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string) => {
      if (url.endsWith("/cameras")) return Response.json([{ public_id: "camera-a", name: "CAM 01", enabled: true }]);
      if (url.endsWith("/rois")) return Response.json([]);
      if (url.includes("/image?")) return new Response("image");
      return Response.json({
        camera_session_id: "session-a",
        frame_sequence: 1,
        captured_at: "2026-11-29T12:00:00Z",
        source: { width: 640, height: 360 },
        image_path: "latest.jpg",
        objects: [
          {
            canonical_track_id: "session-a:8",
            class_name: "person",
            semantic_class: null,
            group: "people",
            bbox: { x1: 20, y1: 20, x2: 60, y2: 90 },
            foot_point: { x: 40, y: 90 },
          },
        ],
      });
    }),
  );
  render(
    <MemoryRouter>
      <LocaleProvider>
        <LivePage />
      </LocaleProvider>
    </MemoryRouter>,
  );
  await waitFor(() => expect(colors.at(-1)).toBe("#67f5c2"));
});

it("mọi camera khôi phục dấu đỏ/vàng theo phiên, giữ qua đổi bố cục và reset khi sang phiên mới", async () => {
  const cameraA = "camera-a";
  const cameraC = "camera-2";
  let session = "session-a";
  const colorsByCamera: Record<string, string> = {};
  const context = {
    clearRect: vi.fn(),
    beginPath: vi.fn(),
    moveTo: vi.fn(),
    lineTo: vi.fn(),
    closePath: vi.fn(),
    stroke: vi.fn(),
    fillRect: vi.fn(),
    fillText: vi.fn(),
    measureText: () => ({ width: 100 }),
    strokeStyle: "",
    strokeRect: vi.fn(function (this: { strokeStyle: string }, x1: number) {
      colorsByCamera[x1 === 20 ? cameraA : cameraC] = this.strokeStyle;
    }),
  };
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(context as unknown as CanvasRenderingContext2D);
  vi.spyOn(URL, "createObjectURL").mockReturnValue("blob:camera");
  vi.spyOn(URL, "revokeObjectURL").mockImplementation(() => {});
  sessionStorage.setItem(ACCESS_TOKEN_STORAGE_KEY, "test-access");
  const cameras = Array.from({ length: 6 }, (_, index) => ({
    public_id: index === 0 ? cameraA : "camera-" + index,
    name: index === 2 ? "Xâm nhập 03" : "CAM " + index,
    enabled: true,
  }));
  const camAEvent = alertFixture({
    subject_id: "ev-a",
    event_id: "ev-a",
    camera_id: cameraA,
    camera_session_id: "session-a",
    canonical_track_id: "session-a:8",
    kind: "intrusion",
    status: "ended",
    handling_status: "resolved",
  });
  const camCBehavior = alertFixture({
    subject_type: "behavior_occurrence",
    subject_id: "occ-c",
    event_id: null,
    occurrence_id: "occ-c",
    camera_id: cameraC,
    camera_session_id: "session-a",
    canonical_track_id: null,
    person_track_ids: ["session-a:3"],
    kind: "gathering",
    status: "ended",
    handling_status: "new",
  });
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string) => {
      if (url.endsWith("/cameras")) return Response.json(cameras);
      if (url.endsWith("/rois")) return Response.json([]);
      if (url.includes("/alerts?") && url.includes(`camera_id=${cameraA}`)) {
        return Response.json(alertPage(session === "session-a" ? [camAEvent] : []));
      }
      if (url.includes("/alerts?") && url.includes(`camera_id=${cameraC}`)) {
        return Response.json(alertPage(session === "session-a" ? [camCBehavior] : []));
      }
      if (url.includes("/alerts?")) return Response.json(alertPage([]));
      if (url.includes("/image?")) return new Response("image");
      if (url.endsWith("/live-frame")) {
        const objects = url.includes(`/cameras/${cameraA}/`)
          ? [
              {
                canonical_track_id: session + ":8",
                class_name: "person",
                semantic_class: null,
                group: "people",
                bbox: { x1: 20, y1: 20, x2: 60, y2: 90 },
                foot_point: { x: 40, y: 90 },
              },
            ]
          : url.includes(`/cameras/${cameraC}/`)
            ? [
                {
                  canonical_track_id: session + ":3",
                  class_name: "person",
                  semantic_class: null,
                  group: "people",
                  bbox: { x1: 120, y1: 20, x2: 160, y2: 90 },
                  foot_point: { x: 140, y: 90 },
                },
              ]
            : [];
        return Response.json({
          camera_session_id: session,
          frame_sequence: 10,
          captured_at: "2026-11-29T12:00:00Z",
          source: { width: 640, height: 360 },
          image_path: "latest.jpg",
          objects,
        });
      }
      throw new Error(url);
    }),
  );
  render(
    <MemoryRouter>
      <LocaleProvider>
        <LivePage />
      </LocaleProvider>
    </MemoryRouter>,
  );
  await waitFor(() => {
    expect(colorsByCamera[cameraA]).toBe("#c62839");
    expect(colorsByCamera[cameraC]).toBe("#ffd34f");
  });
  for (const label of ["1 camera", "4 camera", "8 camera", "Full · Tất cả camera"]) {
    fireEvent.click(screen.getByRole("button", { name: label }));
    await waitFor(() => expect(colorsByCamera[cameraA]).toBe("#c62839"));
  }
  await waitFor(() => expect(colorsByCamera[cameraC]).toBe("#ffd34f"));

  fireEvent.click(screen.getByRole("button", { name: "Làm mới ảnh" }));
  await waitFor(() => {
    expect(colorsByCamera[cameraA]).toBe("#c62839");
    expect(colorsByCamera[cameraC]).toBe("#ffd34f");
  });
  session = "session-b";
  fireEvent.click(screen.getByRole("button", { name: "Làm mới ảnh" }));
  await waitFor(() => {
    expect(colorsByCamera[cameraA]).toBe("#67f5c2");
    expect(colorsByCamera[cameraC]).toBe("#67f5c2");
  });
  await act(async () => {});
  expect(colorsByCamera[cameraA]).toBe("#67f5c2");
  expect(colorsByCamera[cameraC]).toBe("#67f5c2");
});
