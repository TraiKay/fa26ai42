import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ACCESS_TOKEN_STORAGE_KEY } from "../auth/storage";
import { LocaleProvider } from "../i18n/LocaleContext";
import { LanguageSwitch } from "../i18n/LanguageSwitch";
import { LivePage } from "../pages/LivePage";
import { sampleDetectionSettings } from "./detectionDraft.test";
import * as detectionApi from "./detectionApi";

const authState = vi.hoisted(() => ({ role: "admin" as "admin" | "user", publicId: "admin-1" }));

vi.mock("../auth/AuthContext", () => ({
  useAuth: () => ({ user: { public_id: authState.publicId, role: authState.role } }),
}));
vi.mock("../pages/CameraActivity", () => ({ CameraActivity: () => <aside aria-label="Hoạt động camera" /> }));
vi.mock("../alerts/useIndividualAttention", () => ({
  useIndividualAttention: () => ({
    notice: undefined,
    pulses: {},
    soundEnabled: false,
    soundWanted: false,
    soundFailed: false,
    toggleSound: vi.fn(),
    clearNotice: vi.fn(),
  }),
}));

const cameras = [
  { public_id: "cam-a", name: "Cổng A", enabled: true },
  { public_id: "cam-b", name: "Cổng B", enabled: true },
];

const drawing = Object.fromEntries(
  ["clearRect", "strokeRect", "fillRect", "fillText", "beginPath", "moveTo", "lineTo", "closePath", "stroke"]
    .map((name) => [name, vi.fn()]),
);
drawing.measureText = vi.fn((text: string) => ({ width: text.length * 7 }));

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  localStorage.clear();
  sessionStorage.clear();
  document.body.style.overflow = "";
  authState.role = "admin";
});

function setupLive(initialPath = "/live?camera=cam-a") {
  sessionStorage.setItem(ACCESS_TOKEN_STORAGE_KEY, "tok");
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(
    drawing as unknown as CanvasRenderingContext2D,
  );
  vi.spyOn(URL, "createObjectURL").mockReturnValue("blob:frame");
  vi.spyOn(URL, "revokeObjectURL").mockImplementation(() => {});

  const meta = {
    camera_session_id: "s1",
    frame_sequence: 1,
    captured_at: "2026-11-30T00:00:00Z",
    source: { width: 640, height: 360 },
    objects: [
      {
        canonical_track_id: "s1:1",
        class_name: "person",
        semantic_class: null,
        group: "people",
        foot_point: { x: 100, y: 120 },
        bbox: { x1: 80, y1: 60, x2: 120, y2: 120 },
      },
    ],
  };

  vi.stubGlobal("fetch", (input: RequestInfo | URL) => {
    const url = String(input);
    if (url.endsWith("/cameras")) return Promise.resolve(Response.json(cameras));
    if (url.includes("/rois")) return Promise.resolve(Response.json([]));
    if (url.includes("/latest-frame/metadata")) return Promise.resolve(Response.json(meta));
    if (url.includes("/latest-frame")) return Promise.resolve(new Response(new Blob(["img"]), { status: 200 }));
    if (url.includes("/events?")) return Promise.resolve(Response.json([]));
    if (url.includes("/alerts/counts")) return Promise.resolve(Response.json({ total: 0 }));
    if (url.includes("/alerts?")) return Promise.resolve(Response.json({ items: [], next_cursor: null }));
    return Promise.resolve(Response.json({}));
  });

  return {
    ...render(
      <MemoryRouter initialEntries={[initialPath]}>
        <LocaleProvider>
          <LanguageSwitch />
          <Routes>
            <Route path="/live" element={<LivePage />} />
            <Route path="/admin/rois" element={<div data-testid="rois-dest">ROIs Route</div>} />
          </Routes>
        </LocaleProvider>
      </MemoryRouter>,
    ),
    user: userEvent.setup(),
  };
}

describe("LivePage camera detection modal integration", () => {
  it("opens per-camera popup next to camera selector, saves local display prefs without PATCH, saves rule & navigates to ROIs", async () => {
    vi.spyOn(detectionApi, "getCameraDetectionSettings").mockResolvedValue(sampleDetectionSettings());
    const patchSpy = vi
      .spyOn(detectionApi, "patchCameraDetectionSettings")
      .mockResolvedValue(sampleDetectionSettings({ current_revision: 4 }));

    const { user } = setupLive();
    const configBtn = await screen.findByRole("button", { name: "Cấu hình camera" });
    expect(screen.getByLabelText("Camera")).toHaveValue("cam-a");

    await user.click(configBtn);
    const dialog = await screen.findByRole("dialog");
    expect(await within(dialog).findByText("Đã lưu · rev 3")).toBeVisible();

    // Update display tab -> saves locally only without PATCH
    await user.click(within(dialog).getByRole("tab", { name: "Hiển thị" }));
    await user.click(within(dialog).getByLabelText("Hiện bounding box"));
    await user.click(within(dialog).getByRole("button", { name: "Lưu cấu hình camera" }));
    expect(patchSpy).not.toHaveBeenCalled();
    expect(localStorage.getItem("fa26ai42:live-overlay:v1:admin-1:cam-a")).toContain(
      '"show_bounding_boxes":false',
    );
    // Still untouched for cam-b!
    expect(localStorage.getItem("fa26ai42:live-overlay:v1:admin-1:cam-b")).toBeNull();

    // Update a rule and save -> triggers onSaved & PATCH
    await user.click(within(dialog).getByRole("tab", { name: "Luật phát hiện" }));
    expect(within(dialog).queryByRole("heading", { name: "Tụ tập tại chỗ" })).toBeNull();
    await user.click(within(dialog).getByRole("switch", { name: "Bật/tắt Hiện diện lâu" }));
    await user.click(within(dialog).getByRole("button", { name: "Lưu cấu hình camera" }));
    await waitFor(() => expect(patchSpy).toHaveBeenCalledTimes(1));

    // Switch camera selector closes dialog safely
    await user.click(within(dialog).getByRole("button", { name: "Đóng hộp thoại cấu hình" }));
    await user.selectOptions(screen.getByLabelText("Camera"), "cam-b");
    expect(screen.getByLabelText("Camera")).toHaveValue("cam-b");

    // Reopen dialog for cam-b and navigate to ROI editor
    await user.click(screen.getByRole("button", { name: "Cấu hình camera" }));
    const dialogB = await screen.findByRole("dialog");
    await within(dialogB).findByText("Đã lưu · rev 3");
    const intrusionCard = within(dialogB).getByRole("heading", { name: "Xâm nhập" }).closest("article")!;
    await user.click(within(intrusionCard).getByRole("button", { name: "Thiết lập phạm vi" }));
    await user.click(within(dialogB).getByRole("button", { name: "Vẽ/Chỉnh ROI ↗" }));
    expect(await screen.findByTestId("rois-dest")).toBeVisible();
  });

  it("translates Camera config button when toggled to English", async () => {
    const { user } = setupLive();
    expect(await screen.findByRole("button", { name: "Cấu hình camera" })).toBeVisible();
    await user.click(screen.getByRole("button", { name: "English" }));
    expect(screen.getByRole("button", { name: "Camera config" })).toBeVisible();
  });
});
