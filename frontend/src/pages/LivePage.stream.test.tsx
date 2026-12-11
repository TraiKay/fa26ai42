import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ACCESS_TOKEN_STORAGE_KEY } from "../auth/storage";
import { LocaleProvider } from "../i18n/LocaleContext";
import { LanguageSwitch } from "../i18n/LanguageSwitch";
import { LivePage } from "./LivePage";

const authState = vi.hoisted(() => ({ role: "user" as "admin" | "user", publicId: "user-1" }));

vi.mock("../auth/AuthContext", () => ({
  useAuth: () => ({ user: { public_id: authState.publicId, role: authState.role } }),
}));
vi.mock("./CameraActivity", () => ({ CameraActivity: () => <aside aria-label="Hoạt động camera" /> }));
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

const sixCameras = Array.from({ length: 6 }, (_, index) => ({
  public_id: `cam-${index + 1}`,
  name: `CAM 0${index + 1}`,
  enabled: true,
}));

function setupLive(cameras = sixCameras) {
  sessionStorage.setItem(ACCESS_TOKEN_STORAGE_KEY, "stream-live-token");
  vi.stubGlobal("fetch", (input: RequestInfo | URL) => {
    const url = String(input);
    if (url.endsWith("/cameras")) return Promise.resolve(Response.json(cameras));
    if (url.includes("/rois")) return Promise.resolve(Response.json([]));
    return Promise.resolve(new Response(null, { status: 204 }));
  });
  const openSpy = vi.spyOn(window, "open").mockImplementation(() => null);
  const view = render(
    <MemoryRouter initialEntries={["/live"]}>
      <LocaleProvider>
        <LanguageSwitch />
        <LivePage />
      </LocaleProvider>
    </MemoryRouter>,
  );
  return { openSpy, ...view };
}

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  localStorage.clear();
  sessionStorage.clear();
  authState.role = "user";
});

describe("LivePage Stream button & 4-camera picker", () => {
  it("disable nút Stream khi không có camera nào đang bật", async () => {
    setupLive([]);
    const button = await screen.findByRole("button", { name: "Stream" });
    expect(button).toBeDisabled();
  });

  it("mở thẳng /stream?slots=8 khi ở Full hoặc 8 camera và /stream?slots=1 khi ở 1 camera", async () => {
    const user = userEvent.setup();
    const { openSpy } = setupLive();

    const streamBtn = await screen.findByRole("button", { name: "Stream" });
    expect(streamBtn).toBeEnabled();
    await user.click(streamBtn);
    expect(openSpy).toHaveBeenLastCalledWith("/stream?slots=8", "fa26ai42-stream");

    await user.click(screen.getByRole("button", { name: "8 camera" }));
    await user.click(streamBtn);
    expect(openSpy).toHaveBeenLastCalledWith("/stream?slots=8", "fa26ai42-stream");

    await user.click(screen.getByRole("button", { name: "1 camera" }));
    await user.click(streamBtn);
    expect(openSpy).toHaveBeenLastCalledWith("/stream?slots=1&cameras=cam-1", "fa26ai42-stream");
  });

  it("chọn tối đa 4 camera ở chế độ 4 màn, đóng bằng Hủy/Escape/backdrop và trả focus", async () => {
    authState.role = "admin";
    const user = userEvent.setup();
    const { openSpy } = setupLive();

    const streamBtn = await screen.findByRole("button", { name: "Stream" });
    await user.click(screen.getByRole("button", { name: "4 camera" }));
    await user.selectOptions(screen.getByLabelText("Nhóm camera"), "1");
    await user.click(streamBtn);

    const dialog = screen.getByRole("dialog", { name: /Chọn camera Stream \(tối đa 4\)/ });
    const checkboxes = within(dialog).getAllByRole("checkbox");
    expect(checkboxes[4]).toBeChecked();
    expect(checkboxes[5]).toBeChecked();
    expect(checkboxes[0]).not.toBeChecked();

    await user.click(checkboxes[0]);
    await user.click(checkboxes[1]);
    expect(within(dialog).getByRole("status")).toHaveTextContent("Đã chọn tối đa số camera");
    expect(checkboxes[2]).toBeDisabled();

    // Bỏ chọn 2 cam để còn 2 cam (< 4) và mở Stream
    await user.click(checkboxes[4]);
    await user.click(checkboxes[5]);
    await user.click(within(dialog).getByRole("button", { name: "Mở Stream" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(streamBtn).toHaveFocus();
    expect(openSpy).toHaveBeenLastCalledWith("/stream?slots=4&cameras=cam-1%2Ccam-2", "fa26ai42-stream");

    // Hủy bằng nút, Escape và click backdrop
    await user.click(streamBtn);
    await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Hủy" }));
    expect(streamBtn).toHaveFocus();

    await user.click(streamBtn);
    fireEvent.keyDown(window, { key: "Enter" });
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    fireEvent.keyDown(window, { key: "Escape" });
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();

    await user.click(streamBtn);
    const backdrop = document.querySelector(".stream-picker-backdrop") as HTMLElement;
    fireEvent.click(screen.getByRole("dialog"));
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    fireEvent.click(backdrop);
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();

    // Kiểm tra đổi ngôn ngữ nút & label sang EN
    await user.click(screen.getByRole("button", { name: "English" }));
    await user.click(screen.getByRole("button", { name: "Stream" }));
    expect(screen.getByRole("dialog", { name: "Select cameras to stream (up to 4)" })).toBeInTheDocument();
  });
});

